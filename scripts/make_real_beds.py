#!/usr/bin/env python3
"""Turn the recorded background beds (CC0, Freesound; the owner listened to them on 10 Dec 2026 and said "Background sounds are good") into the app's bed files.

Input: a folder with one subfolder per place and a LICENSES.csv (the folder the owner listened to: ~/Desktop/stack19-samples/ambience-real-10dec). Output, per bed named below:
  * services/ai-api/app/telephony/data/ambience/<bed>.pcm      8 kHz, 16-bit mono little-endian, 20 s: the calmest 20 s of the recording (no click, no word standing out), cut at a whole half second
  * services/ai-api/app/telephony/data/ambience/LICENSES.csv    bed, file, source page, author, licence, licence page, seconds taken, where it starts, notes (the data file the licence doc points to)
  * with --previews: services/ai-api/app/telephony/data/ambience/previews/<bed>.mp3 (the same 6 s loop previews `make_background_previews.py` makes, from these files)
  * with --copy-to DIR: the same beds as .pcm and .wav (8 kHz) for remixing samples outside git.
The loop point is handled when a bed is loaded (`ambience.make_loop` fades the end into the start over 200 ms) and its level when it is loaded too (`ambience.scale_to`: every bed gets the same level under the voice), so the existing volume
steps (-29, -23, -17) behave exactly as before whatever the recording's own level. The sources are the sites' lossy preview MP3s: fine for a bed that sits 26 dB under the voice.
Deterministic for the same inputs and the same ffmpeg. Needs ffmpeg. Run from services/ai-api:
  PYTHONPATH="$PWD" python ../../scripts/make_real_beds.py <source folder> [--previews] [--copy-to DIR]"""

from __future__ import annotations

import argparse
import array
import csv
import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from app.telephony import ambience
from app.voice import loudness

# bed -> (the subfolder of the source folder, what it is). Several places of the owner's list are one bed ("saree shop" and "shop" are `shop`).
SOURCES: dict[str, tuple[str, str]] = {
    "shop": ("01-saree-shop", "a small shop"),
    "supermarket": ("02-supermarket", "a supermarket"),
    "clinic_reception": ("03-clinic-reception", "a clinic or hospital reception"),
    "dining": ("04-restaurant", "a restaurant dining area"),
    "quiet_office": ("05-quiet-office", "a quiet office"),
    "busy_office": ("06-busy-office", "an open office"),
    "street": ("07-street-traffic", "a residential street with light traffic"),
    "home": ("08-home-room-tone", "a room at home"),
    "school": ("09-school-corridor", "a school or coaching-centre corridor"),
    "salon": ("10-salon", "a hair salon"),
}
SECONDS = 20.0        # the length of a bed file
STEP_S = 0.5          # the unit the steadiness is judged in
EDGE_S = 3.0          # nothing is taken from the first and last seconds of a recording (fades, cuts)
FILE_RMS = 1500.0     # the level of the file (the loader scales it again; this only keeps the file well inside 16 bits)
PREVIEW_RMS = 2600.0  # the level of a preview (as make_background_previews.py)


def decode(path: Path) -> array.array[int]:
    run = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(ambience.BED_RATE), "-f", "s16le", "-"], capture_output=True, check=False)  # noqa: S603, S607
    if run.returncode != 0 or not run.stdout:
        raise SystemExit(f"ffmpeg could not read {path}: {run.stderr.decode()[:200]}")
    samples: array.array[int] = array.array("h")
    samples.frombytes(run.stdout[: len(run.stdout) // 2 * 2])
    return samples


def calmest_window(samples: array.array[int]) -> int:
    """The start (in samples) of the SECONDS-long stretch whose half-second levels move the least (the largest minus the smallest, in dB): a bed with no door slam, no word that stands out, no gap."""
    step = int(STEP_S * ambience.BED_RATE)
    levels = [20 * math.log10(max(1.0, math.sqrt(sum(x * x for x in samples[i : i + step]) / step))) for i in range(0, len(samples) - step + 1, step)]
    span = int(SECONDS / STEP_S)
    first, last = int(EDGE_S / STEP_S), len(levels) - int(EDGE_S / STEP_S) - span
    if last < first:
        raise SystemExit("a recording is too short for a bed")
    best = min(range(first, last + 1), key=lambda i: (round(max(levels[i : i + span]) - min(levels[i : i + span]), 3), i))
    return best * step


def bed_from(samples: array.array[int], start: int) -> bytes:
    piece = samples[start : start + int(SECONDS * ambience.BED_RATE)].tobytes()
    scaled = array.array("h")
    scaled.frombytes(ambience.scale_to(piece, FILE_RMS))
    return array.array("h", (loudness.limit(x) for x in scaled)).tobytes()


def preview_mp3(bed: bytes, path: Path) -> None:
    loop = ambience.make_loop(bed[: int(6.2 * ambience.BED_RATE) * 2])   # 6.2 s minus the 0.2 s crossfade = a 6.0 s loop
    pcm = ambience.scale_to(loop, PREVIEW_RMS)
    run = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(ambience.BED_RATE), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-ar", "16000", "-b:a", "32k", "-codec:a", "libmp3lame", str(path)],  # noqa: S603, S607
                         input=pcm, capture_output=True, check=False)
    if run.returncode != 0:
        raise SystemExit(f"ffmpeg failed for {path.name}: {run.stderr.decode()[:200]}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--previews", action="store_true")
    parser.add_argument("--copy-to", type=Path)
    args = parser.parse_args(argv)
    licences = {row["file"].split("/")[0]: row for row in csv.DictReader((args.source / "LICENSES.csv").open(encoding="utf-8"))}
    ambience.DATA.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    for bed, (folder, what) in SOURCES.items():
        row = licences.get(folder)
        if row is None or row["license"].strip() != "Creative Commons 0":
            raise SystemExit(f"{folder}: no CC0 row in LICENSES.csv")
        source = args.source / row["file"]
        samples = decode(source)
        start = calmest_window(samples)
        data = bed_from(samples, start)
        (ambience.DATA / f"{bed}.pcm").write_bytes(data)
        if args.previews:
            preview_mp3(data, ambience.DATA / "previews" / f"{bed}.mp3")
        if args.copy_to:
            args.copy_to.mkdir(parents=True, exist_ok=True)
            (args.copy_to / f"{bed}.pcm").write_bytes(data)
            with wave.open(str(args.copy_to / f"{bed}.wav"), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(ambience.BED_RATE)
                wav.writeframes(data)
        rows.append({"bed": bed, "what": what, "file": row["file"], "source_page_url": row["source_page_url"], "author": row["author"], "license": row["license"], "license_url": row["license_url"],
                     "source_seconds": row["duration_s"], "taken_from_s": f"{start / ambience.BED_RATE:.1f}", "taken_s": f"{SECONDS:.0f}",
                     "notes": "Lossy preview MP3 from the source page, converted to 8 kHz mono; the calmest 20 s. " + row["notes"].split("Not auditioned by ear: ")[-1][:240].replace("\n", " ")})
        print(f"{bed}: {source.name} from {start / ambience.BED_RATE:.1f} s ({len(data)} bytes)")
    with (ambience.DATA / "LICENSES.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.copy_to:
        shutil.copy(ambience.DATA / "LICENSES.csv", args.copy_to / "LICENSES.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
