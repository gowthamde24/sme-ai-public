# ruff: noqa: E501
"""The phone-line sound ("A", chosen by the owner by ear on 10 Dec 2026): the voice and the background as a customer hears them on a call, the bass cut and the top cut, then a small lift and a safety limiter.
ONE definition for the previews and the website samples, so they cannot drift: a 2-pole Butterworth high-pass at 280 Hz, a 2-pole Butterworth low-pass at 3400 Hz (Q 0.7071, the same as ffmpeg `highpass=f=280:p=2,lowpass=f=3400:p=2`),
`volume=2.7dB`, then a peak limiter at 0.95 of full scale. Pure Python on 16-bit mono PCM (no numpy, like the rest of app/voice); a preview is a few seconds, so this takes well under a second.

  * `apply_pcm(pcm, rate)`: 16-bit little-endian mono PCM in, the same length out.
  * `apply_wav(wav)`: a mono 16-bit WAV file in, a WAV file out (the preview's own format).
  * `web_audio()`: the same numbers for the browser (the looped background plays through a high-pass, a low-pass, a gain and a limiter built from them).

The real call needs none of this: it already runs through the 8 kHz A-law line."""

from __future__ import annotations

import array
import io
import math
import wave

HIGHPASS_HZ = 280.0
LOWPASS_HZ = 3400.0
Q = 1 / math.sqrt(2)          # 2-pole Butterworth
MAKEUP_DB = 2.7               # what the cut takes out is lifted again, to the same speech level as before the cut
LIMIT = 0.95                  # of full scale (about -0.45 dBFS): a safety, not compression
_FULL = 32767
_KNEE = 0.80                  # the limiter starts to bend a sample above this fraction of full scale


class _Biquad:
    """One 2-pole section (RBJ cookbook), direct form I, in floats."""

    def __init__(self, kind: str, hz: float, rate: int) -> None:
        w0 = 2 * math.pi * min(hz, rate * 0.49) / rate
        alpha = math.sin(w0) / (2 * Q)
        cos = math.cos(w0)
        if kind == "highpass":
            b0, b1, b2 = (1 + cos) / 2, -(1 + cos), (1 + cos) / 2
        else:
            b0, b1, b2 = (1 - cos) / 2, 1 - cos, (1 - cos) / 2
        a0 = 1 + alpha
        self.b0, self.b1, self.b2 = b0 / a0, b1 / a0, b2 / a0
        self.a1, self.a2 = -2 * cos / a0, (1 - alpha) / a0
        self.x1 = self.x2 = self.y1 = self.y2 = 0.0

    def run(self, xs: list[float]) -> list[float]:
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        x1, x2, y1, y2 = self.x1, self.x2, self.y1, self.y2
        out: list[float] = []
        push = out.append
        for x in xs:
            y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1 = x1, x
            y2, y1 = y1, y
            push(y)
        self.x1, self.x2, self.y1, self.y2 = x1, x2, y1, y2
        return out


def _limited(value: float) -> int:
    """Unchanged up to the knee, bent toward LIMIT above it, never beyond."""
    knee, top = _KNEE * _FULL, LIMIT * _FULL
    mag = abs(value)
    if mag > knee:
        mag = knee + (top - knee) * math.tanh((mag - knee) / (top - knee))
    return int(math.copysign(mag, value))


def apply_pcm(pcm: bytes, rate: int) -> bytes:
    """The phone band on 16-bit mono little-endian PCM at `rate` Hz."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if not samples:
        return b""
    xs = [float(s) for s in samples]
    ys = _Biquad("lowpass", LOWPASS_HZ, rate).run(_Biquad("highpass", HIGHPASS_HZ, rate).run(xs))
    gain = 10 ** (MAKEUP_DB / 20)
    out = array.array("h", (_limited(y * gain) for y in ys))
    return out.tobytes()


def apply_wav(wav: bytes) -> bytes:
    """The phone band on a mono 16-bit WAV file; anything else (stereo, 8-bit, not a WAV) is returned as it came."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as r:
            if r.getnchannels() != 1 or r.getsampwidth() != 2:
                return wav
            rate = r.getframerate()
            pcm = r.readframes(r.getnframes())
    except (wave.Error, EOFError):
        return wav
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(apply_pcm(pcm, rate))
    return buf.getvalue()


def web_audio() -> dict[str, float]:
    """The same band as numbers for the browser: BiquadFilter 'highpass' and 'lowpass' (Q as given), a gain, and a limiter (a DynamicsCompressor: threshold -1 dB, ratio 20, attack 0.003)."""
    return {"highpass_hz": HIGHPASS_HZ, "lowpass_hz": LOWPASS_HZ, "q": round(Q, 4), "makeup_gain": round(10 ** (MAKEUP_DB / 20), 3), "makeup_db": MAKEUP_DB, "limit": LIMIT}
