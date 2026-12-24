import sqlite3
from datetime import timedelta
from app.extensions import db
from app.models import Assignment, AssignmentRecipient, Submission, User, utcnow
from scripts.migrate_sqlite_to_mysql import import_sqlite
from tests.conftest import create_user, extract_csrf


def login_as(client, email: str, password: str):
    tok = extract_csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={"csrf_token": tok, "email": email, "password": password},
        follow_redirects=False,
    )


def test_student_search_filters_and_profile_password_update(app, client):
    with app.app_context():
        stu = create_user("Stu Filter", "stuf@college.edu", "Password123", "student")
        stf = create_user("Staff Filter", "stff@college.edu", "Password123", "staff")

        a1 = Assignment(
            title="Operating Systems Project",
            subject="OS",
            description="Process scheduling simulator.",
            priority="high",
            deadline=utcnow() + timedelta(days=5),
            created_by_id=stf.id,
        )
        a2 = Assignment(
            title="Linear Algebra Homework",
            subject="MATH",
            description="Eigenvalues worksheet.",
            priority="low",
            deadline=utcnow() - timedelta(days=1),
            created_by_id=stf.id,
        )
        db.session.add_all([a1, a2])
        db.session.flush()
        for a in (a1, a2):
            db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=stu.id))
            db.session.add(Submission(assignment_id=a.id, student_id=stu.id, status="pending"))
        db.session.commit()

    login_as(client, "stuf@college.edu", "Password123")

    # Search filter
    r_search = client.get("/student/?q=Operating")
    assert r_search.status_code == 200
    assert b"Operating Systems Project" in r_search.data
    assert b"Linear Algebra Homework" not in r_search.data

    # Overdue filter
    r_overdue = client.get("/student/?status=overdue")
    assert b"Linear Algebra Homework" in r_overdue.data
    assert b"Operating Systems Project" not in r_overdue.data

    # Profile & password update
    prof_page = client.get("/profile")
    assert prof_page.status_code == 200
    tok = extract_csrf(prof_page.get_data(as_text=True))
    client.post(
        "/profile",
        data={
            "csrf_token": tok,
            "save_profile": "1",
            "name": "Stu Updated",
            "student_identifier": "ST-99",
            "department": "IT",
        },
    )
    client.post(
        "/profile",
        data={
            "csrf_token": tok,
            "change_password": "1",
            "current_password": "Password123",
            "new_password": "NewPassword456",
            "confirm_password": "NewPassword456",
        },
    )
    with app.app_context():
        updated = User.query.filter_by(email="stuf@college.edu").first()
        assert updated.name == "Stu Updated"
        assert updated.student_identifier == "ST-99"
        assert updated.check_password("NewPassword456")


def test_staff_edit_archive_and_delete_when_unsubmitted(app, client):
    with app.app_context():
        s1 = create_user("S1", "s1e@college.edu", "Password123", "student")
        s2 = create_user("S2", "s2e@college.edu", "Password123", "student")
        stf = create_user("Stf", "stfe@college.edu", "Password123", "staff")
        s1_id, s2_id = s1.id, s2.id

        a = Assignment(
            title="Initial Title",
            subject="CS101",
            description="Initial description.",
            priority="medium",
            deadline=utcnow() + timedelta(days=4),
            created_by_id=stf.id,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=s1_id))
        db.session.add(Submission(assignment_id=a.id, student_id=s1_id, status="pending"))
        db.session.commit()
        a_id = a.id

    login_as(client, "stfe@college.edu", "Password123")
    edit_page = client.get(f"/staff/assignments/{a_id}/edit")
    assert edit_page.status_code == 200
    tok = extract_csrf(edit_page.get_data(as_text=True))

    # Edit title and reassign to s2
    new_dl = (utcnow() + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M")
    resp = client.post(
        f"/staff/assignments/{a_id}/edit",
        data={
            "csrf_token": tok,
            "title": "Updated Title",
            "subject": "CS102",
            "description": "Updated description text.",
            "priority": "high",
            "deadline": new_dl,
            "recipient_ids": [str(s2_id)],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302

    with app.app_context():
        edited = db.session.get(Assignment, a_id)
        assert edited.title == "Updated Title"
        assert [r.student_id for r in edited.recipients] == [s2_id]

    # Archive then delete (allowed since no submissions exist)
    client.post(f"/staff/assignments/{a_id}/archive", data={"csrf_token": tok})
    with app.app_context():
        assert db.session.get(Assignment, a_id).is_archived is True

    client.post(f"/staff/assignments/{a_id}/delete", data={"csrf_token": tok})
    with app.app_context():
        assert db.session.get(Assignment, a_id) is None


def test_sqlite_import_script_migrates_legacy_data_safely(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_db)
    conn.execute(
        "CREATE TABLE user (id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT, role TEXT)"
    )
    conn.execute(
        "CREATE TABLE assignment (id INTEGER PRIMARY KEY, title TEXT, description TEXT, deadline TEXT, assigned_by TEXT, assigned_to TEXT, created_at TEXT)"
    )
    conn.execute(
        "INSERT INTO user VALUES (1, 'Legacy Student', 'LEGACY@COLLEGE.EDU', 'pass1234', 'student')"
    )
    conn.execute(
        "INSERT INTO user VALUES (2, 'Legacy Staff', 'staff@college.edu', 'pass1234', 'staff')"
    )
    conn.execute(
        "INSERT INTO assignment VALUES (1, 'Legacy Task', 'Desc', '2026-12-30 12:00:00', 'Legacy Staff', 'legacy@college.edu', '2026-12-01 09:00:00')"
    )
    conn.commit()
    conn.close()

    target_db = tmp_path / "target.db"
    monkeypatch.setenv("FLASK_ENV", "testing")

    # Point import script to a file-backed test SQLite DB via temporary app override
    import scripts.migrate_sqlite_to_mysql as mig
    from app import create_app

    test_app = create_app("testing")
    test_app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{target_db.as_posix()}"
    with test_app.app_context():
        db.create_all()

    monkeypatch.setattr(mig, "create_app", lambda: test_app)
    mig.import_sqlite(legacy_db, dry_run=False)
    # Second run skips duplicates idempotently
    mig.import_sqlite(legacy_db, dry_run=False)

    with test_app.app_context():
        assert User.query.count() == 2
        stu = User.query.filter_by(email="legacy@college.edu").first()
        assert stu is not None
        assert stu.check_password("pass1234")
        assert Assignment.query.count() == 1
        assert AssignmentRecipient.query.count() == 1
        assert Submission.query.count() == 1
