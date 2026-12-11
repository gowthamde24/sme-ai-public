"""A very quiet background bed under OUR voice on a phone call (owner, 20 Nov 2026: the bed is wanted after all; reverses the 19 Nov "no ambient sound").

  * Mixed ONLY into the audio we send (`PhoneLine._emit`, one chunk at a time): the caller's audio and the speech recogniser never hear it, and nothing is added in front of the first sound: the bed is a pre-rendered loop in memory,
    each outgoing chunk gets the next stretch of it added, the output has exactly the length of the input (no buffer, no look-ahead, so zero added latency).
  * The level is fixed against the voice: the bed is scaled so its RMS is BED_DB (-28 dB, and 9 dB lower again while the voice speaks) under the voice's target level (app/voice/loudness.py makes every voice that loud), whatever level its file has. The sum goes
    through the same soft limiter as the voice, so it can never clip.
  * The loops are data files, `data/ambience/<name>.pcm` (8 kHz, 16-bit mono little-endian). A file that is missing, empty or odd gives NO background: a call never fails because of the bed. Ten of the files are
    RECORDINGS (CC0; `RECORDED`, scripts/make_real_beds.py, the sources and authors in data/ambience/LICENSES.csv; 10 Dec 2026); the others are a deterministic synthetic placeholder (scripts/make_ambience_placeholders.py, seeded).
    Whatever the file's own level, every bed is scaled when it is loaded to the same level under the voice, so the volume steps behave the same for every bed.
  * The setting is a closed word: quiet_office (the default) | shop | off. It sits in the Talk training document (`background`), is shown by GET/PUT how-assistant-speaks, and changes nothing the caller is told: the
    opening and the AI disclosure are not touched by anything in this module."""

# ruff: noqa: E501

from __future__ import annotations

import array
import logging
import math
import random
from functools import lru_cache
from pathlib import Path

from app.telephony.pcm import Resampler
from app.voice import loudness
from app.voice import phone_band as phone_band_mod

log = logging.getLogger("app.telephony.ambience")

