# Voice options beside each voice, and a "Hear it" that plays a SHORT SAMPLE OF THE REAL CALL with all of them (2 Dec 2026)

Owner: "make options available to set speed beside each voice, and also other if any ... it should consider all the options and play the preview, not only one sound." Then, 15:25 CET: "fix the previews so that I can know how it speaks BEFORE the call." And: "dont put the cap, we have credits, use it no problem."
Server: C1. Screens: C2 (`reports/c2-voice-options-layout-plan-2dec.md`; its questions are answered in section 10). Status: contract FINAL for C2 to build against; the server is built and tested by C1 right after (nothing on the page depends on anything not in this file).

Switch: `VOICE_OPTIONS` (off by default; on for staging). Off: every route below answers `404 no_preview` and the voice list has no `controls`, so the screen draws no "Adjust" button.

## 1. The controls: BUTTONS with fixed steps (owner, 2 Dec: "buttons, simpler")

Names are the same for every provider; the server maps them to what each engine really has. A control a voice does not have is **not accepted** (422), never ignored. Each numeric control is a row of fixed BUTTONS; **"Normal" is `null`** (the voice's own value, never a number: the default sound is one cache entry and the workspace's own speed still applies).

| control | buttons (id: value) | Cartesia voice | Sarvam voice | maps to |
|---|---|---|---|---|
| `speed` | slow: 0.85 · slower: 0.90 · **normal: null** · faster: 1.10 · fast: 1.20 | yes | yes | Cartesia `generation_config.speed`; Sarvam `pace` (the same factors: both are factors on the voice's own pace, well inside each engine's documented range) |
| `volume` | softer: 0.8 · **normal: null** · louder: 1.2 | yes | yes | Cartesia `volume`; Sarvam `loudness` |
| `pitch` | lower: -0.15 · **normal: null** · higher: 0.15 | no | yes | Sarvam `pitch` |
| `variation` | calmer: 0.4 · **normal: null** · livelier: 0.7 | no | yes | Sarvam `temperature` |
| `address` | `auto` (the call decides) · `andi` · `sir` · `madam` | te only | te only | the polite word of the sample's lines (section 4); on a save the workspace's `caller_address` (section 6) |
| `style` | `auto` · `friendly` · `respectful` · `quick` · `professional` · `calm_caring` · `cheerful` · `confident` | yes | yes | the sample's wording AND the style's own delivery numbers (`conversation/style_voice.py`) |

Telugu on Cartesia has `speed` and `volume` only (Cartesia's `emotion` is English only and is not offered). **Any value sent is snapped to the nearest button** (a tie goes to the one nearer Normal): 1.07 becomes 1.10, 1.02 becomes `null`; a button's id ("faster") is accepted in place of its number; a value outside the control's overall range (speed 0.75 to 1.25, volume 0.5 to 1.5, pitch -0.3 to 0.3, variation 0.3 to 0.9) is a 422 `option_out_of_range`. So only a handful of sounds exist and repeats hit the cache. An explicit option always wins over the voice's tuned numbers and over the style's numbers (with `speed` sent, the style's speed factor is not applied on top).

## 2. What the voice list says

`GET /v1/tenants/{t}/ai-assistant/voices` (existing) gets these fields on every voice item when `VOICE_OPTIONS` is on:

```json
"controls": {
  "speed":     {"min": 0.75, "max": 1.25, "step": 0.05, "default": 1.0, "steps": [{"id": "slow", "label": "Slow", "value": 0.85}, {"id": "slower", "label": "A bit slower", "value": 0.9}, {"id": "normal", "label": "Normal", "value": null}, {"id": "faster", "label": "A bit faster", "value": 1.1}, {"id": "fast", "label": "Fast", "value": 1.2}]},
  "volume":    {"min": 0.5,  "max": 1.5,  "step": 0.1,  "default": 1.0, "steps": [{"id": "softer", ..., "value": 0.8}, {"id": "normal", ..., "value": null}, {"id": "louder", ..., "value": 1.2}]},
  "pitch":     {"min": -0.3, "max": 0.3,  "step": 0.05, "default": 0, "steps": [lower -0.15, normal null, higher 0.15]},        // Sarvam voices only (absent otherwise)
  "variation": {"min": 0.3,  "max": 0.9,  "step": 0.05, "default": 0.5, "steps": [calmer 0.4, normal null, livelier 0.7]},      // Sarvam voices only
  "address":   ["auto", "andi", "sir", "madam"],                             // Telugu voices only
  "style":     ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"]
},
"no_controls": ["pitch", "variation"],        // the controls this voice does NOT have: "This voice has no pitch setting."
"saved_options": {"speed": 1.1, "address": "andi", "style": "calm_caring"}   // what the workspace saved for THIS voice (section 6), else null
```

