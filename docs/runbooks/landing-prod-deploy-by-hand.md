# Put the new landing page on stack19.com, by hand (the owner's own commands)

For the day Claude is not available. This changes ONLY the public website service `sme-site` (the page people see at https://stack19.com). It does not touch the app, the API, the database or Cloudflare. Nothing here holds a secret: the project id is not a secret, and you must be signed in to Google Cloud as yourself (`gcloud auth login`, the account that owns the project).

How it stays safe: the new version is started **with no traffic** and a test address first. Only after the checks pass do you move the traffic. The old version stays ready, so going back is one command (step 6).

Open Terminal and paste the blocks one at a time. Lines starting with `#` are comments.

## The rule (added 1 Dec 2026): the public website has its OWN image, built with LIVE values

**Never give `sme-site` the staging app's image.** The addresses and keys named `NEXT_PUBLIC_*` are written into the image when it is built, in the server's code too; no setting of the running service changes them. Until 1 Dec 2026 this runbook said "use the image that is on staging", so the public website ran with the **staging** addresses: its privacy page took the list of companies from staging, and its status page showed staging's health. A staging deploy must never become the public site's image.

`sme-site` itself runs in the staging cloud project, and it is **production**: it needs the planner's go, which needs the owner's release yes.

## 0. Settings used by every step

```
PROJECT=project-2757c07e-37d2-4167-88f        # the project sme-site runs in
REGION=asia-south1
SERVICE=sme-site
REPO=<the folder of a checkout of the repository that has the release>
RELEASE=<the full commit id on main that is being released>
OLD=$(gcloud run services describe $SERVICE --project $PROJECT --region $REGION --format='value(status.traffic[0].revisionName)')
echo "live today (the way back): $OLD"
```

Write `$OLD` down. On 1 Dec 2026 it was `sme-site-00038-yam`.

The build needs three **live** values. All three are public by design (they reach every browser of the app), and they are listed in the **build record of the live app's current image** (Google Cloud > the LIVE project > Cloud Build > History > that build > Substitutions: `_API_URL`, `_SUPABASE_URL`, `_PUBLISHABLE_KEY`). Copy them from there. Never use a "secret" or "service role" key.

```
LIVE_API_URL=<_API_URL of the live app's build>
LIVE_SUPABASE_URL=<_SUPABASE_URL of the live app's build>
LIVE_PUBLISHABLE_KEY=<_PUBLISHABLE_KEY of the live app's build>
# STOP if any line says STOP
for v in "$LIVE_API_URL" "$LIVE_SUPABASE_URL"; do case "$v" in https://*) ;; *) echo STOP not https ;; esac; case "$v" in *staging*|*uiallwgywitryxatcqxf*) echo STOP a staging address ;; esac; done
case "$LIVE_PUBLISHABLE_KEY" in ""|sb_secret_*) echo STOP not a publishable key ;; esac
```

## 1. Build the website's image from a clean copy of the release

A clean copy matters: **every file under `apps/web/public/` is served to anybody**, so nothing that is only lying in a working folder may get into the image.

**The sample calls (the home page's cards) are not in git.** Bake them into the clean copy before the build, with the script of the copy itself (`SAMPLES` = the folder with `manifest.json` and the sound files, outside git). It puts them in `apps/web/sample-audio/`, not under `public/`: no file has an address. Skip it and the page simply has no sample section.

```
SRC=$(mktemp -d) && git -C "$REPO" archive "$RELEASE" | tar -x -C "$SRC" && cd "$SRC"
IMAGE=$REGION-docker.pkg.dev/$PROJECT/sme/web:site-$(echo $RELEASE | cut -c1-12)      # "site-" in the name: a staging deploy never picks it
SAMPLES=<the sample folder, for example ~/Desktop/stack19-samples/site-landing-house>
node "$SRC/apps/web/scripts/site-samples-bake.mjs" "$SRC" "$SAMPLES" --expect=te:10,hi:10,en:10,kn:10      # must say "Baked 40 sound files"; STOP means stop
gcloud builds submit --project $PROJECT --region $REGION --config deploy/cloudbuild-web.yaml \
  --substitutions "_IMAGE=$IMAGE,_API_URL=$LIVE_API_URL,_SUPABASE_URL=$LIVE_SUPABASE_URL,_PUBLISHABLE_KEY=$LIVE_PUBLISHABLE_KEY,_SITE_URL=https://app.stack19.com,_SIGNUP_OPEN=0" .
# (if this project's builds need a build service account, add --service-account as the staging deploy does)
```

Then read what the build was really given. This is the proof; a page cannot show it all.

```
ID=$(gcloud builds list --project $PROJECT --region $REGION --filter="images=$IMAGE" --limit 1 --format='value(id)')
gcloud builds describe $ID --project $PROJECT --region $REGION --format='value(substitutions)'
# expect: the three LIVE values, _SITE_URL=https://app.stack19.com, _SIGNUP_OPEN=0, and no "staging" anywhere. Anything else: STOP.
```

## 2. Start the new version with NO traffic and a test address

Give no settings: the service keeps its own (`SITE_MODE=website`, `WAITLIST=off`, `INDUSTRY_PAGES=1`).

```
gcloud run deploy $SERVICE --project $PROJECT --region $REGION --image "$IMAGE" --no-traffic --tag candidate
NEW=$(gcloud run revisions list --service $SERVICE --project $PROJECT --region $REGION --format='value(name)' --limit 1); echo $NEW
gcloud run revisions describe $NEW --project $PROJECT --region $REGION --format='value(spec.containers[0].env.name)'
# expect exactly the three names above, and SAMPLE_CALLS when the sample cards are to show (if it is missing: deploy again with --update-env-vars SAMPLE_CALLS=1)
CAND=$(gcloud run services describe $SERVICE --project $PROJECT --region $REGION --format=json | python3 -c "import json,sys; print([t['url'] for t in json.load(sys.stdin)['status']['traffic'] if t.get('tag')=='candidate'][0])"); echo $CAND
```

## 3. Test the test address (nothing is public yet)

```
for p in / /pricing /te /hi /kn /ta /privacy /terms /contact /talk-to-us /status /help /construction /for/clinics; do printf "%s  " $p; curl -s -o /dev/null -w "%{http_code}\n" $CAND$p; done
# every line: 200
for p in / /contact /talk-to-us /status /privacy /pricing; do curl -s $CAND$p; done | grep -c -E 'staging\.stack19|uiallwgywitryxatcqxf|\.run\.app'      # expect 0
curl -sI $CAND/ | grep -i '^content-security-policy' | grep -o "img-src[^;]*"          # expect the LIVE Supabase address, not the staging one
curl -s $CAND/ | grep -o 'href="https://app.stack19.com/login"' | head -1               # "Log in" is unchanged
curl -s $CAND/pricing | grep -o '<link rel="canonical" href="[^"]*"'                    # https://stack19.com/pricing (unchanged)
curl -s $CAND/talk-to-us | grep -c "This form is not open yet"                          # 1 or more (forms stay closed)
curl -s $CAND/privacy | grep -o 'List version [0-9-]*' | head -1
curl -s $LIVE_API_URL/v1/privacy/subprocessors | python3 -c "import json,sys; print('live API list version', json.load(sys.stdin)['version'])"
# the two versions must be the same
```
(The test address is not indexed by search engines: it says `noindex` there. That is right.)

**Prove that the status page and the privacy list now ask the LIVE API.** The pages cannot show this, the logs can. Note the time, open `$CAND/status`, and open `$CAND/privacy` (the first time on a new version; the list is then kept for 5 minutes). Within a minute:
* the **live** project's `sme-api` request log shows `GET /health` and `GET /v1/privacy/subprocessors` from that moment;
* the **staging** project's `sme-api` request log shows **no** `/v1/privacy/subprocessors` from that moment.

If this release has them, also: `curl -s -H 'next-router-prefetch: 1' $CAND/login | grep -c -i "opening soon"` (1 or more: the prefetch fix), and `curl -s -o /dev/null -w "%{http_code}\n" $CAND/audio/site/manifest.json` (404: the voice clips are gone).

With the sample calls baked: **open `$CAND` and press Play on one card; it must be heard.** Then `curl -s -o /dev/null -w "%{http_code}\n" $CAND/samples/saree-te.mp3` is 404, and `curl -s -o /dev/null -w "%{http_code}\n" -X POST $CAND/listen/saree-te` is 403.

Then look at it in a browser, on a phone and a computer: open `$CAND`. Check the first screen, the plans, the contact page, the privacy page's company list and the status page.

## 4. Move the traffic (this is the moment it goes public)

Only after step 3 was right:

```
gcloud run services update-traffic $SERVICE --project $PROJECT --region $REGION --to-revisions $NEW=100
```

## 5. Check from outside (the real address)

```
for p in / /pricing /te /privacy /status /contact /robots.txt /sitemap.xml; do printf "%s  " $p; curl -s -o /dev/null -w "%{http_code}\n" https://stack19.com$p; done   # every line: 200
curl -s https://stack19.com/ | grep -o '<meta name="robots"[^>]*>'                      # index, follow
curl -s https://stack19.com/robots.txt | head -3                                        # Allow: /
curl -s https://stack19.com/ | grep -o 'href="https://app.stack19.com/login"' | head -1
curl -s https://stack19.com/ | grep -o '<link rel="canonical" href="[^"]*"'             # https://stack19.com
curl -sI https://stack19.com/ | grep -i '^content-security-policy' | grep -o "img-src[^;]*"   # live
curl -s https://stack19.com/privacy | grep -o 'List version [0-9-]*' | head -1          # the live API's version
curl -s https://stack19.com/status | grep -c "Working"                                  # and the live API's log shows the GET /health
```

If stack19.com still shows the OLD page after a minute, Cloudflare may be keeping a copy: Cloudflare dashboard > the stack19.com site > Caching > Configuration > Purge Everything, then look again (private window).

**After a release that moved the samples behind `/listen` (once):** older releases served sound files by address, and copies may still be kept.
1. Cloudflare dashboard > the stack19.com site > Caching > Configuration > Purge Everything.
2. `curl -s -o /dev/null -w "%{http_code}\n" https://stack19.com/samples/<one old file name>.mp3` is **404**.
3. Old revisions that still have a test address serve their files there: list the tags with `gcloud run services describe $SERVICE --project $PROJECT --region $REGION --format='value(status.traffic[].tag)'` and remove each with `gcloud run services update-traffic $SERVICE --project $PROJECT --region $REGION --remove-tags <tag>`. (The revisions stay for going back; going back also brings their old files back.)

## 6. Go back (if anything is wrong, at any time) : one command

```
gcloud run services update-traffic $SERVICE --project $PROJECT --region $REGION --to-revisions $OLD=100
```

That puts the old page back within seconds (on the first live-valued release `$OLD` is `sme-site-00038-yam`). Know what comes back with it: that old version has the **staging** addresses inside, so the privacy list and the status page come from staging again. Fix forward soon.

## 7. Tidy up (later, optional)

```
gcloud run services update-traffic $SERVICE --region $REGION --remove-tags candidate
```

Removes the test address. Old versions can stay: they cost nothing while they get no traffic.

## What this does NOT do

- It does not turn on the early-access form (`WAITLIST` stays `off`): that is a separate decision about real people's data.
- It does not change the app, the API or the database, and it does not touch Cloudflare settings.
- It does not turn Jobs, the new billing or any app setting on: the website does not use them.
