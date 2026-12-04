# Contract: named tuned voices in the voice picker (C1 -> C2), 1 Dec 2026. Built locally; not deployed.

**What it is.** A voice from Cartesia or Sarvam, with the delivery numbers Stack19 tested by ear for phone calls (pace / speed, pitch, temperature, ...). **Not a voice of our own**: never say or imply that. Wording: the server sends the exact sentence as `tuned_note` and it is per voice, so show it as is: "Settings chosen and tested by Stack19 for phone calls: speech preparation, opening style, address rules." plus, ONLY where a number differs from the provider's own, " Delivery: pace 1.1, pitch -0.05, temperature 0.5." (Kavitha) or " Delivery: speed 0.94." (Pavan). A voice at the provider's own numbers (most Cartesia ones, speed 1.0) gets no delivery line: do not suggest a custom pace for it. The short badge may read "Tuned by Stack19" only together with this note; the provider is `provider` ("cartesia" | "sarvam").

**No migration, no change to anybody's saved voice.** A workspace stores its call voice as a catalogue id (`workspace.call_voice_choices.voice_id`, plain text). A preset is one more catalogue id: `<base id>_call<version>`, e.g. `te-kavitha_call1`. Nobody has one until they choose it. The plain voice (`te-kavitha`) stays listed and keeps working for everybody who chose it. A changed delivery is a NEW id (`_call2`), never a changed `_call1`.

## API (existing routes, new fields)
`GET /v1/tenants/{t}/ai-assistant/voices` (any member): every `VoiceOut` gets
* `tuned: boolean`
* `base_voice_id: string | null` (the plain voice it is made from; same name, label, tags, `sounds_like`, `best_for`, `to_confirm`, `provider`)
* `tuned_version: integer | null`
* `tuned_note: string | null` (the per-voice sentence above when `tuned`)
New filter `?tuned=true|false` (true: only the tuned voices; false: only the plain ones), combinable with the others.
`PUT .../voices {language, voice_id}` accepts a preset id exactly like any listed voice of that language and gender (422 `validation_error` otherwise). `sample_url` is `/v1/voice-samples/<id>.mp3`; `sample_text` is the same fixed sentence as the plain voice; the file is rendered through the product's own engine path WITH the preset's delivery, so it sounds like the call. "Hear it" (`POST .../voices/preview`) speaks the business's saved opening in the active voice through the same path, so a preset's delivery applies to it too.

## The ten presets (names = the plain voices' names; the badge says "tuned")
Telugu women: Kavitha (Sarvam), Bhavani, Ramya, Sarika, Sindhu, Divya, Deepthi (Cartesia). Telugu man: Pavan (Cartesia). English: Janvi (Cartesia, woman). Hindi: Meera (Cartesia, woman). Ids `te-kavitha_call1`, `te-bhavani_call1`, `te-ramya_call1`, `te-sarika_call1`, `te-sindhu_call1`, `te-divya_call1`, `te-deepthi_call1`, `te-pavan_call1`, `en-janvi_call1`, `hi-meera_call1`. Only voices with delivery numbers tested by ear are tuned; en-shalini, en-dev_conversational and hi-kavya (heard with the engine's own sound) are not.

## How to show it (suggestion; yours)
Put a tuned voice before its plain voice in the same card, with a small badge "Tuned by Stack19" (details: the `tuned_note`) and, in the details, "Voice by {provider}". Do not hide the plain voice from a workspace that chose it (`chosen` is on the plain id). Never write "our voices", "exclusive" or "trained by us".
