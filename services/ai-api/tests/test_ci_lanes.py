# ruff: noqa: E501
"""CI test lanes (owner, 12 Nov 2026: only what a change can affect, everything on main): runs the REAL decision script of .github/workflows/ci.yml in a throw-away git repository for each kind of change."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def run_block(after: str) -> str:
    """The shell text of the first `run: |` block after the line containing `after` (dedented)."""
    lines = WORKFLOW.splitlines()
    start = next(i for i, line in enumerate(lines) if after in line)
    first = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[first]) - len(lines[first].lstrip()) + 2
    body: list[str] = []
    for line in lines[first + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:] if line.strip() else "")
    return "\n".join(body)


def job_text(name: str) -> str:
    """The text of one top-level job of the workflow."""
    m = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  [a-z0-9-]+:\n|\Z)", WORKFLOW, re.S | re.M)
    assert m, name
    return m.group(1)


DECIDE = run_block("id: decide")


def lanes(tmp_path: Path, changed: list[str], event: str = "pull_request", *, draft: bool = False, push_base: bool = False) -> dict[str, str]:
    def git(*args: str) -> str:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}
        return subprocess.run(["git", *args], cwd=tmp_path, env=env, capture_output=True, text=True, check=True).stdout.strip()  # noqa: S603, S607

    tmp_path.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", "main")
    (tmp_path / "scripts" / "ci").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "ci" / "lanes.sh", tmp_path / "scripts" / "ci" / "lanes.sh")   # the decision script of the workflow lives in scripts/ci/lanes.sh
    (tmp_path / "README.md").write_text("x")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD")
    for rel in changed:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("changed")
    git("add", "-A")
    git("commit", "-q", "-m", "change")
    head = git("rev-parse", "HEAD")
    out = tmp_path / "github_output"
    summary = tmp_path / "summary"
    env = {**os.environ, "EVENT": event, "BASE_SHA": base, "HEAD_SHA": head, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary), "DRAFT": "true" if draft else "false",
           **({"BEFORE_SHA": base, "PUSHED_SHA": head} if push_base else {})}
    subprocess.run(["bash", "-c", DECIDE], cwd=tmp_path, env=env, capture_output=True, text=True, check=True)  # noqa: S603, S607
    return dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)


@pytest.mark.parametrize(
    ("changed", "unit", "integration", "pgtap", "docs"),
    [
        (["docs/plans/x.md"], "false", "false", "false", "true"),         # a document: only the tests that read docs/ (the `docs` marker); never the database lanes
        (["README.md"], "false", "false", "false", "false"),                    # a markdown file nothing reads
        (["apps/web/lib/x.ts"], "false", "false", "false", "false"),            # the web has its own lanes
        (["e2e/staging-x.mjs"], "false", "false", "false", "false"),
        (["deploy/staging.sh"], "true", "false", "false", "false"),             # unit tests read the deploy scripts; no database
        (["services/ai-api/app/today/routes.py"], "true", "true", "false", "false"),
        (["supabase/migrations/20261231510000_x.sql"], "true", "true", "true", "false"),
        (["tests/integration/test_x.py"], "false", "true", "false", "false"),
        (["docs/runbooks/agents-kill-switch.md"], "true", "true", "false", "false"),   # an integration test runs its SQL blocks (and docs run the unit lane)
        ([".github/workflows/ci.yml"], "true", "true", "true", "false"),        # a change to the CI itself runs everything
        (["scripts/ci/shard_tests.py"], "true", "true", "true", "false"),
        (["something/nobody/listed.py"], "true", "true", "true", "false"),      # fail closed
        (["docs/a.md", "services/ai-api/app/x.py"], "true", "true", "false", "true"),   # the union of the lanes
    ],
)
def test_each_kind_of_change_runs_exactly_its_lanes(tmp_path: Path, changed: list[str], unit: str, integration: str, pgtap: str, docs: str) -> None:
    got = lanes(tmp_path, changed)
    assert (got["unit"], got["integration"], got["pgtap"], got["docs"]) == (unit, integration, pgtap, docs), got


def test_a_push_whose_base_cannot_be_compared_the_nightly_run_and_a_run_by_hand_run_every_lane(tmp_path: Path) -> None:
    for event in ("push", "schedule", "workflow_dispatch"):
        got = lanes(tmp_path / event, ["README.md"], event=event)
        assert (got["unit"], got["integration"], got["pgtap"], got["web"], got["webtests"], got["docs"]) == ("true",) * 6, event


def test_a_push_to_main_runs_the_lanes_its_own_change_can_affect(tmp_path: Path) -> None:
    """22 Dec 2026 (CI minutes before the repository goes private): the pull request already ran its lanes; the nightly run tests everything together."""
    web = lanes(tmp_path / "web", ["apps/web/lib/x.ts"], event="push", push_base=True)
    assert (web["unit"], web["integration"], web["pgtap"], web["webtests"]) == ("false", "false", "false", "true")
    db = lanes(tmp_path / "db", ["supabase/migrations/20261231999999_x.sql"], event="push", push_base=True)
    assert (db["unit"], db["integration"], db["pgtap"]) == ("true", "true", "true")
    assert "schedule:" not in WORKFLOW and "workflow_dispatch:" in WORKFLOW, "31 Dec 2026: no nightly run (private minutes); the full run by hand"


def test_a_draft_runs_only_the_light_checks_and_marking_it_ready_runs_everything(tmp_path: Path) -> None:
    got = lanes(tmp_path, ["supabase/migrations/20261231999999_x.sql"], draft=True)
    assert set(got.values()) == {"false"} and len(got) == 6
    assert "ready_for_review" in WORKFLOW


def test_every_database_and_unit_job_is_tied_to_its_lane_and_the_aggregators_know_them() -> None:
    assert "outputs.unit" in job_text("api-tests") and "outputs.docs" in job_text("api-tests") and "outputs.db" not in job_text("api-tests")
    assert "outputs.pgtap" in job_text("db-pgtap")
    integration = re.findall(r"^  (db-integration[a-z0-9-]*):\n", WORKFLOW, re.M)
    assert integration and all("outputs.integration" in job_text(k) for k in integration)
    needs = re.search(r"^  db:\n    needs: \[([^\]]*)\]", WORKFLOW, re.M)
    assert needs
    listed = {n.strip() for n in needs.group(1).split(",")}
    assert listed == {"changes", "db-pgtap", *integration}, "the required `db` check must wait for every db job"
    expected = int(re.search(r'EXPECTED_GROUPS: "(\d+)"', WORKFLOW).group(1))  # type: ignore[union-attr]
    assert expected == len([n for n in listed if n.startswith("db-")]), "EXPECTED_GROUPS counts the db jobs the aggregator needs"


def test_the_workflow_still_has_every_job_the_branch_protection_and_the_lanes_rely_on() -> None:
    """A tooling edit once removed five jobs by accident (18 Nov 2026): the list is pinned here."""
    jobs = set(re.findall(r"^  ([a-z][a-z0-9-]*):\n", WORKFLOW.split("\njobs:\n", 1)[1], re.M))
    assert {"changes", "packages", "hygiene", "web-static", "web-tests", "web", "api-static", "api-tests", "api", "db-pgtap", "db-integration", "visual", "db"} <= jobs, jobs
