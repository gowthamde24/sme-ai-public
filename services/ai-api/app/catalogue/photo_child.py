"""A stranger's picture is decoded in a process of its own (30 Dec 2026, docs/contracts/customer-photos.md): whatever a file makes the decoder do ends after CPU_SECONDS or at MEMORY_BYTES, and it ends there, not in the
worker. The child gets the bytes on its input and gives two JPEGs back; it has none of the worker's settings (no token, no key: an empty environment).

    process_in_child(data) -> ProcessedPhoto      PhotoRejectedError: it is no photo for us, for good; PhotoNotNowError: the machine was busy, try again

The memory limit is the kernel's address-space limit: Linux keeps it, macOS does not know it (a laptop has only the time limit and the checks in images.py)."""

from __future__ import annotations

import json
import signal
import subprocess  # noqa: S404  one fixed command: this interpreter on this module
import sys
from pathlib import Path

from app.catalogue import images
from app.catalogue.errors import PhotoRejectedError

CPU_SECONDS = 5
WALL_SECONDS = 8.0   # the worker shares its processor: 5 s of work may take a little longer
MEMORY_BYTES = 400 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]


class PhotoNotNowError(Exception):
    """The child did not come to an answer, and it may not be the picture's fault."""


def _limits() -> None:   # in the child, before anything of the picture is read
    try:
        import resource
    except ImportError:
        return
    for what, soft, hard in ((resource.RLIMIT_CPU, CPU_SECONDS, CPU_SECONDS + 1), (resource.RLIMIT_AS, MEMORY_BYTES, MEMORY_BYTES), (resource.RLIMIT_CORE, 0, 0)):
        try:
            resource.setrlimit(what, (soft, hard))
        except (ValueError, OSError):
            pass


def main() -> int:
    _limits()
    data = sys.stdin.buffer.read()
    try:
        photo = images.process_small(data)
    except PhotoRejectedError as exc:
        sys.stdout.buffer.write(json.dumps({"code": exc.code}).encode() + b"\n")
        return 0
    except MemoryError:
        sys.stdout.buffer.write(b'{"code": "too_big_pixels"}\n')
        return 0
    head = {"width": photo.width, "height": photo.height, "photo": len(photo.photo)}
    sys.stdout.buffer.write(json.dumps(head).encode() + b"\n" + photo.photo + photo.thumb)
    return 0


def process_in_child(data: bytes, *, command: list[str] | None = None, wall_seconds: float = WALL_SECONDS) -> images.ProcessedPhoto:
    images.check_file(data)   # the cheap checks need no process
    try:
        done = subprocess.run(command or [sys.executable, "-m", "app.catalogue.photo_child"], input=data, capture_output=True, timeout=wall_seconds, check=False, cwd=ROOT,  # noqa: S603
                              env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"})   # fmt: skip
    except subprocess.TimeoutExpired:   # run() has killed it
        raise PhotoNotNowError("slow_picture") from None
    except OSError:
        raise PhotoNotNowError("no_child") from None
    if done.returncode == -signal.SIGXCPU:   # five seconds of work: no photo needs that
        raise PhotoRejectedError("unreadable")
    head, _, body = done.stdout.partition(b"\n")
    try:
        said = json.loads(head)
        if done.returncode != 0:
            raise ValueError
        if "code" in said:
            raise PhotoRejectedError(str(said["code"]))
        at = int(said["photo"])
        return images.ProcessedPhoto(photo=body[:at], thumb=body[at:], width=int(said["width"]), height=int(said["height"]))
    except (ValueError, KeyError, TypeError):
        raise PhotoNotNowError("child_failed") from None


if __name__ == "__main__":
    sys.exit(main())
