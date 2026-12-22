"""What the Jobs routes need from the process: the two flags, where the pack files are, and a clock (injectable, like the Lead Finder's). None when JOBS is off: every route then answers 404."""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import Settings
from app.jobs.samples import SampleStore
from app.jobs.sell import SellStore
from app.jobs.trust import TrustStore
from app.packs.registry import default_directory


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class JobsRuntime:
    get_paid: bool = False
    directory: Path | None = None
    clock: Callable[[], datetime] = field(default=_now)
    samples: SampleStore | None = None   # the spoken samples of the job cards (ops.job_samples); None in tests that do not use them
    trust: TrustStore | None = None      # the do-not-call list and the FAQs (migration 20261231986900); None in tests that do not use them
    qualification: bool = False          # QUALIFICATION (docs/contracts/qualification.md): the job's own questions and rule; off = the page shows none and a write is a 404
    sell: Any = None                     # app/jobs/sell.SellStore: the "What you sell" entries of the four non-product styles (migration 20261231988100); None in tests that do not use them
    plans: Any = None                    # app/jobs/plans.PlanStore: the plan cards of "New team member" (migration 20261231998570); None in tests that do not use them


def build_jobs(settings: Settings, rest_url: str | None = None, anon_key: str | None = None) -> JobsRuntime | None:
    if settings.jobs != "on":
        return None
    # here, not at the top: app/jobs/plans.py reads the jobs' own modules, which read this one
    from app.jobs.plans import PlanStore

    directory = Path(settings.packs_dir) if settings.packs_dir else default_directory()
    return JobsRuntime(get_paid=settings.jobs_get_paid == "on", directory=directory, samples=SampleStore(rest_url, anon_key) if rest_url and anon_key else None,
                       trust=TrustStore(rest_url, anon_key) if rest_url and anon_key else None, sell=SellStore(rest_url, anon_key) if rest_url and anon_key else None, qualification=bool(settings.qualification),
                       plans=PlanStore(rest_url, anon_key) if rest_url and anon_key else None)
