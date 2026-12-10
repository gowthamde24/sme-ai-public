# Contract: ready-made voice styles, loudness and the background place (C1 -> C2), 10 Dec 2026
Status: **built on a branch, held** (no migration). Owner, 10 Dec 2026: "remove the Adjust button; pre-built modulations by us with a different name; for all the voices just one more option: loudness, and background noise: shop, supermarket, different kinds, so the user decides; remove the Adjust of pitch and the rest."
Switch: API `VOICE_STYLES` (default off; needs `VOICE_OPTIONS`). **Off: nothing below exists** (the list has no `voice_styles` or `loudness`; a request that names `voice_style`, `loudness` or `background` is 422 `option_not_supported`) and the screen keeps "Adjust" (docs/contracts/voice-options-preview.md, unchanged and still accepted: old saved options keep working, a document saved before today behaves exactly as before).
The web draws the new panel when the list carries `voice_styles`. It never sends a pace, a pitch or a temperature: the SERVER maps a style to each engine's settings (Sarvam, Cartesia) and language.

## 1. The voice list (`GET /v1/tenants/{t}/ai-assistant/voices`) gets, when the switch is on
* top level `voice_styles`: `[{ "id": "flat|calm|warm|energetic|clear", "label": {"en","te","hi","kn"}, "blurb": {"en","te","hi","kn"}, "default": bool }]` (in this order; `flat` is the default and the one the screen preselects. A workspace that has SAVED nothing still hears the voice as before: nothing changes for anyone until they press Use this voice). The names are the owner's ("flat, calm, energetic, like that"; 10 Dec 2026). The Telugu, Hindi and Kannada words are drafts for a native read.
* top level `loudness`: `[{ "id": "soft|normal|loud", "label": {...four languages}, "db": -4|0|4, "default": bool }]`. Loudness is a gain AFTER the one level every voice is given (app/voice/loudness.py); the engine's own volume is NOT what it sets (that level is made equal on purpose), and the limiter still holds every peak.
* every voice item's `saved_options` may now also carry `voice_style` and `loudness`. `controls` and `no_controls` stay for old clients; the new screen does not draw them.

## 2. What a style does (server side, per engine; the numbers are in `app/conversation/voice_styles.py`)
| style | Sarvam | Cartesia |
|---|---|---|
| flat (default) | temperature 0.3, loudness 0.85 (the Divya-like delivery of the accepted samples) | speed 0.97, **no emotion tag** (taken out even when the speaking style or the voice brings one) |
| calm | pace 0.88, pitch -0.08, temperature 0.55 | speed 0.88, emotion sympathetic (English only) |
| warm | pitch 0.15, temperature 0.7 (the approved Warm preset) | speed 0.97 |
| energetic (was "brisk") | pace 1.15, temperature 0.5 | speed 1.15 |
| clear | pitch -0.05, temperature 0.35 | emotion neutral (English only) |
A style changes the DELIVERY of the voice only. The words the assistant says stay the workspace's own speaking tone ("How your assistant speaks"). What the person set by number (old clients) still wins over a style's numbers.

