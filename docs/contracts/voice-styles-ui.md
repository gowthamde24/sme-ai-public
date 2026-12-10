# Contract: ready-made voice styles, loudness and the background place (C1 -> C2), 10 Dec 2026
Status: **built on a branch, held** (no migration). Owner, 10 Dec 2026: "remove the Adjust button; pre-built modulations by us with a different name; for all the voices just one more option: loudness, and background noise: shop, supermarket, different kinds, so the user decides; remove the Adjust of pitch and the rest."
Switch: API `VOICE_STYLES` (default off; needs `VOICE_OPTIONS`). **Off: nothing below exists** (the list has no `voice_styles` or `loudness`; a request that names `voice_style`, `loudness` or `background` is 422 `option_not_supported`) and the screen keeps "Adjust" (docs/contracts/voice-options-preview.md, unchanged and still accepted: old saved options keep working, a document saved before today behaves exactly as before).
The web draws the new panel when the list carries `voice_styles`. It never sends a pace, a pitch or a temperature: the SERVER maps a style to each engine's settings (Sarvam, Cartesia) and language.

## 1. The voice list (`GET /v1/tenants/{t}/ai-assistant/voices`) gets, when the switch is on
* top level `voice_styles`: `[{ "id": "natural|warm|calm|brisk|clear", "label": {"en","te","hi","kn"}, "blurb": {"en","te","hi","kn"}, "default": bool }]` (`natural` is the default; a workspace that has chosen nothing hears the voice as before, nothing changes for anyone until they choose). The names are a working set; the owner chooses the final names at review. The Telugu, Hindi and Kannada words are drafts for a native read.
* top level `loudness`: `[{ "id": "soft|normal|loud", "label": {...four languages}, "db": -4|0|4, "default": bool }]`. Loudness is a gain AFTER the one level every voice is given (app/voice/loudness.py); the engine's own volume is NOT what it sets (that level is made equal on purpose), and the limiter still holds every peak.
* every voice item's `saved_options` may now also carry `voice_style` and `loudness`. `controls` and `no_controls` stay for old clients; the new screen does not draw them.

## 2. What a style does (server side, per engine; the numbers are in `app/conversation/voice_styles.py`)
| style | Sarvam | Cartesia |
|---|---|---|
| natural | the engine's own sound, temperature 0.72 in Hindi and 0.70 in Kannada (as the owner's landing samples of 10 Dec) | the engine's own sound (one voice, te-pavan, 0.94) |
| warm | pitch 0.15, temperature 0.7 (the approved Warm preset) | speed 0.97 |
| calm | pace 0.88, pitch -0.08, temperature 0.55 | speed 0.88, emotion sympathetic (English only) |
| brisk | pace 1.15, temperature 0.5 | speed 1.15 |
| clear | pitch -0.05, temperature 0.35 | emotion neutral (English only) |
A style changes the DELIVERY of the voice only. The words the assistant says stay the workspace's own speaking tone ("How your assistant speaks"). What the person set by number (old clients) still wins over a style's numbers.

## 3. Hear it: `POST /v1/tenants/{t}/ai-assistant/voices/options-preview` (Owner or Admin) takes, besides the old fields, `voice_style`, `loudness`, `background` and `background_volume_db`
* `voice_style` and `loudness` are closed words (422 `option_not_supported` for any other). They are part of the preview id, so a different style or loudness is a new render and the same again is free.
* `background` (a place) and `background_volume_db` (-36..-14, else 422 `option_out_of_range`; not sent: the workspace's saved one, else the default) do NOT change the audio. The answer carries `background`: `{ "id", "url": "/v1/background-samples/<id>.mp3", "gain_db", "speaking_gain_db" }` (the browser loops it under the sample with these gains, exactly as the call rehearsal does; `null` for Off or nothing sent).
* "Use this voice" (`PUT .../voices` with `options`) saves `voice_style` and `loudness` only if they were the ones heard (409 `options_not_heard` otherwise), in the workspace's Talk training document under `voice_options[<language>]`.

## 4. The background place (no new route: how-assistant-speaks as before)
`GET/PUT /v1/tenants/{t}/ai-assistant/how-assistant-speaks` keeps `background` and `background_volume_db`. The places are now twelve: `off`, `quiet_office`, `busy_office`, `call_centre`, `shop`, `market`, `showroom`, `clinic_reception`, `home`, `street`, **`supermarket`, `restaurant`** (new; each has words in seven languages and a 6 s preview at `GET /v1/background-samples/<id>.mp3`). The two new loops are synthetic PLACEHOLDERS, like all of them, until recordings replace them.
* Suggested volume steps for the screen: **Quiet -29** (the quiet, still audible level of the owner's samples), **Medium -23**, **Clear -17** (today's default level); any whole dB in -36..-14 is still valid, so what a business already saved stays. Nothing in the call changes: the bed is mixed only into what we send, ducked under our voice.
* The web's own closed list of places (`apps/web/lib/talk-training/speaks.ts` `BACKGROUNDS`) must gain the two new words before the API switch goes on.

## 5. Calls
Inbound and outbound calls read the saved choices through the same function (`voice_options.saved_for`, called once in `app/telephony/inbound_routes.py` `_prepare` for both directions): the style's settings go to the voice engine, the loudness gain to the call's level stage. The small listening sounds and the Live talk in the browser do not use the per-voice options (as before).
