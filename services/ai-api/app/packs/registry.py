"""The packs as the repository holds them (packages/packs/<id>/pack.json), read once and served to people who are not signed in yet (GET /v1/packs: the sign-up cards).

Everything about a SIGNED-IN business comes from the database (the version it chose, pinned and immutable); these files only describe the types a new person may choose. A pack that does not parse is
skipped and logged, never served half-read. Where the files live: PACKS_DIR, else the checkout's packages/packs, else /srv/packages/packs (the container image)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.packs.models import PackCategoryOut, PackListOut, PackStatus, PackSummaryOut

logger = logging.getLogger("app.packs.registry")


class _Manifest(BaseModel):
    """The part of pack.json the sign-up cards need. Extra keys are ignored here (packages/packs/pack.schema.json is the strict check, run in CI)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    version: int
    status: PackStatus
    names: dict[str, str]
    summary: dict[str, str]
    accent: str
    owl_prop: str


def candidate_directories(here: Path) -> list[Path]:
    """Where the packs may be: next to the source tree (development), or where the image puts them. In the image the source sits at /srv/app/packs, which is too shallow for the repository layout: look only as high as the path goes."""
    found = [here.parents[4] / "packages" / "packs"] if len(here.parents) > 4 else []
    return [*found, Path("/srv/packages/packs")]


def default_directory() -> Path | None:
    for candidate in candidate_directories(Path(__file__).resolve()):
        if (candidate / "modules.json").is_file():
            return candidate
    return None


class PackRegistry:
    def __init__(self, directory: Path | None) -> None:
        self._directory = directory
        self._cache: PackListOut | None = None

    def call_tone(self, pack_id: str | None) -> str:
        """The default tone of phone calls to customers for this business type (packages/packs/call_tones.json): respectful or friendly."""
        return call_tone(pack_id, self._directory)

    def selectable(self) -> PackListOut:
        """The business types a new person may choose: preview and published packs, newest version of each, in a stable order."""
        if self._cache is not None:
            return self._cache
        found: dict[str, PackSummaryOut] = {}
        if self._directory is not None and self._directory.is_dir():
            for manifest in sorted(self._directory.glob("*/pack.json")):
                try:
                    pack = _Manifest.model_validate(json.loads(manifest.read_text(encoding="utf-8")))
                except (OSError, ValueError, ValidationError):
                    logger.error("a pack file could not be read: %s", manifest.parent.name)
                    continue
                if pack.status == "draft" or pack.id != manifest.parent.name:
                    continue
                current = found.get(pack.id)
                if current is None or current.version < pack.version:
                    found[pack.id] = PackSummaryOut(
                        pack_id=pack.id, version=pack.version, status=pack.status, validated=pack.status == "published",
                        names=pack.names, summary=pack.summary, accent=pack.accent, owl_prop=pack.owl_prop,
                    )  # fmt: skip
        else:
            logger.error("the packs directory was not found: sign-up cards cannot be served")
        categories, assignment, keywords = self._categories()
        for pack_id, summary in list(found.items()):
            category = assignment.get(pack_id)
            found[pack_id] = summary.model_copy(update={"category": category if category in {c.id for c in categories} else None, "keywords": keywords.get(pack_id, "")})
        self._cache = PackListOut(packs=sorted(found.values(), key=lambda p: (not p.validated, p.pack_id)), categories=categories)
        return self._cache

    def _categories(self) -> tuple[list[PackCategoryOut], dict[str, str], dict[str, str]]:
        """packages/packs/categories.json: the groups of the sign-up tiles, which pack sits in which group and the words a person may type to find it. A missing or unreadable file, or a pack it does not name, is never an error: no category, no keywords."""
        if self._directory is None:
            return [], {}, {}
        try:
            doc = json.loads((self._directory / "categories.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return [], {}, {}
        if not isinstance(doc, dict):
            return [], {}, {}
        categories: list[PackCategoryOut] = []
        for raw in doc.get("categories") or []:
            try:
                categories.append(PackCategoryOut.model_validate(raw))
            except ValidationError:
                logger.error("a pack category could not be read and is left out")
        raw_packs, raw_words = doc.get("packs"), doc.get("keywords")
        packs: dict[Any, Any] = raw_packs if isinstance(raw_packs, dict) else {}
        words: dict[Any, Any] = raw_words if isinstance(raw_words, dict) else {}
        return categories, {str(k): str(v) for k, v in packs.items()}, {str(k): " ".join(str(v).split())[:300] for k, v in words.items()}


FOLLOW_UP_WORDS = ("owner", "team")


def follow_up_default(pack_id: str | None, directory: Path | None = None) -> str:
    """Who follows up when the business has not chosen (packages/packs/follow_up.json): owner or team. Anything unknown, unreadable or missing is the owner. No pack id is ever written in code."""
    folder = directory if directory is not None else default_directory()
    if folder is None or not pack_id:
        return "owner"
    try:
        doc = json.loads((folder / "follow_up.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "owner"
    if not isinstance(doc, dict):
        return "owner"
    by_pack = doc.get("by_pack")
    word = by_pack.get(pack_id, doc.get("default")) if isinstance(by_pack, dict) else doc.get("default")
    return str(word) if word in FOLLOW_UP_WORDS else "owner"


def walk_in(pack_id: str | None, directory: Path | None = None) -> bool:
    """Does a customer of this business type simply come in (packages/packs/follow_up.json `walk_in`)? Anything unknown or unreadable: no."""
    folder = directory if directory is not None else default_directory()
    try:
        doc = json.loads((folder / "follow_up.json").read_text(encoding="utf-8")) if folder is not None and pack_id else None
    except (OSError, ValueError):
        return False
    listed = doc.get("walk_in") if isinstance(doc, dict) else None
    return isinstance(listed, list) and pack_id in listed


DEFAULT_CALL_TONE = "friendly"
CALL_TONES = ("respectful", "friendly")


def call_tone(pack_id: str | None, directory: Path | None = None) -> str:
    """The default tone of the phone calls to customers for a business type (packages/packs/call_tones.json): respectful or friendly. Anything unknown, unreadable or missing is friendly, never casual.
    The caller passes the pack id it read from the database; no pack id is ever written in code."""
    folder = directory if directory is not None else default_directory()
    if folder is None or not pack_id:
        return DEFAULT_CALL_TONE
    try:
        doc = json.loads((folder / "call_tones.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_CALL_TONE
    if not isinstance(doc, dict):
        return DEFAULT_CALL_TONE
    default = doc.get("default") if doc.get("default") in CALL_TONES else DEFAULT_CALL_TONE
    raw_tones = doc.get("tones")
    tones: dict[str, object] = raw_tones if isinstance(raw_tones, dict) else {}
    chosen = tones.get(pack_id, default)
    return str(chosen) if chosen in CALL_TONES else DEFAULT_CALL_TONE
