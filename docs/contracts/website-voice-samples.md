# Contract: voice samples on the website (C1 -> C2), 1 Dec 2026. Contract first: no audio is generated yet (generation is inside the planner's spend caps; publishing waits for the providers' terms check).

Each sample is two AI voices talking: our assistant and an AI-played customer, about a made-up business. No real person, company, number or insurer.

## Files C1 hands over, to be placed under `apps/web/public/samples/`
* `manifest.json`
* `<id>.mp3` (35 to 75 s, mono, about -17 LUFS, no clipping, a faint continuous background, never dead silence)

## `manifest.json`
    {"version": 1, "samples": [ {
      "id": "saree-shop-te", "card": "textile" | "insurance", "language": "te" | "en",
      "title": {"en": "A saree shop answers a call", "te": "…"},
      "file": "saree-shop-te.mp3", "seconds": 52.4,
      "transcript": [ {"who": "assistant" | "customer", "start_s": 0.0, "end_s": 3.1, "text": "…"} ]   // in start order; two lines may overlap
    } ] }

Planned: `saree-shop-te`, `saree-shop-en`, `insurance-followup-te`, `insurance-followup-en` (the insurance ones only if the cap allows).

## The page
* A sample shows only when it is in the manifest AND its file exists: otherwise the card keeps today's "samples are coming" words. An empty or missing manifest is normal.
* Next to every player, in the page's language: "Both voices are AI. The business is made up."
* Play and pause, a time bar, the transcript below (the line being heard marked); no autoplay; one sample plays at a time; the audio loads only when Play is pressed.
