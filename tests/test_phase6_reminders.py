from datetime import timedelta
from app.extensions import db, mail
from app.models import Assignment, AssignmentRecipient, ReminderLog, Submission, utcnow
from app.services.reminder_service import process_due_reminders, schedule_assignment_reminders
from tests.conftest import create_user, extract_csrf


def test_reminder_creation_deduplication_and_due_processing(app):
    with app.app_context():
        staff = create_user("Staff Mail", "staffm@college.edu", "Password123", "staff")
        s1 = create_user("Stu One", "s1m@college.edu", "Password123", "student")
        s2 = create_user("Stu Two", "s2m@college.edu", "Password123", "student")

        a = Assignment(
            title="Compiler Lab",
            description="Write lexer and parser.",
            priority="high",
            deadline=utcnow() + timedelta(hours=48),
            created_by_id=staff.id,
        )
        db.session.add(a)
        db.session.flush()
        for stu in (s1, s2):
            db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=stu.id))
            db.session.add(Submission(assignment_id=a.id, student_id=stu.id, status="pending"))
        db.session.commit()

        with mail.record_messages() as outbox:
            res1 = schedule_assignment_reminders(a)
            assert res1["sent"] == 2
            assert res1["scheduled"] == 4  # 24_hour and 1_hour for each of 2 students
            assert len(outbox) == 2

            # Re-running schedule does not duplicate rows or emails
            res2 = schedule_assignment_reminders(a)
            assert res2["sent"] == 0
            assert res2["scheduled"] == 0
            assert len(outbox) == 2

        # Student 1 submits before reminder fires; Student 2 stays pending
        sub1 = Submission.query.filter_by(assignment_id=a.id, student_id=s1.id).first()
        sub1.status = "submitted"
        sub1.submitted_at = utcnow()

        # Simulate time passing so 24_hour reminders become due
        for log in ReminderLog.query.filter_by(assignment_id=a.id, reminder_type="24_hour").all():
            log.scheduled_at = utcnow() - timedelta(minutes=1)
        db.session.commit()

        with mail.record_messages() as outbox:
            stats = process_due_reminders()
            assert stats["sent"] == 1  # only Student 2
            assert stats["skipped"] == 1  # Student 1 already submitted
            assert len(outbox) == 1
            assert outbox[0].recipients == ["s2m@college.edu"]


def test_short_deadline_skips_past_interval_reminders(app):
    with app.app_context():
        staff = create_user("Staff Short", "staffs@college.edu", "Password123", "staff")
        s1 = create_user("Stu Short", "s1s@college.edu", "Password123", "student")
        a = Assignment(
            title="Quick Quiz",
            description="Complete within 30 minutes.",
            priority="medium",
            deadline=utcnow() + timedelta(minutes=30),
            created_by_id=staff.id,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=s1.id))
        db.session.add(Submission(assignment_id=a.id, student_id=s1.id, status="pending"))
        db.session.commit()

        with mail.record_messages():
            res = schedule_assignment_reminders(a)
            assert res["sent"] == 1
            assert res["scheduled"] == 0
            assert ReminderLog.query.filter_by(assignment_id=a.id).count() == 1


def test_missing_mail_config_fails_safely_without_crashing(app):
    app.config["MAIL_SUPPRESS_SEND"] = False
    app.config["MAIL_USERNAME"] = None
    app.config["MAIL_PASSWORD"] = None

    with app.app_context():
        staff = create_user("Staff Safe", "staffsafe@college.edu", "Password123", "staff")
        s1 = create_user("Stu Safe", "s1safe@college.edu", "Password123", "student")
        a = Assignment(
            title="Offline Mail Test",
            description="Should persist failed log safely.",
            priority="low",
            deadline=utcnow() + timedelta(hours=30),
            created_by_id=staff.id,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=s1.id))
        db.session.commit()

        res = schedule_assignment_reminders(a)
        assert res["failed"] == 1
        assigned_log = ReminderLog.query.filter_by(
            assignment_id=a.id, reminder_type="assigned"
        ).first()
        assert assigned_log.status == "failed"
        assert "Mail configuration is missing" in assigned_log.error_message


def test_public_test_email_removed_and_hod_endpoint_protected(app, client):
    # Legacy public route must not exist
    assert client.get("/test_email").status_code == 404

    with app.app_context():
        create_user("Stu", "stu_t@college.edu", "Password123", "student")
        create_user("HOD", "hod_t@college.edu", "Password123", "hod")

    # Student cannot access HOD test-email
    tok_login = extract_csrf(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": tok_login, "email": "stu_t@college.edu", "password": "Password123"},
    )
    tok_stu = extract_csrf(client.get("/student/").get_data(as_text=True))
    assert client.post("/hod/test-email", data={"csrf_token": tok_stu}).status_code == 403