BACKGROUNDS: tuple[str, ...] = ("off", "quiet_office", "busy_office", "call_centre", "shop", "market", "showroom", "clinic_reception", "home", "street", "supermarket", "dining", "school", "salon")   # the 10 of docs/contracts/voice-styles.md section 2, in that order, then the four recorded places of 10 Dec 2026 (dining is the restaurant bed: the plain word is a business type's id, which code never names)
# The beds that are RECORDINGS (CC0, listed with their authors in data/ambience/LICENSES.csv; scripts/make_real_beds.py); the others are the synthetic placeholders of `placeholder()`.
RECORDED: tuple[str, ...] = ("shop", "supermarket", "clinic_reception", "dining", "quiet_office", "busy_office", "street", "home", "school", "salon")
DEFAULT_BACKGROUND = "off"   # owner, 24 Nov 2026: a business that has not chosen hears no bed; a saved choice is never touched
# A business's own background volume (owner, 1 Dec 2026), in whole dB: the gain a rehearsal in the browser puts on the same loop in the pauses. -24 is the level every call had before (nobody's calls change until they move it).
# The range is 12 dB down to 6 dB up: at the loudest the bed is still, on average over its loop, 20 dB under the voice in the pauses and 24 dB under it while the voice speaks (a loop's own swell moves that by about 2 dB), so it can never bury speech.
VOLUME_REFERENCE_DB = -24   # the setting at which the bed plays at BED_DB below (the default until 1 Dec 2026). Saved choices are measured from HERE, so they sound as they did
VOLUME_DEFAULT_DB = -17     # 1 Dec 2026: the owner liked the website sample's level; only a business that has not chosen a level hears the change
VOLUME_MIN_DB = -36
VOLUME_MAX_DB = -14   # was -18; raised on 1 Dec 2026 to the level the owner asked for in the website samples (the default is unchanged)
BED_DB = -26.0                  # under the voice's own level, in the pauses: clearly there, never over the voice (planner, 30 Nov 2026: 25 to 30 dB under speech, measured on a real sample)
DUCK_DB = -4.0                  # while OUR voice speaks the bed goes this much lower (30 dB under): the voice always wins
DUCK_ABOVE = 0.25               # a chunk whose RMS is above this share of the voice target counts as speech (not a breath or a pause)
RELEASE_CHUNKS = 8              # the bed comes back over this many chunks after the voice stops (the duck itself takes one chunk: no word starts over a loud bed)
BED_RATE = 8000                 # the rate of the files
PREVIEW_DBFS = -22.5            # the level of the stored preview loops (measured; tests hold it)
MIN_LOOP_S = 2.0                # a shorter file is refused (it would sound like a buzz)
CROSSFADE_MS = 200              # the end of the loop is faded into its start, so the seam is not heard
DATA = Path(__file__).resolve().parent / "data" / "ambience"
LANGUAGES: tuple[str, ...] = ("en", "te", "hi", "kn", "ta", "ml", "mr")
# the words on the screen (a draft for a native read: Telugu, Hindi and the others are not reviewed)
LABELS: dict[str, dict[str, str]] = {
    "quiet_office": {"en": "Quiet office", "te": "ప్రశాంతమైన office", "hi": "शांत office", "kn": "ಶಾಂತ office", "ta": "அமைதியான office", "ml": "ശാന്തമായ office", "mr": "शांत office"},
    "shop": {"en": "Shop", "te": "షాప్", "hi": "दुकान", "kn": "ಅಂಗಡಿ", "ta": "கடை", "ml": "കട", "mr": "दुकान"},
    "off": {"en": "Off", "te": "వద్దు", "hi": "बंद", "kn": "ಬೇಡ", "ta": "வேண்டாம்", "ml": "വേണ്ട", "mr": "बंद"},
    # 25 Nov 2026, the seven new sounds (drafts for a native read, like the rest)
    "busy_office": {"en": "Busy office", "te": "బిజీ office", "hi": "व्यस्त office", "kn": "ಬ್ಯುಸಿ office", "ta": "பரபரப்பான office", "ml": "തിരക്കുള്ള office", "mr": "व्यस्त office"},
    "call_centre": {"en": "Call centre", "te": "కాల్ సెంటర్", "hi": "कॉल सेंटर", "kn": "ಕಾಲ್ ಸೆಂಟರ್", "ta": "கால் சென்டர்", "ml": "കോൾ സെന്റർ", "mr": "कॉल सेंटर"},
    "market": {"en": "Market", "te": "మార్కెట్", "hi": "बाज़ार", "kn": "ಮಾರುಕಟ್ಟೆ", "ta": "சந்தை", "ml": "ചന്ത", "mr": "बाजार"},
    "showroom": {"en": "Showroom", "te": "షోరూమ్", "hi": "शोरूम", "kn": "ಶೋರೂಮ್", "ta": "ஷோரூம்", "ml": "ഷോറൂം", "mr": "शोरूम"},
    "clinic_reception": {"en": "Clinic reception", "te": "క్లినిక్ reception", "hi": "क्लिनिक reception", "kn": "ಕ್ಲಿನಿಕ್ reception", "ta": "கிளினிக் reception", "ml": "ക്ലിനിക് reception", "mr": "क्लिनिक reception"},
    "home": {"en": "Home", "te": "ఇల్లు", "hi": "घर", "kn": "ಮನೆ", "ta": "வீடு", "ml": "വീട്", "mr": "घर"},
    "street": {"en": "Street", "te": "వీధి", "hi": "सड़क", "kn": "ರಸ್ತೆ", "ta": "தெரு", "ml": "തെരുവ്", "mr": "रस्ता"},
    # 10 Dec 2026, recorded places (drafts for a native read, like the rest)
    "supermarket": {"en": "Supermarket", "te": "సూపర్ మార్కెట్", "hi": "सुपरमार्केट", "kn": "ಸೂಪರ್ ಮಾರ್ಕೆಟ್", "ta": "சூப்பர் மார்க்கெட்", "ml": "സൂപ്പർമാർക്കറ്റ്", "mr": "सुपरमार्केट"},
    "dining": {"en": "Restaurant", "te": "రెస్టారెంట్", "hi": "रेस्तराँ", "kn": "ರೆಸ್ಟೋರೆಂಟ್", "ta": "உணவகம்", "ml": "റെസ്റ്റോറന്റ്", "mr": "रेस्टॉरंट"},
    "school": {"en": "School", "te": "స్కూల్", "hi": "स्कूल", "kn": "ಶಾಲೆ", "ta": "பள்ளி", "ml": "സ്കൂൾ", "mr": "शाळा"},
    "salon": {"en": "Salon", "te": "సెలూన్", "hi": "सैलून", "kn": "ಸೆಲೂನ್", "ta": "சலூன்", "ml": "സലൂൺ", "mr": "सलून"},
}


