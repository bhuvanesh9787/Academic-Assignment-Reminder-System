from __future__ import annotations

import os
from datetime import timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, current_app
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models import Assignment, AssignmentRecipient, ReminderLog, Submission, User, utcnow
from app.services.email_service import send_email
from app.utils.datetime_utils import format_local_dt

_scheduler: BackgroundScheduler | None = None


def _interval_label(hours: float) -> str:
    if hours.is_integer():
        return f"{int(hours)}_hour"
    return f"{str(hours).replace('.', '_')}_hour"


def _build_assignment_email(
    assignment: Assignment, student: User, reminder_type: str
) -> tuple[str, str]:
    deadline_str = format_local_dt(assignment.deadline)
    tz_name = current_app.config.get("APP_TIMEZONE", "UTC")
    creator_name = assignment.creator.name if assignment.creator else "Staff"
    subject_line = f" ({assignment.subject})" if assignment.subject else ""

    if reminder_type == "assigned":
        title = f"New Assignment: {assignment.title}"
        intro = f"You have been assigned '{assignment.title}'{subject_line} by {creator_name}."
    else:
        human_type = reminder_type.replace("_", " ")
        title = f"Deadline Reminder ({human_type}): {assignment.title}"
        intro = f"Reminder for '{assignment.title}'{subject_line} assigned by {creator_name}."

    body = (
        f"Hello {student.name},\n\n"
        f"{intro}\n"
        f"Priority: {assignment.priority.upper()}\n"
        f"Deadline ({tz_name}): {deadline_str}\n\n"
        f"Description:\n{assignment.description}\n\n"
        f"Please log in to the Academic Reminder portal to view details and submit your work.\n"
    )
    return title, body


def _ensure_reminder_row(
    assignment_id: int, student_id: int, reminder_type: str, scheduled_at
) -> ReminderLog | None:
    existing = ReminderLog.query.filter_by(
        assignment_id=assignment_id,
        student_id=student_id,
        reminder_type=reminder_type,
    ).first()
    if existing:
        return None
    row = ReminderLog(
        assignment_id=assignment_id,
        student_id=student_id,
        reminder_type=reminder_type,
        scheduled_at=scheduled_at,
        status="pending",
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return None
    return row


def schedule_assignment_reminders(
    assignment: Assignment, only_student_ids: set[int] | None = None
) -> dict[str, int]:
    """Persist reminder records in SQL and send immediate assignment notifications."""
    now = utcnow()
    summary = {"sent": 0, "scheduled": 0, "failed": 0}
    intervals: list[float] = current_app.config.get("REMINDER_INTERVALS_HOURS", [24.0, 1.0])

    links = AssignmentRecipient.query.filter_by(assignment_id=assignment.id).all()
    if only_student_ids is not None:
        links = [l for l in links if l.student_id in only_student_ids]

    for link in links:
        student = db.session.get(User, link.student_id)
        if not student or not student.is_active:
            continue

        # 1. Immediate assignment notification
        assigned_log = _ensure_reminder_row(assignment.id, student.id, "assigned", now)
        if assigned_log:
            subject, body = _build_assignment_email(assignment, student, "assigned")
            ok, err = send_email(student.email, subject, body)
            if ok:
                assigned_log.status = "sent"
                assigned_log.sent_at = utcnow()
                summary["sent"] += 1
            else:
                assigned_log.status = "failed"
                assigned_log.error_message = (err or "Delivery failed")[:255]
                summary["failed"] += 1

        # 2. Future pre-deadline reminder records (never schedule for past deadlines)
        if assignment.deadline > now:
            for hours in intervals:
                run_at = assignment.deadline - timedelta(hours=hours)
                if run_at <= now:
                    continue
                r_type = _interval_label(hours)
                log_row = _ensure_reminder_row(assignment.id, student.id, r_type, run_at)
                if log_row:
                    summary["scheduled"] += 1

    db.session.commit()
    return summary


def sync_pending_reminder_deadlines(assignment: Assignment) -> None:
    """Update pending future reminder timestamps when an assignment deadline changes."""
    now = utcnow()
    intervals: list[float] = current_app.config.get("REMINDER_INTERVALS_HOURS", [24.0, 1.0])
    label_to_hours = {_interval_label(h): h for h in intervals}

    pending_logs = ReminderLog.query.filter_by(
        assignment_id=assignment.id, status="pending"
    ).all()
    for log in pending_logs:
        hours = label_to_hours.get(log.reminder_type)
        if hours is None:
            continue
        new_time = assignment.deadline - timedelta(hours=hours)
        if new_time > now:
            log.scheduled_at = new_time
        else:
            db.session.delete(log)
    db.session.commit()


def process_due_reminders() -> dict[str, int]:
    """Process all pending reminders in SQL whose scheduled_at has arrived."""
    now = utcnow()
    due_logs = (
        ReminderLog.query.filter(
            ReminderLog.status == "pending",
            ReminderLog.scheduled_at <= now,
        )
        .order_by(ReminderLog.scheduled_at.asc())
        .all()
    )

    stats = {"sent": 0, "failed": 0, "skipped": 0}
    for log in due_logs:
        assignment = db.session.get(Assignment, log.assignment_id)
        student = db.session.get(User, log.student_id)
        if not assignment or assignment.is_archived or not student or not student.is_active:
            log.status = "failed"
            log.error_message = "Assignment archived or recipient inactive."
            stats["skipped"] += 1
            continue

        if assignment.deadline <= now:
            log.status = "failed"
            log.error_message = "Deadline passed before reminder could be sent."
            stats["skipped"] += 1
            continue

        submission = Submission.query.filter_by(
            assignment_id=assignment.id, student_id=student.id
        ).first()
        if submission and submission.status in ("submitted", "reviewed", "late"):
            log.status = "sent"
            log.sent_at = now
            log.error_message = "Skipped email: already submitted."
            stats["skipped"] += 1
            continue

        subject, body = _build_assignment_email(assignment, student, log.reminder_type)
        ok, err = send_email(student.email, subject, body)
        if ok:
            log.status = "sent"
            log.sent_at = utcnow()
            log.error_message = None
            stats["sent"] += 1
        else:
            log.status = "failed"
            log.error_message = (err or "Delivery failed")[:255]
            stats["failed"] += 1

    db.session.commit()
    return stats


def init_scheduler(app: Flask) -> None:
    """Start the background reminder worker once (avoiding Flask reloader duplicates)."""
    global _scheduler
    if app.config.get("TESTING") or os.getenv("FLASK_TESTING") == "1":
        return
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    if _scheduler and _scheduler.running:
        return

    def _run_job():
        with app.app_context():
            try:
                process_due_reminders()
            except Exception as exc:
                app.logger.warning("Reminder worker error (%s)", type(exc).__name__)

    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        _run_job,
        trigger="interval",
        seconds=60,
        id="process_due_reminders_job",
        replace_existing=True,
        max_instances=1,
    )
    _scheduler.start()
