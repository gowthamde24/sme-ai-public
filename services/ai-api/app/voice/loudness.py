"""One loudness for every voice (owner finding of 19 Nov 2026: "Calm is only quieter"). Voices of different engines and different speakers come out at different levels; a caller must not hear one voice louder than another, and the
Calm voice must not be the Warm voice turned down. Two pure tools on 16-bit mono little-endian PCM, no numpy:

  * `normalise_clip(pcm)`: a whole clip (a sample, a preview) gets ONE gain so the RMS of its spoken parts is exactly `TARGET_RMS` (clamped to MIN_GAIN..MAX_GAIN), then a peak limiter keeps every sample under `CEILING`.
  * `StreamNormaliser`: the same for a stream that arrives in pieces (a live call), one per voice for the whole call: the level of the voiced samples is followed with a slow memory, the gain moves toward the target by time and is ramped
    inside the piece (no click at the join), and the same limiter runs on every sample. Silence (below SILENCE_RMS) is never amplified: the gain is not changed by it and a quiet piece is passed through unchanged.

The target is a level on the digital scale of the audio as it is produced (24 kHz from the voice engines); it is the same for every voice, every language, every tone."""

# ruff: noqa: E501

from __future__ import annotations

import array
import math

TARGET_RMS = 3000.0     # about -20.8 dBFS: clear on a phone line, with room for peaks
CEILING = 29491         # the limiter's ceiling, 0.9 of full scale (about -0.9 dBFS): no sample ever goes above it
KNEE = 24000            # the limiter starts to bend a sample above this (a soft knee, so a peak is rounded, not chopped)
SILENCE_RMS = 300.0     # a frame below this is not speech: it never moves the level estimate or the gain
MIN_GAIN, MAX_GAIN = 0.25, 6.0   # 6.0 (15.6 dB): the quietest voice needs about 13 dB; the limiter holds the peaks, and silence is never raised
FRAME = 240             # 10 ms at 24 kHz: the unit in which "voiced" is judged
MEMORY_S = 2.0          # how long the stream's level estimate remembers
# Until this much SPEECH of a voice has been heard, a QUIET level is not trusted: the estimate is blended with a typical engine level, so the boost stays modest (30 Nov 2026: the gain was set from
# the first few milliseconds, which are the soft start of the first syllable, so the first word came out up to 8 dB louder than the rest of the sentence)
TRUST_S = 0.4
PRIOR_GAIN = 1.4
DOWN_S, UP_S = 0.04, 0.2   # how fast the gain follows, whatever the size of the pieces: down quickly (a loud word is never left loud), up gently (no jump)


def _samples(pcm: bytes) -> array.array[int]:
    out: array.array[int] = array.array("h")
    out.frombytes(pcm[: len(pcm) // 2 * 2])
    return out


def limit(value: float) -> int:
    """One sample through the soft limiter: unchanged up to KNEE, bent toward CEILING above it, never beyond."""
    mag = abs(value)
    if mag > KNEE:
        mag = KNEE + (CEILING - KNEE) * math.tanh((mag - KNEE) / (CEILING - KNEE))
    return int(round(math.copysign(min(mag, CEILING), value)))


def voiced(samples: array.array[int]) -> tuple[float, int]:
    """(the sum of squares, the number of samples) of the voiced frames of `samples`: frames of FRAME samples whose RMS is at least SILENCE_RMS."""
    energy, count = 0.0, 0
    for start in range(0, len(samples), FRAME):
        frame = samples[start : start + FRAME]
        if not frame:
            break
        e = float(sum(x * x for x in frame))
        if math.sqrt(e / len(frame)) >= SILENCE_RMS:
            energy += e
            count += len(frame)
    return energy, count


def rms_of(pcm: bytes) -> float:
    """The RMS of all samples of a clip (0 for an empty one)."""
    s = _samples(pcm)
    return math.sqrt(sum(x * x for x in s) / len(s)) if s else 0.0


def voiced_rms(pcm: bytes) -> float:
    """The RMS of the voiced frames of a clip (0 when there are none)."""
    energy, count = voiced(_samples(pcm))
    return math.sqrt(energy / count) if count else 0.0


def peak_of(pcm: bytes) -> int:
    s = _samples(pcm)
    return max((abs(x) for x in s), default=0)


def gain_for(level: float) -> float:
    return MAX_GAIN if level <= 0 else max(MIN_GAIN, min(MAX_GAIN, TARGET_RMS / level))


def normalise_clip(pcm: bytes) -> bytes:
    """A whole clip at the target level with the peak limiter. A clip with no voiced frame is returned as it is."""
    samples = _samples(pcm)
    energy, count = voiced(samples)
    if not count:
        return bytes(samples.tobytes())
    gain = gain_for(math.sqrt(energy / count))
    return array.array("h", (limit(x * gain) for x in samples)).tobytes()


class StreamNormaliser:
    """The stream form: feed it the pieces of one voice's audio in order; it returns the same number of bytes, at the target level."""

    def __init__(self, rate: int = 24000) -> None:
        self._rate = rate
        self._decay_per_sample = math.exp(-1.0 / (MEMORY_S * rate))
        self._energy = 0.0
        self._count = 0.0
        self._gain: float | None = None
        self._odd = b""
        self._heard = 0   # voiced samples of this voice so far (for TRUST_S)
        self._trim = 1.0  # the person's loudness choice (docs/contracts/voice-styles-ui.md): a factor on the target, applied AFTER the level is learned; the limiter still holds every peak

    @property
    def trim_db(self) -> float:
        return 20 * math.log10(self._trim)

    @trim_db.setter
    def trim_db(self, db: float) -> None:
        """The loudness choice in dB (0 = the one level every voice has). The gain follows it at the normal speed, so a change is never a click."""
        self._trim = 10 ** (max(-12.0, min(12.0, float(db))) / 20)

    @property
    def gain(self) -> float | None:
        return self._gain

    def new_piece(self) -> None:
        """The next audio is a separate piece of the same voice: what was learned stays; a half sample left over does not."""
        self._odd = b""

    def process(self, pcm: bytes) -> bytes:
        pcm = self._odd + pcm
        self._odd = pcm[len(pcm) // 2 * 2 :]
        samples = _samples(pcm)
        n = len(samples)
        if n == 0:
            return b""
        energy, count = voiced(samples)
        if count:
            fade = self._decay_per_sample**count
            self._energy = self._energy * fade + energy
            self._count = self._count * fade + count
            self._heard += count
        if self._gain is None and not count:
            return bytes(samples.tobytes())   # nothing voiced yet: pass the quiet start through unchanged
        if self._count:
            mean = self._energy / self._count
            trust = min(1.0, self._heard / (TRUST_S * self._rate))
            prior = (TARGET_RMS / PRIOR_GAIN) ** 2
            # only the BOOST is held back: audio that is already loud is turned down at once
            target = gain_for(math.sqrt(max(mean, trust * mean + (1.0 - trust) * prior))) * self._trim
        else:
            target = self._gain or 1.0
        if self._gain is None:
            start = end = target
        else:
            start = self._gain
            follow = DOWN_S if target < start else UP_S
            end = start + (target - start) * (1.0 - math.exp(-n / (follow * self._rate)))
        self._gain = end
        if n == 1:
            return array.array("h", [limit(samples[0] * end)]).tobytes()
        step = (end - start) / (n - 1)
        return array.array("h", (limit(x * (start + step * i)) for i, x in enumerate(samples))).tobytes()
