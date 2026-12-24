from __future__ import annotations

from dataclasses import dataclass
from app.models import Assignment, Submission, utcnow


@dataclass
class SubmissionViewInfo:
    effective_status: str
    badge_class: str
    badge_icon: str
    label: str
    is_overdue: bool


STATUS_META = {
    "pending": ("bg-warning text-dark", "bi-hourglass-split", "Pending"),
    "submitted": ("bg-info text-dark", "bi-check2-circle", "Submitted"),
    "reviewed": ("bg-success", "bi-patch-check-fill", "Reviewed"),
    "late": ("bg-secondary", "bi-clock-history", "Late"),
    "overdue": ("bg-danger", "bi-exclamation-octagon-fill", "Overdue"),
}


def compute_effective_status(
    assignment: Assignment, submission: Submission | None, now=None
) -> SubmissionViewInfo:
    now = now or utcnow()
    stored = submission.status if submission else "pending"
    is_past_due = assignment.deadline < now

    if stored == "pending" and is_past_due:
        effective = "overdue"
    else:
        effective = stored

    badge_class, badge_icon, label = STATUS_META.get(
        effective, ("bg-secondary", "bi-question-circle", effective.title())
    )
    return SubmissionViewInfo(
        effective_status=effective,
        badge_class=badge_class,
        badge_icon=badge_icon,
        label=label,
        is_overdue=(effective == "overdue"),
    )