A control is drawn **only if it is a key of `controls`**; its buttons are `steps` (draw one button per step; the labels are English suggestions: the screen translates them; `value: null` is Normal and is what a selected "Normal" sends). `provider` ("cartesia" | "sarvam") is already on the item: "Voice by {provider}".

**Tuned voices (owner decision, 2 Dec; REVISED the same evening: for now there are NO named tuned voices in the list, the three quick presets below replace them; the data rules stay for when the owner names some later).** The badge stays **"Tuned by Stack19"** and the OWNER gives each tuned voice its own NAME. Both are DATA of the voice catalogue, never code:
* A preset entry in `voices.json` is `{"id": "<base>_call<version>", "name": "<the owner's name>", "label": "...", "approved": true|false, "preset": {"of": "<base id>", "version": n, "delivery": {...}}}`. The name is the display `name` of the item (the plain voice keeps its own name); `provider` and `tuned_note` come with the item.
* **`tuned` is true only when the data says `approved: true`**, which the owner sets by ear after he has heard that the numbers differ audibly from the plain voice. The screen never decides it from an id and never shows a preset that is not approved. An item that is not approved is **not in the list at all** (and the filter `?tuned=true` returns only approved ones).
* The ten first presets (`*_call1`) all equal the plain sound or were not approved: they are `approved: false` today, so they are not listed. Their ids keep working: a workspace that chose one still speaks with it (same voice, the same numbers), and its `chosen_id` stays the old id (the screen may show the plain voice's row as chosen).
* **Quick presets** (`option_presets`, top level of the voice list): Calm, Warm, Quick. They only FILL the buttons (the person can still change them), they are not voices. Shape: `[{"id": "calm", "label": "Calm", "approved": true, "options": {"cartesia": {"speed": 0.9, "volume": 0.8, "style": "calm_caring"}, "sarvam": {"speed": 0.9, "volume": 0.8, "pitch": -0.15, "variation": 0.4, "style": "calm_caring"}}}, ...]`: pick `options[<the voice's provider>]`; a key that is absent means Normal (null); only button values are used, so the sound is a cache hit; a preset carries a `style` and never an `address`. Calm = slower (0.9) and softer (0.8), Sarvam also lower and calmer; Warm = louder (1.2) with the friendly style, Sarvam also higher (0.15) and livelier (0.7); Quick = fast (1.2) with the quick style. **Whether a preset is listed is DATA (`approved` in `voices.json`): it is approved on staging only so the owner can HEAR it; keeping, changing or dropping each one is the owner's ear.** They carry the badge "Tuned by Stack19" on their row in the screen (C2).

## 3. The preview: `POST /v1/tenants/{t}/ai-assistant/voices/options-preview` (Owner or Admin)

It plays **a short sample of the real call**, not one sentence: the opening, two replies, a closing, in ONE audio file.

Request (every option optional; unknown fields are a 422; no free text is accepted):

```json
{"language": "te", "voice_id": "te-bhavani", "speed": 1.1, "volume": 1.0, "pitch": null, "variation": null, "address": "madam", "style": "calm_caring"}
```

`null` or absent = the voice's own value. `voice_id` must be a listed voice of `language` (else 422 `unknown_voice`). Response 200 (JSON; the audio is inline):

```json
{
  "preview_id": "9f1c0e2a7b44d3a1",     // 16 hex: the hash of (voice, every resolved option, the whole script): the SAME for the same sound
  "cached": false,                       // true = nothing was rendered or spent
  "voice_id": "te-bhavani", "engine": "cartesia",
  "script": [                            // the sample, in order; a caller's line is shown as text only (it is not spoken)
     {"who": "assistant", "text": "…", "spoken": true,  "part": "opening"},
     {"who": "caller",    "text": "…", "spoken": false},
     {"who": "assistant", "text": "…", "spoken": true,  "part": "reply_reaction"},
     {"who": "caller",    "text": "…", "spoken": false},
     {"who": "assistant", "text": "…", "spoken": true,  "part": "reply_visit"},
     {"who": "assistant", "text": "…", "spoken": true,  "part": "closing"}
  ],
  "applied": {"speed": 1.1, "volume": 1.0, "address": "madam", "style": "calm_caring"},   // the numbers really sent
  "not_applied": [],                     // controls the engine that spoke could not do
  "audio": {"mime": "audio/wav", "base64": "…", "seconds": 19.4},
  "chars": 286
}
```

* **One audio file**: the spoken lines are rendered one after another through the same engine path as a call and joined with natural pauses (0.4 s between replies, 0.7 s before the closing); the screen plays one `<audio>`. Length about 20 to 26 seconds; the answer is about 1.4 to 1.6 MB of base64. There is no separate audio address.
* **The sample is the call.** Every spoken line goes through the SAME text pipeline and voice path a call uses: the label guard (`app/speakable.py`), the respectful-reaction filter (`app/telephony/reactions.py`), the address rule (andi / sir / madam, Telugu), the business's speaking style, the chosen voice, and every chosen option. The opening is the business's own opening as the call speaks it (its saved opening line, the introduction wording and the AI mention exactly as the business set them); the other lines are fixed, human-checked templates (section 4). No model is called.
* The screen sends ALL current values in ONE request. Each press is one paid render, so the button is disabled while one runs; the same combination again is free (`cached: true`, same `preview_id`).
* **Every option changes the sample**: speed, volume, pitch, variation change the sound of every spoken line; `address` changes the polite word in the lines; `style` changes the words of the reaction and the closing and the style's own numbers; `voice_id` changes the voice. Nothing is previewed on its own.

## 4. The sample's lines (fixed templates, per language, style and address)

Four assistant lines, about 250 to 320 characters in all: (1) the opening; (2) **a reply with a reaction** to a fixed caller line ("yes, tell me"): a respectful full-word reaction by style (అవునండీ / సరేనండీ / అలాగేనండీ …), a day of the week in English and a length of time in English words, as a call speaks; (3) **a reply with a question about the visit and the time**, to a fixed caller line asking what time would suit; (4) a closing line. Telugu `address`: `andi` and `auto` use అండీ; `sir` ends the lines with సార్; `madam` with మేడం (the sample shows how the voice says each; they are for listening only, section 6). Hindi, Kannada and English have the same four lines without `address` (sending `address` for them is a 422).

## 5. Limits and money (no spending cap, owner 2 Dec)

* No per-workspace, per-day or global preview limit.
* **Runaway guard only**: 30 renders a minute per workspace (cache hits do not count). Over it: `429 {"error": {"code": "rate_limited", "message": "Too many previews just now. Please wait a minute and try again.", "retry_after": 60}}`; shown as is, no retry button.
* The same combination is free: a cache of the last 256 renders by `preview_id` (in memory; a restart empties it, one repeat then costs once).
* Provider out of credits, or no engine can speak: `503 {"error": {"code": "preview_unavailable", "message": "Voice preview is not available right now."}}`. Nothing else breaks; calls use the same credits and fall back to the second engine by themselves.
* Feature off: `404 no_preview` (no "Adjust" button).
* **Ledger**: every render writes one log line without words (`voice_options_render provider chars credits_estimate fp cached`); a per-day ledger (provider, renders, characters, estimated credits: Cartesia 1 credit per character, Sarvam by its price list) is kept in memory and read at `GET /v1/tenants/{t}/ai-assistant/voices/options-ledger` (Owner or Admin). A low-credit warning is logged once per level (`voice_credits_low level=20|5`) when the configured total (`VOICE_CREDITS_TOTAL`) falls to 20 % or 5 %; the staff alert is the planner's.

## 6. "Use this voice": saves exactly what was heard

`PUT /v1/tenants/{t}/ai-assistant/voices` (existing `{language, voice_id}`) gets one optional part:

```json
{"language": "te", "voice_id": "te-bhavani", "options": {"speed": 1.1, "volume": 1.0, "address": "andi", "style": "calm_caring"}, "heard": "9f1c0e2a7b44d3a1"}
```

* `options` is the same object as in the preview (same validation, same rounding); `heard` is the `preview_id` the person last listened to.
* The server recomputes the id from the voice and the options and checks that THIS workspace rendered or replayed that preview in the last 24 hours. Not the same, or not heard: `409 options_not_heard` ("Press Hear it, then use this voice."), also for a fixed title that was not the one heard. So a call can never get a setting nobody listened to. (The server's memory of what was heard is in memory: after a restart the person presses Hear it once more.)
* Without `options` the PUT is exactly as before; `options: null` clears the options of that voice. Choosing another voice for the language drops the old one's options.
* Stored in the workspace's Talk training document, `voice_options` (no migration): `{ "te": {"voice_id": "te-bhavani", "speed": 1.1, "volume": 1.0} }`; the list returns it as `saved_options` of that voice. Calls read it at the start of each call and apply it through the same function as the preview (`FallbackTts.options`), only while that voice is still the chosen one.
* **`address` on a SAVE (changed 2 Dec: sir and madam are savable):** `auto` (the default) = "As the call decides": అండీ until the person's gender is clear, then సార్ for a man and మేడం for a woman (`caller_address: when_clear`, saved as null); `andi` = always అండీ (`andi_only`); **`sir` = EVERY caller is called సార్ and `madam` = EVERY caller is called మేడం** (`caller_address: sir | madam`). A fixed title is the BUSINESS'S choice (for example a shop whose callers are all women): it is used from the first line (the opening line says "నమస్కారం సార్" / "నమస్కారం మేడం"), in every reply, in the listening sounds ("అవును సార్.", "సరే సార్."), and the OTHER title is taken out of anything the model writes; it is **NOT checked against anything known about the caller** (not the business's record of the person, not what they say). It applies to Telugu calls only (the other languages ignore it). The canned fixed lines (the "do not call again" answer, the voicemail line, the hand-over line) keep their అండీ. The screen must show this plain warning when sir or madam is picked: **"Every caller will be called {sir/madam}, even if the caller is a {woman/man}."** (sir: "...even if the caller is a woman"; madam: "...even if the caller is a man"). The same choice is also in `PUT /how-assistant-speaks {caller_address}` (values `when_clear | andi_only | sir | madam`).
* `style` on a SAVE sets the workspace's speaking style (the one setting calls already read for tone and delivery: one style per workspace); `auto` leaves it.

## 7. Errors in one table

| status | code | when |
|---|---|---|
| 404 | `no_preview` | the switch is off, or no voice engine is configured |
| 422 | `unknown_voice` | not a listed voice of the language |
| 422 | `option_not_supported` | a control this voice does not have (`fields` names it), or `address` for a language that has none |
| 422 | `option_out_of_range` | outside its range after rounding (`fields`, `min`, `max`) |
| 409 | `options_not_heard` | `heard` does not match the options, or was not rendered by this workspace in the last 24 hours |
| 429 | `rate_limited` | more than 30 renders in a minute for the workspace |
| 503 | `preview_unavailable` | the provider is out of credits or unreachable |

(The error body is the product's usual one: `{"error": {"code", "message", "retry_after"?, "request_id", ...extra fields at the same level}}`.)

## 8. Honest wording the screen may use

"Voice by {provider}". For a tuned voice: its own name, the badge "Tuned by Stack19", and `tuned_note` (a fixed sentence from the API; never "our voice"). "This voice has no {pitch} setting." from `no_controls`. A voice that is not tuned has no badge and no note. Nothing claims two voices sound different unless the data says `approved`.

## 9. Measured cost (2 Dec 2026, staging, the demo workspace; one real render each)

| engine | script | characters sent to the voice | audio | credits or Rs |
|---|---|---|---|---|
| Cartesia (Sonic), te-bhavani | the four lines, Telugu, madam, calm_caring | **320** | 21.7 s, 1,016 KB wav (about 1.35 MB base64) | **about 320 credits** (1 credit per character: the ledger's estimate; the provider's own counter was not read, only a person with the key can) |
| Sarvam (Bulbul v4 Flash), te-kavitha | the same, andi, friendly | **308** | 25.3 s, 1,185 KB wav | **about Rs 0.92** at Rs 3 per 1,000 characters (the price list; an estimate) |

The same combination again cost nothing (`cached: true`). The size of an answer is about 1.4 to 1.6 MB of base64: the screen plays it from a blob and never keeps it.

## 10. C2's questions (and 9, the approved flag), answered

1. **Field names and units:** section 1; plain factors, no percent. 2. **Where the supported list lives:** on every voice item, `controls` and `no_controls` (section 2). 3. **Range and step:** section 1 and `controls[*]`; the server rounds to the step and refuses what is out of range. 4. **How the audio comes back:** inline base64 WAV in the JSON answer, `audio.seconds` about 20 to 26 s, one file (section 3). 5. **The 429 body:** section 5; provider out of credits is a different answer, `503 preview_unavailable`. 6. **Does "Use this voice" take the options:** yes, same PUT, with `heard` (section 6). 7. **`auto` for address and style:** `auto` address = the call decides (అండీ until the gender is clear, then సార్ / మేడం) and in a SAVE it sets that default again; `auto` style = the workspace's saved style. 8. **Is a repeat free:** yes, `cached: true` with the same `preview_id`; the cache is in memory (256), so a repeat after a restart costs once. 9. **"Approved by ear":** the catalogue data says it (`approved` on the preset entry, section 2): a preset that is not approved is not in the list; the tuned voice is its own row under the owner's NAME with the badge "Tuned by Stack19".
