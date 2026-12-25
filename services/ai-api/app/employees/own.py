# ruff: noqa: E501
"""One thing of ONE AI employee, read and saved on its own (owner, 25 Dec 2026: "change an employee by voice or typing on its own page"; contract docs/contracts/employees.md, "One thing at a time").

  part        the main assistant                                      a copy of it
  name        the assistant's name (Settings and its row)              its own row
  voice       the workspace's voice (My assistant)                     its own voice, per language
  greeting    the training's greeting (the Owner's to change)          its own (`opening_line`), else the main assistant's
  tone        the training's tone (the Owner's to change)              its own (`style`), else the main assistant's
  job         the instructions of its row                              its own row
  never_say   the words of its row                                     its own row

Everything here is saved through the functions the screens use, with the person's own token: the same rights, the same checks. `read` gives what a save needs to put the thing back (`value`, `restore`): Undo is a save of exactly that.
A copy's own greeting and tone need migration 20261231998837; without it (`own_talk` missing) they are "not yet" and nothing is written: a call would not use them."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from typing import Any

from app.auth.deps import Runtime, TenantContext
from app.employees import copies
from app.errors import ApiError, not_found
from app.plain_label import plain
from app.tenancy.models import Role

PARTS = ("name", "voice", "greeting", "tone", "job", "never_say")
CALL_LANGUAGES = ("en", "te", "hi", "kn")
NAME_OK = re.compile(r"[^<>{}@/\\|\x00-\x1f\x7f]{1,24}")
JOB_MAX = {True: 500, False: 1500}   # a copy | the main assistant
NEVER_MAX, WORD_MAX = 30, 60
SHOPS = "shops"   # `from`: this copy has none of its own and speaks as the main assistant does


def refused(reason: str, text: str = "That is not valid. Please check it.", status: int = 422) -> ApiError:
    return ApiError(status, reason, text, extra={"reason": reason})


def not_yet() -> ApiError:
    return refused("not_yet", "This can't be changed yet; nothing was changed.", 409)


class Own:
    """The things of one employee, for one request. The id is the page's; the database answers only for this workspace's own employees."""

    def __init__(self, runtime: Runtime, ctx: TenantContext, employee_id: uuid.UUID) -> None:
        from app.employees.routes import _repo

        self.runtime, self.ctx, self.id = runtime, ctx, employee_id
        self.repo = _repo(runtime)
        self.token, self.tenant = ctx.principal.token, ctx.tenant.id
        self.emp: dict[str, Any] = self._db(self.repo.get, self.token, self.tenant, employee_id)
        if self.emp.get("status") == "archived":
            raise not_found()
        self.is_main = bool(self.emp.get("is_default"))
        self.is_copy = self.emp.get("copy_of_main") is True
        if not self.is_main and not self.is_copy:
            raise not_yet()   # the older role type has its own forms

    def _db(self, fn: Any, *args: Any) -> Any:
        from app.employees.routes import _run

        return _run(fn, *args)

    # ---- what is there now
    def language(self) -> str:
        """The language this shop's calls start in: what "its voice" and "its greeting" mean when the owner names no language."""
        from app.telephony.line_language import line_language

        return line_language(self.runtime, self.tenant) or "en"

    def main(self) -> dict[str, Any]:
        if self.is_main:
            return self.emp
        listed = self._db(self.repo.employees, self.token, self.tenant).get("employees") or []
        return next((e for e in listed if e.get("is_default")), {})

    def others(self) -> list[dict[str, Any]]:
        listed = self._db(self.repo.employees, self.token, self.tenant).get("employees") or []
        return [e for e in listed if str(e.get("id")) != str(self.id)]

    def _training(self) -> dict[str, Any]:
        from app.talk_training.routes import _saved_doc

        return _saved_doc(self.runtime, self.ctx)

    def _voice_state(self) -> tuple[dict[str, str], str]:
        from app.conversation.picker import voice_state

        if self.is_copy:
            return {str(k): str(v) for k, v in (self.emp.get("voices") or {}).items()}, "male" if self.emp.get("voice_gender") == "male" else "female"
        return voice_state(self.runtime, self.ctx)

    def spoken(self, language: str, text: str | None, *, given: bool = False) -> str:
        """The whole first sentence a caller of this employee hears; `given`: with `text` as its greeting instead of the saved one."""
        from app.talk_training.routes import _call_greeting, _with_greeting

        doc = self._training()
        if self.is_main:
            return _call_greeting(self.runtime, self.ctx, language, _with_greeting(doc, language, text) if given else doc).spoken   # type: ignore[arg-type]
        lines = dict(self.emp.get("opening_line") or {})
        if given:
            lines = {k: v for k, v in lines.items() if k != language} | ({language: text} if text else {})
        emp = copies.record(self.main(), {**self.emp, "opening_line": lines})
        _, train, name = copies.apply(emp, None, doc)
        said = _call_greeting(self.runtime, self.ctx, language, train, assistant=name).spoken   # type: ignore[arg-type]
        said = copies.named_opening(said, language, self.ctx.tenant.name, name or "")
        return copies.as_a_man(said) if self.emp.get("voice_gender") == "male" else said

    def tone(self) -> str:
        from app.telephony.tone import effective_tone

        if self.is_copy and self.emp.get("style") in copies.TONES:
            return str(self.emp["style"])
        style = None
        settings = getattr(self.runtime, "assistant_settings", None)
        if settings is not None:
            got = settings.get(self.token, self.tenant)
            style = str(got.settings.style) if got.saved else None
        return effective_tone(self._training(), "friendly", style)[0]

    def read(self, part: str, language: str | None = None) -> dict[str, Any]:
        """{part, value, restore?, language?, from?, shown, spoken?}. `value` and `restore` put it back exactly; `shown` is what it is in force."""
        from app.conversation.voices import default_config

        out: dict[str, Any] = {"part": part}
        if part == "name":
            return {**out, "value": self.emp.get("name"), "shown": self.emp.get("name")}
        if part == "job":
            job = self.emp.get("extra_instructions")
            return {**out, "value": job, "shown": job, **self._rules_now()}
        if part == "never_say":
            words = list(self.emp.get("never_say") or [])
            return {**out, "value": words, "shown": words, **self._rules_now()}
        if part == "tone":
            own = self.emp.get("style") if self.is_copy else self._training().get("tone")
            return {**out, "value": own, "shown": self.tone(), **({"from": SHOPS} if self.is_copy and own is None else {})}
        language = language or self.language()
        if part == "greeting":
            own = (self.emp.get("opening_line") or {}).get(language) if self.is_copy else (self._training().get("greeting") or {}).get(language)
            spoken = self.spoken(language, None)
            return {**out, "language": language, "value": own, "shown": spoken, "spoken": spoken, **({"from": SHOPS} if self.is_copy and own is None else {})}
        choices, gender = self._voice_state()
        active = default_config().resolve(language, choices.get(language), gender)
        return {**out, "language": language, "value": choices.get(language), "restore": {"gender": gender, "voices": choices}, "shown": active.name, "gender": active.gender}

    def _rules_now(self) -> dict[str, Any]:
        return {"restore": {"rules": list(self.emp.get("copy_rules") or [])}} if self.is_copy else {}

    # ---- a new value, checked by the rules of a save; nothing is written
    def check(self, part: str, value: Any, language: str | None = None) -> Any:
        """The value as it would be saved, or the refusal of a save."""
        from app.conversation.voices import default_config
        from app.outgoing import goal as goal_rules
        from app.talk_training.guard import violates
        from app.talk_training.routes import _checked

        if self.is_main and part in ("greeting", "tone") and self.ctx.role != Role.OWNER:
            raise refused("owner_only", "Only the owner can change this for the main assistant.", 403)
        if self.is_copy and part in ("greeting", "tone") and self.emp.get("own_talk") is not True:
            raise not_yet()
        if part == "never_say":
            if not isinstance(value, list) or not all(isinstance(w, str) for w in value):
                raise refused("invalid")
            words = [w for w in dict.fromkeys(plain(w) for w in value) if w]
            if len(words) > NEVER_MAX or any(len(w) > WORD_MAX for w in words):
                raise refused("invalid")
            return words
        if value is not None and not isinstance(value, str):
            raise refused("invalid")
        if part == "name":
            name = plain(value or "")
            if not NAME_OK.fullmatch(name):
                raise refused("invalid")
            if any(str(e.get("name") or "").casefold() == name.casefold() for e in self.others()):
                raise refused("name_taken", "Another AI employee already has that name. Please pick another.", 409)
            return name
        if part == "job":
            job = plain(value) if value else None
            if job and len(job) > JOB_MAX[self.is_copy]:
                raise refused("too_long")
            if job and goal_rules.asks_for_credentials(job):
                raise refused("instructions_not_allowed", "An employee may not be told to ask for an OTP, an ID or bank details, or to threaten anyone.")
            return job or None
        if part == "tone":
            if value is not None and value not in copies.TONES:
                raise refused("invalid")
            return value
        if part == "greeting":
            if language not in CALL_LANGUAGES:
                raise refused("invalid")
            if value is None:
                return None
            text = _checked({"greeting": {language: value}}).greeting[language]   # type: ignore[index]
            if self.is_copy and (not 10 <= len(text) <= 300 or re.search(r"[<>]", text)):
                raise refused("invalid")
            if self.is_copy and violates(text, copies.never_words(copies.record({}, self.emp)["copy"])):
                raise refused("never_say", "This greeting has words this employee may never say.")
            return text
        voice = default_config().catalogue.get(value) if value is not None else None
        if value is not None and (voice is None or not voice.listed or (language is not None and voice.language != language)):
            raise refused("invalid")
        return value

    # ---- the save
    def save(self, part: str, value: Any, language: str | None = None, restore: Mapping[str, Any] | None = None) -> dict[str, Any]:
        value = self.check(part, value, language)
        if restore is not None:
            restore = self._restore(part, restore)
        (self._save_copy if self.is_copy else self._save_main)(part, value, language, restore)
        fresh = Own(self.runtime, self.ctx, self.id)
        return fresh.read(part, language)

    @staticmethod
    def _restore(part: str, given: Mapping[str, Any]) -> dict[str, Any]:
        """What `read` gave, checked again: only voices of the catalogue in their own language, only known rules."""
        from app.conversation.voices import default_config

        if part == "voice":
            catalogue = default_config().catalogue
            voices = given.get("voices") if isinstance(given.get("voices"), Mapping) else {}
            assert isinstance(voices, Mapping)   # noqa: S101
            return {"gender": "male" if given.get("gender") == "male" else "female", "voices": {str(k): str(v) for k, v in voices.items() if str(v) in catalogue and catalogue[str(v)].language == k}}
        rules = given.get("rules")
        return {"rules": [r for r in copies.RULES if isinstance(rules, list) and r in rules]}

    def _save_main(self, part: str, value: Any, language: str | None, restore: Mapping[str, Any] | None) -> None:
        from app.assistant_settings.routes import _service
        from app.conversation.picker import VoiceIn, put_voices
        from app.talk_training.routes import put_call_greeting, put_talk_training

        if part in ("greeting", "tone") and self.ctx.role != Role.OWNER:
            raise refused("owner_only", "Only the owner can change this for the main assistant.", 403)
        if part == "name":
            if getattr(self.runtime, "assistant_settings", None) is not None:   # the name a call says is the one in the settings
                try:
                    _service(self.runtime).set_name(self.token, self.tenant, value)
                except ApiError as exc:
                    if exc.code != "assistant_not_set_up":   # (then the row alone has the name, as on its form)
                        raise
            self._db(self.repo.update, self.token, self.tenant, self.id, {"name": value})
        elif part == "job":
            self._db(self.repo.update, self.token, self.tenant, self.id, {"extra_instructions": value})
        elif part == "never_say":
            self._db(self.repo.update, self.token, self.tenant, self.id, {"never_say": value})
        elif part == "tone":
            put_talk_training(self.ctx, self.runtime, {"tone": value})
        elif part == "greeting":
            from app.talk_training.models import CallGreetingIn

            put_call_greeting(language or self.language(), CallGreetingIn(text=value), self.ctx, self.runtime)   # type: ignore[arg-type]
        elif restore is not None:
            put_voices(VoiceIn(gender="male" if restore.get("gender") == "male" else "female"), self.ctx, self.runtime)
            for lang, code in dict(restore.get("voices") or {}).items():
                put_voices(VoiceIn(language=lang, voice_id=code), self.ctx, self.runtime)
            if language and language not in (restore.get("voices") or {}):
                put_voices(VoiceIn(language=language, voice_id=None), self.ctx, self.runtime)   # type: ignore[arg-type]
        else:
            put_voices(VoiceIn(language=language or self.language(), voice_id=value), self.ctx, self.runtime)   # type: ignore[arg-type]

    def _save_copy(self, part: str, value: Any, language: str | None, restore: Mapping[str, Any] | None) -> None:
        from app.conversation.voices import default_config

        if part in ("greeting", "tone"):
            if self.emp.get("own_talk") is not True:
                raise not_yet()
            lines = {k: v for k, v in (self.emp.get("opening_line") or {}).items() if k != language}
            patch = {"style": value} if part == "tone" else {"opening_line": lines | ({language: value} if value else {})}
            self._db(self.repo.update, self.token, self.tenant, self.id, patch)
            return
        voices, gender = self._voice_state()
        own: dict[str, Any] = {"name": self.emp.get("name"), "gender": gender, "voices": voices, "job": self.emp.get("extra_instructions"), "never_say": list(self.emp.get("never_say") or []), "rules": list(self.emp.get("copy_rules") or [])}
        if part == "voice":
            if restore is not None:
                own["gender"] = "male" if restore.get("gender") == "male" else "female"
                own["voices"] = {str(k): str(v) for k, v in dict(restore.get("voices") or {}).items()}
            else:
                voice = default_config().catalogue.get(value) if value else None
                if voice is None:
                    own["voices"].pop(language or self.language(), None)
                else:   # another gender: the other languages go to that gender's usual voice, as on the form
                    own["voices"] = {**(voices if voice.gender == gender else {}), voice.language: voice.id}
                    own["gender"] = voice.gender
        else:
            own[part] = value
            own["rules"] = list(restore.get("rules") or []) if restore is not None else self.rules_with(part, value)
        self._db(self.repo.copy_update, self.token, self.tenant, self.id, own)

    def rules_with(self, part: str, value: Any) -> list[str]:
        """The rules after this change: a rule written in words ("never say a final price") is a rule of the code, as on the form; none is taken away."""
        held = list(self.emp.get("copy_rules") or [])
        if not self.is_copy or part not in ("job", "never_say"):
            return held
        written = copies.rules_in([value or ""] if part == "job" else list(value))
        return [r for r in copies.RULES if r in held or r in written]