def volume(word: object) -> int | None:
    """A saved volume as stored; None: not chosen (or not a number in range): the default level."""
    return word if type(word) is int and VOLUME_MIN_DB <= word <= VOLUME_MAX_DB else None


def volume_change_db(saved: object) -> int:
    """How far the bed is moved from BED_DB, in dB: by the saved volume, else by the default level, both measured from VOLUME_REFERENCE_DB."""
    chosen = volume(saved)
    return (VOLUME_DEFAULT_DB if chosen is None else chosen) - VOLUME_REFERENCE_DB


def browser_bed(sound: str, preview_url: str | None, saved_volume: object = None, *, phone_band: bool = False) -> dict[str, object] | None:
    """What a rehearsal in the browser loops as the call's background: the sound's own stored loop, and the gains that put it where a call has it (in the pauses, and while the assistant speaks).
    The stored loops are at PREVIEW_DBFS; the voice is at the target level of app/voice/loudness.py.
    `phone_band` (the "Hear it" rehearsal, VOICE_STYLES): adds `phone_band`, the numbers of the phone-line filter (app/voice/phone_band.py) the browser plays the loop through, as the sample's voice has been through it."""
    if sound == "off" or sound not in BACKGROUNDS or not preview_url:
        return None
    voice_dbfs = 20 * math.log10(loudness.TARGET_RMS / 32768)
    gain = round(voice_dbfs + BED_DB - PREVIEW_DBFS + volume_change_db(saved_volume), 1)
    bed: dict[str, object] = {"id": sound, "url": preview_url, "gain_db": gain, "speaking_gain_db": round(gain + DUCK_DB, 1)}
    if phone_band:
        bed["phone_band"] = phone_band_mod.web_audio()
    return bed


def bed_rms() -> float:
    """The RMS the bed has in the mix: BED_DB under the voice's target level."""
    return loudness.TARGET_RMS * 10 ** (BED_DB / 20)


def valid(word: object) -> str:
    """A setting word as stored (anything unknown or missing is the default)."""
    return word if isinstance(word, str) and word in BACKGROUNDS else DEFAULT_BACKGROUND


