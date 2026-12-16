# CI minutes: what was trimmed on 16 Dec 2026, and how to put it back

Why: the repository goes private at the code freeze, and billed Actions minutes then cost money (about 75 billed minutes per pull request run, about 120 per run after a merge to main, 10 to 11 per Security run; 6,000 to 7,000 a day at the sprint pace). The 8 required checks (`changes`, `hygiene`, `packages`, `api`, `web`, `visual`, `db-pgtap`, `db`) are unchanged in name and meaning. Not done on purpose: fewer shards (item D of the plan; only after the private-copy test), a merge queue.

## What changed
1. **A newer merge to main cancels the older main run** (`ci.yml`, top `concurrency`). Before, a run on main was never cancelled; 19 merges a day paid about 2,300 minutes. The group of a push is `ci-push-<ref>` with cancel-in-progress; pull-request runs keep their own group per branch; merge-queue runs are never cancelled (group by run id). Risk: an intermediate main commit is not tested on its own (the newest one contains it and is tested in full).
2. **CodeQL runs on a push to main, every Monday and by hand, not on pull requests** (`security.yml`, `if: github.event_name != 'pull_request'` on the `codeql` job). gitleaks (secrets) and osv-scanner (vulnerable dependencies) still run on every pull request. A concurrency group was added to `security.yml` (a new push cancels the older scan of the same pull request or of main). CodeQL is not one of the required checks. Risk: a CodeQL finding appears after the merge.
3. **The heavy shards wait for the cheap checks** (`ci.yml`): `api-tests` and `db-integration` now `need` `hygiene`, `api-static` and `db-pgtap` and start only when `hygiene` and `api-static` succeeded and `db-pgtap` succeeded or was skipped by its lane. A red lint, type error, leftover check or pgTAP guard no longer pays for 75+ minutes of shards. The summary jobs `api` and `db` are unchanged and stay red when a gate fails: a shard job that was skipped because a gate failed is `skipped`, and `api` / `db` accept `skipped` only when `changes` said that lane has no work. Cost: the shards start 3 to 5 minutes later (the wait for the slowest gate).

## How to put each one back
* 1: replace the `group:` and `cancel-in-progress:` lines of `ci.yml` by the old two lines (`group: ci-${{ github.event_name }}-${{ github.event_name == 'pull_request' && github.head_ref || github.run_id }}` and `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`).
* 2: delete the `if: github.event_name != 'pull_request'` line of the `codeql` job.
* 3: in `api-tests` and `db-integration` set `needs: changes` and the `if:` back to `${{ !cancelled() && (needs.changes.result != 'success' || ...lane condition... ) }}` (the lane condition part is the last parenthesis of the new `if`).

## Still to do before the freeze (planner's plan)
A private copy of the repository under the owner's account, one full CI run there, and the real billed minutes, run time and any out-of-memory failure on the db shards (a private repository gets the 2-CPU, 7 GB runner, not the 4-CPU, 16 GB one). Only then: item D, fewer shards.
