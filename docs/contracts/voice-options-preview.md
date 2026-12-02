# Voice options beside each voice, and one "Hear it" that plays ALL of them (2 Dec 2026)

Owner: "make options available to set speed beside each voice, and also other if any ... it should play the voice according to the options selected. It should consider all the options and play the preview, not only one sound." Later the same day: "dont put the cap, we have credits, use it no problem."
Server: C1. Screens: C2 (`reports/c2-voice-options-layout-plan-2dec.md`, its eight questions are answered in section 9). Status: DRAFT for C2, then built and tested by C1 (no screen depends on anything not in this file).

Switch: `VOICE_OPTIONS` (off by default; on for staging). Off: every route below answers `404 no_preview` and the voice list has no `controls`, so the screen draws no "Adjust" button.

## 1. The controls (one list for the whole product)

Names are the same for every provider; the server maps them to what each engine really has. A control a voice does not have is **not accepted** (422), never ignored.

| control | meaning | unit and range | step | default | Cartesia voice | Sarvam voice | maps to |
|---|---|---|---|---|---|---|---|
| `speed` | how fast it talks | factor, 0.75 to 1.25 (1.0 = the voice's own pace) | 0.05 | 1.0 | yes | yes | Cartesia `generation_config.speed`; Sarvam `pace` |
| `volume` | how loud | factor, 0.5 to 1.5 | 0.1 | 1.0 | yes | yes | Cartesia `volume`; Sarvam `loudness` |
| `pitch` | how high | -0.3 to 0.3 | 0.05 | 0 | no | yes | Sarvam `pitch` |
| `variation` | how lively or flat (expressiveness) | 0.3 to 0.9 | 0.05 | the voice's own (0.5 for Telugu on Sarvam) | no | yes | Sarvam `temperature` |
| `address` | what it calls the person (Telugu only) | `auto` \| `andi` \| `sir` \| `madam` | , | `auto` | te only | te only | changes the WORDS of the sample sentence (section 4) |
| `style` | the speaking style | `auto` \| `friendly` \| `respectful` \| `quick` \| `professional` \| `calm_caring` \| `cheerful` \| `confident` | , | `auto` | yes | yes | changes the sample sentence AND the style's own delivery numbers (`conversation/style_voice.py`) |

Telugu on Cartesia has `speed` and `volume` only (Cartesia's `emotion` is documented for English only and is not offered at all). A number outside the range, or off the step, is rounded to the step and then range-checked: 1.07 becomes 1.05, 1.4 is a 422.
An explicit option always wins over the voice's own tuned delivery and over the style's numbers: with `speed` sent, the style's speed factor is not applied on top.

## 2. What the voice list says (answers "where does the supported list live")

`GET /v1/tenants/{t}/ai-assistant/voices` (existing) gets two fields on every voice item when `VOICE_OPTIONS` is on:

```json
"controls": {
  "speed":     {"min": 0.75, "max": 1.25, "step": 0.05, "default": 1.0},
  "volume":    {"min": 0.5,  "max": 1.5,  "step": 0.1,  "default": 1.0},
  "pitch":     {"min": -0.3, "max": 0.3,  "step": 0.05, "default": 0},       // Sarvam voices only (absent otherwise)
  "variation": {"min": 0.3,  "max": 0.9,  "step": 0.05, "default": 0.5},     // Sarvam voices only
  "address":   ["auto", "andi", "sir", "madam"],                              // Telugu voices only
  "style":     ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"]
},
"no_controls": ["pitch", "variation"]      // the controls this voice does NOT have, for the plain sentence "This voice has no pitch setting."
"saved_options": {"speed": 1.1, "address": "andi"} | null     // what the workspace saved for THIS voice (section 6)
```

A control is drawn **only if it is a key of `controls`**. `provider` ("cartesia" | "sarvam") is already on the item: show "Voice by {provider}". The fallback engine (the other provider) may not have every control; the preview answer says so (section 3, `not_applied`).
Tuned voices keep `tuned: true`; their `tuned_note` is now exactly: **"Same voice as the plain one, with settings tested for phone calls."** (the old text "Tuned by Stack19 ... Delivery: speed 0.94" is gone). Their tested numbers are the starting point of the sliders; an option the person sets replaces that number.

## 3. The preview: `POST /v1/tenants/{t}/ai-assistant/voices/options-preview` (Owner or Admin)

Request (every option optional; unknown fields are a 422; no free text is accepted: the sentence is fixed, section 4):

```json
{"language": "te", "voice_id": "te-bhavani", "speed": 1.1, "volume": 1.0, "pitch": null, "variation": null, "address": "madam", "style": "calm_caring"}
```

`null` or absent = the voice's own value. `voice_id` must be a listed voice of `language` (else 422 `unknown_voice`).
Response 200 (JSON, the audio is inline like the existing preview):

```json
{
  "preview_id": "9f1c0e2a7b44d3a1",          // 16 hex: the hash of (voice, every resolved option, sentence): the SAME for the same sound
  "cached": false,                            // true = nothing was rendered or spent
  "spoken_text": "…",                         // the exact words sent to the voice
  "voice_id": "te-bhavani", "engine": "cartesia",
  "applied": {"speed": 1.1, "volume": 1.0, "address": "madam", "style": "calm_caring"},   // the numbers really sent
  "not_applied": [],                          // controls the engine that spoke could not do (only when the fallback engine spoke)
  "audio": {"mime": "audio/wav", "base64": "…", "seconds": 5.4},
  "chars": 78
}
```

Length: the sentence is 60 to 120 characters, the audio 4 to 9 seconds; the answer is about 0.3 to 0.8 MB of base64. There is no separate audio address.
**The preview is the call**: it goes through the same engine path and the same resolution function a call uses (`app/conversation/voice_options.py`), so what is heard is what a call will say with those options.
The screen sends ALL current values in ONE request. Each press is one paid render, so the button must be disabled while one runs; a repeat of the same combination is free (`cached: true`, same `preview_id`).

## 4. The sentence (fixed, no model call, no customer words)

Chosen from a table of human-checked sentences by `(language, style, address)`: every sentence shows what a call sounds like: a short greeting, a day of the week in English, a length of time in English words ("two years"), the polite word. Telugu `address`: `andi` uses only అండీ; `sir` ends the greeting with సార్; `madam` with మేడం; `auto` is the rule a call follows when it does not know the person (అండీ). The other languages use the same table without `address` (sending `address` for them is a 422).

## 5. Limits (no spending cap, owner 2 Dec)

* No per-workspace, per-day or global preview limit.
* **Runaway guard only**: 30 renders a minute per workspace (cache hits do not count). Over it: `429`:
  `{"error": {"code": "rate_limited", "message": "Too many previews just now. Please wait a minute and try again.", "retry_after": 60, "request_id": "…"}}`. The message is plain and shown as is; no retry button.
* The same combination is free: a cache of the last 256 renders keyed by `preview_id` (in memory; a restart empties it, a repeat then costs once again).
* The provider says it is out of credits, or no engine can speak: `503 {"error": {"code": "preview_unavailable", "message": "Voice preview is not available right now."}}`. Nothing else breaks; the calls use the same credits and fall back to the second engine by themselves.
* Feature off: `404 no_preview` (the screen draws no "Adjust" button; a 404 is never an error message on the page).

## 6. "Use this voice": the options are saved with the voice, exactly as heard

`PUT /v1/tenants/{t}/ai-assistant/voices` (existing `{language, voice_id}`) gets one optional part:

```json
{"language": "te", "voice_id": "te-bhavani", "options": {"speed": 1.1, "volume": 1.0, "address": "andi", "style": "calm_caring"}, "heard": "9f1c0e2a7b44d3a1"}
```

* `options` is the same object as the preview (same validation, same rounding). `heard` is the `preview_id` the person last listened to.
* The server recomputes the id from `(voice_id, options)` and checks that THIS workspace has rendered or replayed that preview in the last 24 hours. Not the same, or not heard: `409 options_not_heard` ("Press Hear it, then use this voice."). So calls can never get a setting nobody listened to. (The server's memory of what was heard is in memory: after a restart the person presses Hear it once more.)
* Without `options` the PUT behaves exactly as before; `options: null` clears the saved options of that voice. Choosing another voice for the language drops the options of the old one.
* Stored in the workspace's Talk training document under `voice_options` (no migration): `{ "te": {"voice_id": "te-bhavani", "speed": 1.1, "volume": 1.0, "address": "andi", "style": "calm_caring"} }`; the voice list returns it as `saved_options` of that voice (null on the others). Calls read it at the start of each call (the same read that gives them the tone) and apply it through the same function as the preview.
* `address` on a SAVE: `auto` keeps the workspace's rule (సార్ / మేడం once the person's gender is clear, else అండీ); `andi` means only అండీ (the existing "caller address" setting `andi_only`). **`sir` and `madam` are for listening only**: a save with them is a 422 `address_not_saveable` ("Sir and madam are used only when the call knows who is speaking."). We never call every caller sir or every caller madam (owner rule of 1 Dec, gender is never guessed).
* `style` on a SAVE sets the workspace's speaking style (the one setting calls already read for tone and delivery), because there is one speaking style per workspace; `auto` leaves it.

## 7. Credits and the ledger

Every render writes one log line without words: `voice_options_render provider chars credits_estimate fp=<preview_id> cached=false`. A running per-day ledger (provider, renders, characters, estimated credits: Cartesia 1 credit per character, Sarvam by its price list) is kept in memory and shown by `GET /v1/tenants/{t}/ai-assistant/voices/options-ledger` (Owner or Admin, JSON). A low-credit warning is logged once per level (`voice_credits_low level=20|5`) when the provider's own balance or the configured total (`VOICE_CREDITS_TOTAL`) falls to 20 % or 5 % (the staff console alert is the planner's).
Measured cost: see the table at the end (filled in after the first real renders).

## 8. Errors in one table

| status | code | when |
|---|---|---|
| 404 | `no_preview` | the switch is off, or no voice engine is configured |
| 422 | `unknown_voice` | not a listed voice of the language |
| 422 | `option_not_supported` | a control this voice does not have (`extra.fields` names it), or `address` for a language that has none |
| 422 | `option_out_of_range` | outside its range after rounding (`extra.fields`, `extra.min`, `extra.max`) |
| 422 | `address_not_saveable` | `sir` or `madam` in a save |
| 409 | `options_not_heard` | `heard` does not match the options, or was not rendered by this workspace in the last 24 hours |
| 429 | `rate_limited` | more than 30 renders in a minute for the workspace |
| 503 | `preview_unavailable` | the provider is out of credits or unreachable |

## 9. C2's eight questions

1. **Field names and units:** section 1 (`speed`, `volume`, `pitch`, `variation`, `address`, `style`; numbers are plain factors, no percent).
2. **Where the supported list lives:** on every voice item of the voice list, as `controls` (and `no_controls` for the words "This voice has no X setting").
3. **Range and step:** section 1 and `controls[*]`; the server rounds to the step and refuses what is out of range.
4. **How the audio comes back:** inline base64 WAV in the JSON answer (`audio.base64`, `audio.seconds`); 4 to 9 seconds, no separate address.
5. **The 429 body:** section 5 (plain message, `retry_after: 60`, no retry button). A provider out of credits is a different answer, `503 preview_unavailable`.
6. **Whether "Use this voice" takes the options:** yes, in the same PUT, with `heard` (section 6); a 409 `options_not_heard` if they were not heard.
7. **What `address` and `style` do when `auto`:** `auto` address = the rule a call follows when it does not know the person (అండీ); in a SAVE it keeps the workspace's rule. `auto` style = the workspace's saved style. Both are valid values to send and to save.
8. **Whether a repeat is free:** yes, `cached: true` (same `preview_id`), nothing rendered or spent. Same options give the same id; the cache is in memory (256 renders), so after a restart one repeat costs once.

## Measured cost (to be filled in)

| engine | sentence | characters | credits or Rs |
|---|---|---|---|
| Cartesia (Sonic) | | | |
| Sarvam (Bulbul v4 Flash) | | | |
