"""What the setup-flow routes share: the repository, the planner, the call-list service (its people) and the employees repository (the default employee)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.setup_flow.planner import Planner
from app.setup_flow.repository import SetupFlowRepository


class SetupFlowService:
    def __init__(self, repo: SetupFlowRepository, planner: Planner | None, outgoing: Any = None, employees: Any = None) -> None:
        self.repo, self.planner, self.outgoing, self.employees = repo, planner, outgoing, employees

    def bind(self, outgoing: Any, employees: Any) -> None:
        """The call-list service and the employees repository exist only once the runtime does."""
        self.outgoing, self.employees = outgoing, employees
