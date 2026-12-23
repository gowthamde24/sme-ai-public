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

**Set-up in use: a pause of 1000 ms for the detector, and Sarvam's `end` message when the call's own recogniser has finished the turn.** Seven different short clips that the first set-up had called English (Telugu 2, Kannada 3, Hindi 2), telephone sound: all seven right, 0.72 to 0.97. Two short Kannada turns through the real code switched the call at the second answer.

| | |
|---|---|
| Limit for Telugu, Kannada, Hindi | 0.6 (lowest right answer 0.72; a wrong one never named an Indian language) |
| Limit for English | 0.9 (wrong up to 0.77 as telephone sound and 0.84 clean, right from 0.97) |
| Detector ready after the call's own words | 58 to 445 ms, mostly about 300 ms |
| So a reply waits | 0 ms, except after a turn in another language: about 300 ms, 500 ms at most |

Not measured: noise, two people talking, one- and two-word turns, real callers. English was not run again with the second set-up.

Repeat it with `scripts/call_language_check.py` (paid, prints the cost first).
