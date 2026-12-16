# The website's sample calls

The sound files and `manifest.json` of the home page's sample cards go in this folder, for one build only. They are never committed (`.gitignore` here), and the folder is outside `public/`, so no file in it has an address.
The page gets a sound only through `/listen/{id}` (app/listen/[id]/route.ts): a one-minute signed request from a page of this site, with the bytes scrambled on the way. That makes saving a copy harder; it cannot make it impossible.

- A release: `node scripts/site-samples-bake.mjs <release tree> <folder>` puts the files here and writes `play.seed`, the signing key of that image.
- A local look: copy the files here and start the app with `SAMPLE_CALLS=1`.