## 3. Hear it: `POST /v1/tenants/{t}/ai-assistant/voices/options-preview` (Owner or Admin) takes, besides the old fields, `voice_style`, `loudness`, `background` and `background_volume_db`
* `voice_style` and `loudness` are closed words (422 `option_not_supported` for any other). They are part of the preview id, so a different style or loudness is a new render and the same again is free.
* `background` (a place) and `background_volume_db` (-36..-14, else 422 `option_out_of_range`; not sent: the workspace's saved one, else the default) do NOT change the audio. The answer carries `background`: `{ "id", "url": "/v1/background-samples/<id>.mp3", "gain_db", "speaking_gain_db" }` (the browser loops it under the sample with these gains, exactly as the call rehearsal does; `null` for Off or nothing sent) and, new, `phone_band` (see 3a).
* "Use this voice" (`PUT .../voices` with `options`) saves `voice_style` and `loudness` only if they were the ones heard (409 `options_not_heard` otherwise), in the workspace's Talk training document under `voice_options[<language>]`.

## 3a. Hear it sounds like a phone call (owner, 10 Dec 2026: "the previews should be like that, so that customers can feel how their customers will hear the voices")
The owner chose the phone sound "A" by ear. With the switch on, the audio of `options-preview` is the render **through the phone band**, applied by the server after the cache (one stored render, filtered on the way out, never twice): a 2-pole Butterworth high-pass at 280 Hz and low-pass at 3400 Hz (Q 0.7071, the same as ffmpeg `highpass=f=280:p=2,lowpass=f=3400:p=2`), `+2.7 dB`, a peak limiter at 0.95. One function, `app/voice/phone_band.py` (`apply_pcm`, `apply_wav`, `web_audio`), so the previews and the website samples (ffmpeg line in `reports/phone-sound-A-filter.md`) cannot drift. Measured on a tone: 100 Hz is 14 dB or more below the middle of the voice, 60 Hz 20 dB, 6 kHz 10 dB, 8 kHz 14 dB; a steady offset is removed completely (a 2-pole filter cannot be a wall, it is the phone's own slope).
The background loop is mixed in the browser, so `background.phone_band` gives the numbers to play it through the same band: `{ "highpass_hz": 280, "lowpass_hz": 3400, "q": 0.7071, "makeup_gain": 1.364, "makeup_db": 2.7, "limit": 0.95 }`. **Web:** play the voice file as it is (the server has filtered it already, do NOT filter it again) and play the LOOP alone through this chain: `BiquadFilterNode` highpass `highpass_hz` Q `q` -> `BiquadFilterNode` lowpass `lowpass_hz` Q `q` -> `GainNode` `makeup_gain` -> `DynamicsCompressorNode` (threshold -1 dB, ratio 20, attack 0.003) -> speakers, with the loop's own `gain_db`/`speaking_gain_db` before the chain. **Web Audio reads `Q` in dB** for highpass and lowpass nodes, and `q` here is the plain (linear) Q: set `node.Q.value = 20 * Math.log10(q)`, so `0.7071` becomes `-3.01` (passing `0.7071` straight in would leave a bump at both edges). Switch off: no filter, the audio is the engine's as before. A real call needs no filter (it already runs through the 8 kHz A-law line); the Live talk in the browser is unchanged.

## 4. The background place (no new route: how-assistant-speaks as before)
`GET/PUT /v1/tenants/{t}/ai-assistant/how-assistant-speaks` keeps `background` and `background_volume_db`; the places are the ones in `GET .../how-assistant-speaks` `background.options` (each with words in seven languages and a 6 s preview at `GET /v1/background-samples/<id>.mp3`). The ten places Off, Shop, Supermarket, Clinic reception, Restaurant, Quiet office, Street, Home, School, Salon (the owner: "we just provide background noise to select") are served once the separate recorded-beds change is released: its words are `shop, supermarket, clinic_reception, dining, quiet_office, street, home, school, salon` (plus busy_office, call_centre, market, showroom, which stay in the list). The screen shows the ones the API lists.
* Suggested volume steps for the screen: **Quiet -29** (the quiet, still audible level of the owner's samples), **Medium -23**, **Clear -17** (today's default level); any whole dB in -36..-14 is still valid, so what a business already saved stays. Nothing in the call changes: the bed is mixed only into what we send, ducked under our voice.
* The web draws the list it is given; its own closed list of places (`apps/web/lib/talk-training/speaks.ts` `BACKGROUNDS`) must gain any new word before the API serves it.

## 5. Calls
Inbound and outbound calls read the saved choices through the same function (`voice_options.saved_for`, called once in `app/telephony/inbound_routes.py` `_prepare` for both directions): the style's settings go to the voice engine, the loudness gain to the call's level stage. The small listening sounds and the Live talk in the browser do not use the per-voice options (as before).

## 6. The voices of the website samples (owner, 10 Dec 2026: "all previews should be available, and our tuned voices also should be available")
Source: the manifest of the 40 samples the owner approved. Data: `voices.json` `house`. Everything here exists only while `VOICE_STYLES` is on.
* **Seven more voices in the list.** In Telugu, five voices of the Hindi list speaking Telugu: `te-esha` (woman), `te-anuj`, `te-atharv`, `te-dev`, `te-rehan` (men). The same engine voice, the Telugu usual voice of that gender as the fallback. In Kannada, two variants: `kn-chaitra_high` ("Chaitra (higher)", pitch +0.12) and `kn-prakash_steady` ("Prakash (slower)", speed 0.95). No Hindi or Telugu voice speaks Kannada (the owner heard them as fake).
* **Each voice item** gets `sample_voice`: `true` for the voices the samples used (including these seven), `false` for the others, `null` with the switch off. The screen may show them first. Their ids are saved with `PUT .../voices` like any other; with the switch off a new choice of one of the seven is a 422, and a workspace that already chose one keeps it (it still speaks, and still shows in its list).
* **The numbers each was tuned with** are used by the **Flat** style (the default on the screen): Cartesia speed 1.0 (Divya, Deepthi, Pavan, Prakash), 0.97 (the others), 0.95 (Prakash slower); Sarvam temperature 0.3 and loudness 0.85; Chetan temperature 0.25, loudness 0.65 and 2.3 dB lower after the one level every voice is given. So Hear it with Flat, and the calls after Use this voice, sound as the sample did (the words of the sample calls are not part of a voice). Another style uses its own numbers.
* **The Telugu man's default** is Pavan (Cartesia) while the switch is on, instead of Tarun (Sarvam), which the owner rejected (`house.defaults`). Only a workspace that has chosen no Telugu voice changes; a saved choice, Tarun included, stays. The web need not do anything: `default_id` and `active_id` say it.
* **Hear it** works for every voice of the list in its own language, through the phone band (3a). Tamil and Malayalam voices now say Tamil and Malayalam lines (before, English); the lines are drafts for a native read.
* The seven have no pre-recorded sample file (`sample_ready: false`): use Hear it. The files can be rendered with `scripts/voice_catalogue_samples.py`, which spends provider credits.

### Voices per language with the switch on
| language | voices (women / men) | of which sample voices |
|---|---|---|
| Telugu | 18 (10 / 8) | 12: Divya, Deepthi, Ramya, Shanti, Sindhu, Esha; Pavan, Vikram, Anuj, Atharv, Dev, Rehan |
| Kannada | 9 (6 / 3) | 5: Chaitra, Chaitra (higher); Prakash, Prakash (slower), Chetan |
| Hindi | 128 (75 / 53) | 10: Meera, Aparna, Esha, Riva, Roopa, Sana; Anuj, Atharv, Dev, Rehan |
| English | 72 (44 / 28) | 6: Neha, Roopa, Simran (two), Zarina; Sunny |
| Tamil | 11 (5 / 6) | none |
| Malayalam | 2 (1 / 1) | none |
