"""Server-side photo processing (job AY, ADR 0069): an upload becomes a WhatsApp-friendly JPEG and a thumbnail, and nothing else of the original survives.

* The file is decoded by Pillow, which decides the type from the BYTES (the Content-Type header is only a first filter): jpeg, png or webp, not animated, at most 5 MB and 40 megapixels (a decompression bomb is
  refused before it is decoded).
* The orientation the camera recorded is applied to the pixels; then every piece of metadata is dropped: EXIF (including the GPS location, the camera, the time), XMP, ICC profile, comments. The output
  is built from a fresh image of the pixels only, so there is nothing to forget to strip.
* A JPEG with more than MAX_SCANS scans is refused before it is decoded: each scan costs a pass over the whole picture, and an empty one is 33 bytes (165 KB can hold a decoder for half a minute).
* Transparency is flattened onto white. The photo is at most 1280 px on its longest side (it never grows); the thumbnail at most 320 px. Both are JPEG.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError

from app.catalogue.errors import PhotoRejectedError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SCANS = 40   # a progressive JPEG of a camera or an app has about 10
SMALL_SIDE = 4096   # process_small: WhatsApp's own limit for a photo
SMALL_OTHER = 6_000_000   # process_small: a PNG or WebP cannot be decoded at a smaller size
PHOTO_SIDE = 1280
THUMB_SIDE = 320
ACCEPTED_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


@dataclass(frozen=True)
class ProcessedPhoto:
    photo: bytes
    thumb: bytes
    width: int
    height: int


def _encode(image: Image.Image, side: int, quality: int) -> tuple[bytes, tuple[int, int]]:
    out = image.copy()
    out.thumbnail((side, side), Image.Resampling.LANCZOS)  # shrinks only; keeps the proportions
    buffer = io.BytesIO()
    # a new image from the pixels: no exif, no icc profile, no comment travels (save() is given none)
    out.save(buffer, format="JPEG", quality=quality, optimize=True, progressive=False)
    return buffer.getvalue(), out.size


_MARKER = re.compile(rb"\xff+([^\x00\xff])")


def _scans(data: bytes, limit: int) -> int:
    """How many scans (SOS) a JPEG has, counted as the decoder walks it (stops above `limit`): a segment is stepped over by its length, so what is inside the camera's notes or a small preview does
    not count, nor what follows the end of the picture (a phone's short film)."""
    if data.count(b"\xff\xda") <= limit:   # every scan has these two bytes: there cannot be more
        return 0
    found, at = 0, 2
    while found <= limit and (m := _MARKER.search(data, at)) is not None:
        marker, at = m.group(1)[0], m.end()
        if marker == 0xD9:   # the end
            break
        if marker < 0xC0 or 0xD0 <= marker <= 0xD8:   # no length: a restart, or nothing a decoder knows
            continue
        found += marker == 0xDA
        at += max(int.from_bytes(data[at : at + 2]), 2)
    return found


def check_file(data: bytes) -> None:
    """What the bytes alone say, before a decoder sees them."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise PhotoRejectedError("too_large")
    if data[:2] == b"\xff\xd8" and _scans(data, MAX_SCANS) > MAX_SCANS:
        raise PhotoRejectedError("unreadable")


# turned as the camera said (EXIF 0x0112), as ImageOps.exif_transpose does
_TURN = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270,
         7: Image.Transpose.TRANSVERSE, 8: Image.Transpose.ROTATE_90}


def process_small(data: bytes) -> ProcessedPhoto:
    """`process` for the worker (512 MB) and for a stranger's picture: the same result with a small peak. Stricter: no side over SMALL_SIDE, a JPEG in RGB or grey only. A JPEG is decoded at the smallest
    size that still gives the 1280 px, shrunk at once, and only then turned and flattened. Called in a process of its own (app/catalogue/photo_child.py)."""
    if len(data) == 0:
        raise PhotoRejectedError("unreadable")
    check_file(data)
    try:
        with Image.open(io.BytesIO(data)) as probe:
            clean = _shrunk(probe)
    except PhotoRejectedError:
        raise
    except Image.DecompressionBombError:
        raise PhotoRejectedError("too_big_pixels") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise PhotoRejectedError("unreadable") from None
    photo, size = _encode(clean, PHOTO_SIDE, 85)
    thumb, _ = _encode(clean, THUMB_SIDE, 80)
    return ProcessedPhoto(photo=photo, thumb=thumb, width=size[0], height=size[1])


def _shrunk(probe: ImageFile.ImageFile) -> Image.Image:
    if probe.format not in _FORMATS:
        raise PhotoRejectedError("unsupported_type")
    if getattr(probe, "is_animated", False) or getattr(probe, "n_frames", 1) > 1:
        raise PhotoRejectedError("animated")
    width, height = probe.size
    jpeg = probe.format == "JPEG"
    if max(width, height) > SMALL_SIDE or (not jpeg and width * height > SMALL_OTHER):
        raise PhotoRejectedError("too_big_pixels")
    if min(width, height) < 16:
        raise PhotoRejectedError("unreadable")
    if jpeg and probe.mode not in ("RGB", "L"):
        raise PhotoRejectedError("unsupported_type")
    share = min(1.0, PHOTO_SIDE / max(width, height))
    fits = (max(1, round(width * share)), max(1, round(height * share)))
    turn = _TURN.get(probe.getexif().get(0x0112, 1))
    if jpeg:
        probe.draft(probe.mode, fits)   # a half, a quarter or an eighth, never below what we keep
    probe.load()
    pixels: Image.Image = probe
    if probe.mode not in ("RGB", "L"):
        pixels = probe.convert("RGBA" if probe.mode in ("RGBA", "LA", "P") else "RGB")
    pixels = pixels.resize(fits, Image.Resampling.LANCZOS)
    probe.close()   # the large picture is not needed any more
    if turn is not None:
        pixels = pixels.transpose(turn)
    clean = Image.new("RGB", pixels.size, (255, 255, 255))   # the pixels only: no exif, no comment travels
    clean.paste(pixels, mask=pixels.getchannel("A") if pixels.mode == "RGBA" else None)
    return clean


def process(data: bytes, declared_type: str | None) -> ProcessedPhoto:
    if len(data) > MAX_UPLOAD_BYTES:
        raise PhotoRejectedError("too_large")
    if len(data) == 0:
        raise PhotoRejectedError("unreadable")
    if (
        declared_type is not None
        and declared_type.split(";")[0].strip().lower() not in ACCEPTED_TYPES
    ):
        raise PhotoRejectedError("unsupported_type")
    check_file(data)
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in _FORMATS:
                raise PhotoRejectedError("unsupported_type")
            if getattr(probe, "is_animated", False) or getattr(probe, "n_frames", 1) > 1:
                raise PhotoRejectedError("animated")
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise PhotoRejectedError("too_big_pixels")
            probe.load()
            oriented = ImageOps.exif_transpose(probe)
            pixels = (
                oriented.convert("RGBA")
                if oriented.mode in ("RGBA", "LA", "P")
                else oriented.convert("RGB")
            )
            if pixels.mode == "RGBA":
                flat = Image.new("RGB", pixels.size, (255, 255, 255))
                flat.paste(pixels, mask=pixels.getchannel("A"))
                pixels = flat
            clean = Image.new("RGB", pixels.size)
            clean.paste(pixels)
    except PhotoRejectedError:
        raise
    except Image.DecompressionBombError:
        raise PhotoRejectedError("too_big_pixels") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise PhotoRejectedError("unreadable") from None
    if min(clean.size) < 16:
        raise PhotoRejectedError("unreadable")
    photo, size = _encode(clean, PHOTO_SIDE, 85)
    thumb, _ = _encode(clean, THUMB_SIDE, 80)
    return ProcessedPhoto(photo=photo, thumb=thumb, width=size[0], height=size[1])
