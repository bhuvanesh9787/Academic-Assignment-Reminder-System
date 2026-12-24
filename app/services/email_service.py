from __future__ import annotations

from flask import current_app
from flask_mail import Message
from app.extensions import mail


def is_mail_configured() -> bool:
    if current_app.config.get("MAIL_SUPPRESS_SEND"):
        return True
    return bool(
        current_app.config.get("MAIL_SERVER")
        and current_app.config.get("MAIL_USERNAME")
        and current_app.config.get("MAIL_PASSWORD")
    )


def send_email(to: str, subject: str, body: str) -> tuple[bool, str | None]:
    """Send an email safely without exposing credentials or crashing the app."""
    if not to:
        return False, "Recipient email is missing."

    if not is_mail_configured():
        current_app.logger.info(
            "Email skipped for %s: mail server credentials are not configured.", to
        )
        return False, "Mail configuration is missing."

    sender = (
        current_app.config.get("MAIL_DEFAULT_SENDER")
        or current_app.config.get("MAIL_USERNAME")
        or "noreply@academic-reminder.local"
    )
    try:
        msg = Message(subject=subject, recipients=[to], body=body, sender=sender)
        mail.send(msg)
        current_app.logger.info("Email sent to %s (%s)", to, subject)
        return True, None
    except Exception as exc:
        err_name = type(exc).__name__
        current_app.logger.warning("Email delivery failed for %s (%s)", to, err_name)
        return False, f"Email delivery failed ({err_name})."


def send_join_decision_email(
    student,
    department,
    section,
    decision: str,
    staff_name: str,
    reason: str | None = None,
) -> tuple[bool, str | None]:
    """Notify a student via email when their joining request is approved or rejected."""
    dept_label = f"{department.name} ({department.code})" if department else "Department"
    sec_label = section.name if section else "Section"

    if decision == "approved":
        subject = f"Joining Request Approved - {dept_label} / {sec_label}"
        body = (
            f"Hello {student.name},\n\n"
            f"Your request to join {dept_label}, Section {sec_label} has been APPROVED by {staff_name}.\n\n"
            f"Your student account is now active. You can log in to access your Student Dashboard, "
            f"view assigned coursework, and receive deadline reminders.\n"
        )
    else:
        subject = f"Joining Request Rejected - {dept_label} / {sec_label}"
        reason_line = f"Reason: {reason}\n\n" if reason else ""
        body = (
            f"Hello {student.name},\n\n"
            f"Your request to join {dept_label}, Section {sec_label} was REJECTED by {staff_name}.\n"
            f"{reason_line}"
            f"You may log in to review the details and submit a new joining request if permitted.\n"
        )

    return send_email(student.email, subject, body)
