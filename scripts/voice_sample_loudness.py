#!/usr/bin/env python3
"""One loudness for the stored voice samples (30 Nov 2026: one voice's samples were about 16 dB quieter than another's). Live speech is levelled as it plays (app/voice/loudness.py); a stored file is not,
so it is levelled here, once, with the same rule. Free and offline (needs ffmpeg).

  python3 scripts/voice_sample_loudness.py            says which files are off the level
  python3 scripts/voice_sample_loudness.py --apply    writes those files again at the level (same sample rate and bit rate)
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "ai-api"))
from app.voice import loudness  # noqa: E402

SAMPLES = ROOT / "services" / "ai-api" / "app" / "conversation" / "data" / "samples"
RATE, TOLERANCE_DB = 24000, 1.5


def decode(path: Path) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, check=True).stdout  # noqa: S603, S607


def encode(pcm: bytes, path: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-i", "-", "-codec:a", "libmp3lame", "-b:a", "48k", "-map_metadata", "-1", str(path)], input=pcm, check=True)  # noqa: S603, S607


def off_by(pcm: bytes) -> float:
    """How far the spoken parts are from the level, in dB (0 for a clip with nothing spoken)."""
    level = loudness.voiced_rms(pcm)
    return 20 * math.log10(level / loudness.TARGET_RMS) if level > 0 else 0.0


def update_manifests() -> int:
    """Each manifest names its files with their size and hash: they are written again from the files (nothing else of a row changes, and the layout is kept)."""
    changed = 0
    for manifest in (SAMPLES / "manifest.json", SAMPLES / "styles" / "manifest.json"):
        raw = manifest.read_text(encoding="utf-8")
        doc = json.loads(raw)
        indent = next((n for n in (1, 2, 4) if json.dumps(json.loads(raw), ensure_ascii=False, indent=n) + "\n" == raw), 1)
        for row in doc["files"]:
            path = manifest.parent / f"{row.get('name') or row['voice_id']}.mp3"
            if "sha256" in row and path.is_file():
                data = path.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                if digest != row["sha256"]:
                    row["sha256"], row["bytes"], changed = digest, len(data), changed + 1
        manifest.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
    return changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    files = sorted(SAMPLES.rglob("*.mp3"))
    off = []
    for path in files:
        pcm = decode(path)
        d = off_by(pcm)
        if abs(d) > TOLERANCE_DB:
            off.append((d, path))
            if a.apply:
                encode(loudness.normalise_clip(pcm), path)
    print(f"{len(files)} samples, {len(off)} more than {TOLERANCE_DB} dB from the level" + (f" (from {min(d for d, _ in off):+.1f} to {max(d for d, _ in off):+.1f} dB)" if off else "") + ("; written again" if a.apply and off else ""))
    if a.apply:
        print(f"manifest rows updated: {update_manifests()}")
        after = [off_by(decode(p)) for p in files]
        print(f"after: {min(after):+.1f} to {max(after):+.1f} dB from the level")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
