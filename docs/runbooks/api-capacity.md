# API capacity: one instance, side-by-side reads, what a second instance needs

Written 30 Dec 2026 (fast-reads job). Facts for later growth; nothing here is a decision to change the instance count.

## Where page time goes

- Every database read is one HTTPS call to PostgREST. Measured from asia-south1: about 10 ms a round trip on an open connection, about 40 ms on a new one, before PostgREST and the SQL itself.
- A page read's time is mostly the number of reads it makes **one after another** times (round trip + SQL). Missing indexes were not the cause; the data is small.
- The slowest database functions (mean, pg_stat_statements, 20 Nov to 30 Dec 2026): `nav_counts` 97 ms, `today_summary` 79 ms, `billing_usage_get` 51 ms, `phone_fact_pack` 47 ms, `agents_status` 42 ms.

## How a page now reads

- `app/hardening/side_reads.py`: reads of one request that do not depend on each other run side by side.
  - They use their own pool of 8 threads (`SIDE_READ_THREADS`), never the shared thread pool that FastAPI runs every sync route and the live calls' database work on.
  - A side read started inside a side read runs inline, so the pool never waits for itself.
  - The page still holds its `PAGE_MAX_INFLIGHT` slot.
- `app/hardening/request_memo.py`: inside one `GET /bootstrap` only, the same read-only question asked by two parts goes to the database once.
  - The key is the caller's own Authorization header, the method, the full address and the body.
  - Only the questions listed in `MEMO_PATHS` (STABLE functions) are remembered.
  - It is never logged and is gone when the request ends.
- Measured on FAKES with a simulated 25 ms database (`turnbench`, 30 Dec 2026). It shows the shape (whether page loads take threads or time from a call turn) but is no proof of real call times: the real check is a call's turn times in the logs after a release.
  - A live call's turn takes the same time with and without 12 pages loading. p50 is about 30 ms in both cases. The worst turn was 35.5 ms with the new side reads, against 45.7 ms with the old one-after-another reads.
  - One Today page: 352 ms one after another, 145 ms side by side.

## The single instance (production, 30 Dec 2026)

- sme-api runs with 1 CPU always allocated, minScale 1, maxScale 1, and Cloud Run concurrency 80.
  - Cloud Run itself does not queue a page's 6 to 8 reads.
  - The app limits page requests to `PAGE_MAX_INFLIGHT=12`, with a 1 s queue (`PAGE_QUEUE_WAIT_S`).
  - Sync routes run on anyio's default pool of 40 threads.
- Load over 48 hours: CPU hourly p99 at most 26 %, a median hour 6 %. Request concurrency hourly p99 at most 10.8, a median hour 3.4.
- Pages wait on database round trips, not on the CPU. A bigger machine would barely change page times; fewer round trips and leaner SQL do.

## What a second instance (maxScale 2) needs first

1. **`CALL_COORDINATION`** (off today, migration 990900). It must be on before maxScale goes above 1.
   - Without it, the live-call limit (`TELEPHONY_MAX_CONCURRENT`) is counted per process.
   - Without it, whisper and hang-up cannot reach the instance that holds the call. Take-over still needs the right instance; the web retries.
2. **Per-process memory.** Each instance keeps its own copy of these:
   - the rate limits (two instances = twice the limits, ADR 0082);
   - the replay nonces of signed callbacks (a replay sent to the other instance within 5 minutes passes);
   - `AGENTS_MAX_WORKERS`;
   - the 30 s nav-counts cache and the 3 s page cache;
   - the membership (15 s) and policy (60 s) lookups. These stay per caller, so they are still correct.
   The browser-voice day caps are already counted in the database.
3. **Scaling trigger.** Cloud Run starts a second instance at 80 concurrent requests or high CPU. At today's load, maxScale 2 alone would almost never start one; a lower concurrency would be needed.
4. **Cost.** A second always-on instance roughly doubles the API's compute cost. That is the owner's decision.
