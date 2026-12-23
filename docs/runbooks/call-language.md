# Which language a caller speaks: what the detector really does

`app/telephony/language_ear.py`, `TELEPHONY_LANGUAGE_LISTEN_TURNS` (off by default). Measured on 23 Dec 2026 against Sarvam's realtime speech to text with the scripted October comparison clips (six per language, 1.9 to 3.5 s, typed references; no caller's audio). "Telephone sound" is 300 to 3400 Hz, 8 kHz A-law, through the call's own decoder.

**First set-up: `language_code=auto`, the call's short pause rule (300 to 420 ms).** Right language out of six:

| spoken | telephone | clean | confidence when right (telephone) | when wrong (telephone) |
|---|---|---|---|---|
| English | 6 | 6 | 0.97 to 1.00 | none |
| Telugu | 2 | 2 | 0.88, 0.95 | 0.35 to 0.69 (clean: up to 0.84) |
| Kannada | 3 | 3 | 0.83 to 0.97 | 0.30 to 0.59 |
| Hindi | 1 | 1 | 0.96 | 0.40 to 0.77 |

Every wrong answer was "English", written in Latin letters, and all came from clips of 2.7 s or less. No Telugu clip was taken for Kannada or the reverse. `stream_type` and `mode` changed nothing. `saaras:v4` gave the same languages and **no confidence at all**, so the detector stays on `saaras:v3-realtime` whatever model the calls use.

**Set-up in use: a pause of 1000 ms for the detector, and Sarvam's `end` message when the call's own recogniser has finished the turn.** All 24 Telugu, Kannada, Hindi and English clips, telephone sound, through the real code on a Telugu line:

| spoken | right | confidence |
|---|---|---|
| Telugu | 6 of 6 | 0.88 to 0.96 |
| Kannada | 6 of 6 | 0.72 to 0.97 |
| Hindi | 6 of 6 | 0.95 to 0.97 |
| English | 6 of 6 | 0.95 to 1.00 |

As nine calls of two turns (Kannada, Hindi, English), eight switched at the second answer. One English call did not: its second sentence had none of the small words the rule asks for.

A Telugu caller who must not switch, 36 turns, **no switch**:

| sound | heard as |
|---|---|
| the six Telugu clips with street noise, and with a quiet Hindi voice behind them | Telugu 12 of 12, 0.87 to 0.97 |
| made speech, two voices: price, WhatsApp and payment questions full of English product words | Telugu 6 of 6, 0.67 to 0.84 |
| made speech: a list of English product words only | English 4 of 4, 0.97 to 0.98 |
| made speech: "hello", "ok", two names, ten digits in English | English 10 of 10, 0.52 to 1.00 |
| made speech: ten digits in Telugu | Telugu 4 of 4, 0.92 to 0.98 |

So for names, numbers and product words the confidence does not protect a Telugu call; the rule about small words does.

| | |
|---|---|
| Limit for Telugu, Kannada, Hindi | 0.6 (lowest right answer 0.67; a wrong one never named an Indian language) |
| Limit for English | 0.9 (right from 0.95; the first set-up was wrong up to 0.84) |
| Detector ready after the call's own words | 196 to 445 ms, mostly about 300 ms |
| So a reply waits | 0 ms, except while a run of another language is open: 239 to 421 ms measured, 500 ms at most |

Not measured: real callers, loud noise, two people talking at once, one- and two-word turns in Kannada or Hindi.

Repeat it with `scripts/call_language_check.py` (paid, prints the cost first).