def make_loop(pcm: bytes, rate: int = BED_RATE, crossfade_ms: int = CROSSFADE_MS) -> bytes:
    """A recording made into a loop with no seam: the last `crossfade_ms` are faded out while the first `crossfade_ms` fade in over them, and the loop is the rest. The end of the loop then runs on into its start."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    n = min(rate * crossfade_ms // 1000, len(samples) // 3)
    if n < 2:
        return bytes(samples.tobytes())
    body = samples[: len(samples) - n]
    for i in range(n):
        w = (i + 1) / (n + 1)   # 0 -> 1: the weight of the start of the recording
        body[i] = max(-32768, min(32767, int(round(samples[len(samples) - n + i] * (1 - w) + samples[i] * w))))
    return bytes(body.tobytes())


def scale_to(pcm: bytes, rms: float) -> bytes:
    """The loop with a constant gain so its RMS is `rms` (silence stays silence)."""
    current = loudness.rms_of(pcm)
    if current <= 0:
        return pcm
    gain = rms / current
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    return array.array("h", (max(-32768, min(32767, int(round(x * gain)))) for x in samples)).tobytes()


def mix_ducked(voice: bytes, bed: bytes, gain_from: float, gain_to: float) -> bytes:
    """`mix` with the bed's gain moving in a straight line from `gain_from` to `gain_to` over the chunk (a duck or a release without a click). Same length as `voice`."""
    v = array.array("h")
    v.frombytes(voice[: len(voice) // 2 * 2])
    b = array.array("h")
    b.frombytes(bed[: len(v) * 2])
    n = max(len(v), 1)
    out = array.array("h", (loudness.limit(x + y * (gain_from + (gain_to - gain_from) * (i + 1) / n)) for i, (x, y) in enumerate(zip(v, b, strict=False))))
    out.extend(v[len(b) :])
    return out.tobytes() + voice[len(voice) // 2 * 2 :]


def mix(voice: bytes, bed: bytes) -> bytes:
    """`voice` plus `bed` (same length or longer), sample by sample, through the soft limiter. The answer has exactly the length of `voice`."""
    v = array.array("h")
    v.frombytes(voice[: len(voice) // 2 * 2])
    b = array.array("h")
    b.frombytes(bed[: len(v) * 2])
    out = array.array("h", (loudness.limit(x + y) for x, y in zip(v, b, strict=False)))
    out.extend(v[len(b) :])   # (a bed that is too short leaves the rest of the voice as it is)
    tail = voice[len(voice) // 2 * 2 :]
    return out.tobytes() + tail


class Bed:
    """One call's bed: the shared loop and this call's own position in it. `mix_into(chunk)` returns the chunk with the next stretch of the loop added; it advances by exactly the chunk's length."""

    def __init__(self, loop: bytes, level: float = 1.0) -> None:
        if len(loop) // 2 * 2 != len(loop) or len(loop) < 4:
            raise ValueError("a bed is whole 16-bit samples")
        self._loop = loop
        self._pos = 0   # in bytes, always even
        self._gain = 1.0   # the duck: 1.0 = the bed at its own level
        self.level = level   # the business's volume, as a factor on top of the duck (1.0 = the default level): in the pauses and under our words alike

    def frame(self, n_bytes: int) -> bytes:
        """The next `n_bytes` (even) of the bed, running round the loop."""
        n_bytes -= n_bytes % 2
        out = bytearray()
        while len(out) < n_bytes:
            take = min(n_bytes - len(out), len(self._loop) - self._pos)
            out += self._loop[self._pos : self._pos + take]
            self._pos = (self._pos + take) % len(self._loop)
        return bytes(out)

    def mix_into(self, chunk: bytes) -> bytes:
        """The chunk with the next stretch of the bed added, ducked while the chunk is speech: down within this chunk, back up over RELEASE_CHUNKS. The same length in and out."""
        speaking = loudness.rms_of(chunk) > loudness.TARGET_RMS * DUCK_ABOVE
        floor = 10 ** (DUCK_DB / 20)
        target = floor if speaking else min(1.0, self._gain + (1.0 - floor) / RELEASE_CHUNKS)
        before, self._gain = self._gain, target
        return mix_ducked(chunk, self.frame(len(chunk)), before * self.level, target * self.level)


@lru_cache(maxsize=32)   # every bed at both line rates (8 and 16 kHz) fits: a loop is made once, not again for the next call
def _loop(name: str, rate: int, directory: str) -> bytes | None:
    path = Path(directory) / f"{name}.pcm"
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) < BED_RATE * 2 * MIN_LOOP_S:
        log.warning("ambience_refused name=%s reason=too_short", name)
        return None
    pcm = make_loop(raw)
    if rate != BED_RATE:
        pcm = Resampler(BED_RATE, rate).process(pcm)
    return scale_to(pcm, bed_rms())


def load_bed(name: str, rate: int = BED_RATE, directory: Path | None = None, volume_db: object = None) -> Bed | None:
    """A new Bed of the named background at the line's sample rate, or None (off, unknown, file missing or unusable). Never raises."""
    if name not in BACKGROUNDS or name == "off":
        return None
    try:
        loop = _loop(name, rate, str(directory or DATA))
        return Bed(loop, 10 ** (volume_change_db(volume_db) / 20)) if loop else None
    except Exception as exc:  # noqa: BLE001 - never a failed call because of the bed
        log.warning("ambience_unavailable name=%s %s", name, exc.__class__.__name__)
        return None


def placeholder(name: str, seconds: float = 8.0, seed: int = 20261120, rate: int = BED_RATE) -> bytes:
    """The deterministic synthetic bed that ships until real recordings exist: seeded noise through one-pole filters (`quiet_office`: a low hum with a slow swell; `shop`: a brighter murmur with soft, sparse bumps).
    Same name and seed give the same bytes on every machine."""
    if name in RECIPES:
        return _recipe_bed(name, seconds, seed, rate)
    rng = random.Random(f"{name}:{seed}")  # noqa: S311 - a sound, not a secret
    n = int(seconds * rate)
    low, mid = 0.0, 0.0
    a_low, a_mid = (0.04, 0.0) if name == "quiet_office" else (0.03, 0.35)
    out = array.array("h")
    bump = 0.0
    for i in range(n):
        white = rng.uniform(-1.0, 1.0)
        low += a_low * (white - low)
        mid += a_mid * (white - mid) if a_mid else 0.0
        swell = 0.75 + 0.25 * math.sin(2 * math.pi * i / (rate * 3.1))
        if name == "shop":
            if rng.random() < 2.0 / rate:
                bump = 0.8
            bump *= 0.9992
            value = (low * 2.0 + mid * 0.8 + bump * rng.uniform(-1.0, 1.0) * 0.3) * swell
        else:
            value = low * 3.0 * swell
        out.append(max(-32768, min(32767, int(value * 6000))))
    return scale_to(out.tobytes(), 1500.0)


# (low-pass a, band a, low gain, band gain, swell seconds, swell depth, bursts per second, burst gain, burst decay per sample): the seven sounds of 25 Nov 2026, own-made like the two before them (seeded filtered noise: a hum, a murmur made of
# short rises and falls, now and then a click or a swell). Nothing is recorded or downloaded, so no licence applies (docs/licences/background-sounds.md); real recordings can replace any file later with no code change.
RECIPES: dict[str, tuple[float, float, float, float, float, float, float, float, float]] = {
    "busy_office": (0.03, 0.30, 1.4, 1.2, 2.3, 0.30, 7.0, 0.25, 0.9985),
    "call_centre": (0.03, 0.35, 1.2, 1.5, 1.7, 0.35, 12.0, 0.30, 0.9980),
    "market": (0.025, 0.42, 1.0, 1.8, 1.4, 0.40, 9.0, 0.45, 0.9975),
    "showroom": (0.035, 0.20, 2.0, 0.6, 4.0, 0.20, 0.6, 0.35, 0.9992),
    "clinic_reception": (0.04, 0.18, 2.4, 0.5, 5.0, 0.15, 0.4, 0.20, 0.9990),
    "home": (0.035, 0.12, 2.0, 0.3, 6.0, 0.10, 0.25, 0.15, 0.9993),
    "street": (0.018, 0.25, 3.2, 1.0, 6.5, 0.55, 1.4, 0.50, 0.9996),
}


def _recipe_bed(name: str, seconds: float, seed: int, rate: int) -> bytes:
    a_low, a_mid, g_low, g_mid, swell_s, depth, burst_rate, burst_gain, decay = RECIPES[name]
    rng = random.Random(f"{name}:{seed}")  # noqa: S311 - a sound, not a secret
    n = int(seconds * rate)
    low = mid = bump = 0.0
    out = array.array("h")
    for i in range(n):
        white = rng.uniform(-1.0, 1.0)
        low += a_low * (white - low)
        mid += a_mid * (white - mid)
        swell = (1.0 - depth) + depth * math.sin(2 * math.pi * i / (rate * swell_s))
        if rng.random() < burst_rate / rate:
            bump = 1.0
        bump *= decay
        value = (low * g_low + mid * g_mid * 0.5 + bump * rng.uniform(-1.0, 1.0) * burst_gain) * swell
        out.append(max(-32768, min(32767, int(value * 6000))))
    return scale_to(out.tobytes(), 1500.0)
