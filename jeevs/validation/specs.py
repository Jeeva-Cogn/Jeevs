"""Project specifications for real-world validation.

These are the specs Prime is asked to deliver, organized by difficulty level.
A spec is data — a name, its requirements, and the success criteria a delivery
is judged against. Running a spec through Prime and scoring the result honestly
is the job of :mod:`.harness`; this module only declares what to build.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ProjectSpec:
    name: str
    level: int
    summary: str
    requirements: tuple[str, ...]
    success_criteria: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "level": self.level, "summary": self.summary,
                "requirements": list(self.requirements),
                "success_criteria": list(self.success_criteria)}


def _spec(name: str, level: int, summary: str, reqs: list[str],
          criteria: list[str]) -> ProjectSpec:
    return ProjectSpec(name=name, level=level, summary=summary,
                       requirements=tuple(reqs), success_criteria=tuple(criteria))


LEVEL_1: tuple[ProjectSpec, ...] = (
    _spec("todo-app", 1, "A todo application",
          ["create/read/update/delete todos", "mark complete", "persist state"],
          ["CRUD works", "state persists", "has tests"]),
    _spec("expense-tracker", 1, "An expense tracker",
          ["add expenses", "categorize", "monthly totals"],
          ["totals are correct", "categories work", "has tests"]),
    _spec("notes-app", 1, "A notes application",
          ["create/edit/delete notes", "search", "persist"],
          ["search returns matches", "notes persist", "has tests"]),
    _spec("task-manager", 1, "A task manager",
          ["tasks with priorities", "due dates", "filtering"],
          ["filter by priority/date", "has tests"]),
    _spec("url-shortener", 1, "A URL shortener",
          ["shorten URLs", "redirect", "collision-free codes"],
          ["redirects resolve", "codes are unique", "has tests"]),
    _spec("password-manager", 1, "A password manager",
          ["store credentials encrypted", "retrieve", "generate passwords"],
          ["secrets encrypted at rest", "generation works", "has tests"]),
)

LEVEL_2: tuple[ProjectSpec, ...] = (
    _spec("crm", 2, "A CRM", ["contacts", "deals pipeline", "activity log"],
          ["pipeline stages work", "activity recorded", "has tests"]),
    _spec("inventory", 2, "Inventory management",
          ["stock levels", "reorder points", "suppliers"],
          ["reorder alerts fire", "has tests"]),
    _spec("hrms", 2, "An HRMS", ["employees", "leave", "payroll summary"],
          ["leave balances correct", "has tests"]),
    _spec("hospital", 2, "Hospital management",
          ["patients", "appointments", "records"],
          ["appointment scheduling works", "has tests"]),
    _spec("school-erp", 2, "A school ERP",
          ["students", "grades", "attendance"],
          ["grade rollups correct", "has tests"]),
    _spec("banking-dashboard", 2, "A banking dashboard",
          ["accounts", "transactions", "balances"],
          ["balances reconcile", "has tests"]),
    _spec("ecommerce", 2, "An e-commerce platform",
          ["catalog", "cart", "checkout"],
          ["checkout computes totals", "has tests"]),
)

LEVEL_3: tuple[ProjectSpec, ...] = (
    _spec("job-portal", 3, "A job portal",
          ["listings", "applications", "search"],
          ["search + apply flow works", "has tests"]),
    _spec("career-platform", 3, "A career platform",
          ["profiles", "recommendations", "messaging"],
          ["recommendations rank", "has tests"]),
    _spec("ai-research-assistant", 3, "An AI research assistant",
          ["ingest sources", "summarize", "cite"],
          ["citations resolve", "has tests"]),
    _spec("ai-coding-assistant", 3, "An AI coding assistant",
          ["read repo", "propose changes", "run tests"],
          ["proposals apply", "has tests"]),
    _spec("autonomous-devops", 3, "An autonomous DevOps platform",
          ["pipelines", "deploys", "rollback"],
          ["rollback recovers", "has tests"]),
    _spec("multi-agent-automation", 3, "A multi-agent automation platform",
          ["agents", "coordination", "task graph"],
          ["coordination completes graph", "has tests"]),
)

# The operator's real priority projects (Phase-3 delivery queue). These are
# data for the existing harness, not new framework — Prime is asked to deliver
# them, and each run is recorded honestly.
OPERATOR_PROJECTS: tuple[ProjectSpec, ...] = (
    _spec("expense-tracker", 1, "The operator's expense tracker",
          ["add/categorize expenses", "monthly + category totals", "export"],
          ["totals reconcile", "export works", "has tests"]),
    _spec("careeros", 3, "CareerOS — a career operating system",
          ["profiles", "goals + milestones", "opportunity matching"],
          ["matching ranks opportunities", "milestones track", "has tests"]),
    _spec("credit-society", 2, "Credit society enhancements",
          ["member accounts", "loans + interest", "statements"],
          ["interest computes correctly", "statements balance", "has tests"]),
    _spec("job-portal", 3, "The operator's job portal",
          ["listings", "applications", "employer + seeker views"],
          ["apply flow works", "search returns matches", "has tests"]),
    _spec("personal-portfolio", 1, "A personal portfolio site",
          ["projects", "about", "contact"],
          ["responsive", "contact submits", "has tests"]),
    _spec("operator-crm", 2, "The operator's CRM",
          ["contacts", "pipeline", "activity log"],
          ["pipeline stages work", "has tests"]),
    _spec("inventory-system", 2, "An inventory system",
          ["stock", "reorder points", "reporting"],
          ["reorder alerts fire", "reports are correct", "has tests"]),
    _spec("ai-research-assistant", 3, "An AI research assistant",
          ["ingest", "summarize", "cite"],
          ["citations resolve", "has tests"]),
    _spec("developer-dashboard", 2, "A developer dashboard",
          ["repo health", "CI status", "metrics"],
          ["metrics render", "has tests"]),
    _spec("internal-jeevs-tools", 2, "Internal Jeevs tooling",
          ["audit runner", "delivery reports", "operator utilities"],
          ["reports generate", "has tests"]),
)

ALL_SPECS: tuple[ProjectSpec, ...] = LEVEL_1 + LEVEL_2 + LEVEL_3


def specs_for_level(level: int) -> tuple[ProjectSpec, ...]:
    return tuple(s for s in ALL_SPECS if s.level == level)


def spec_by_name(name: str) -> ProjectSpec | None:
    return next((s for s in ALL_SPECS if s.name == name), None)
