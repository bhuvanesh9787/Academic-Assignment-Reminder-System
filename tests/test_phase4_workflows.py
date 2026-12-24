from datetime import timedelta
from app.extensions import db
from app.models import Assignment, AssignmentRecipient, Submission, utcnow
from tests.conftest import create_user, extract_csrf


def login_as(client, email: str, password: str):
    token = extract_csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=False,
    )


def logout(client):
    token = extract_csrf(client.get("/profile").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": token})


def test_multi_recipient_assignment_and_isolation(app, client):
    with app.app_context():
        s1 = create_user("Student One", "s1@college.edu", "Password123", "student")
        s2 = create_user("Student Two", "s2@college.edu", "Password123", "student")
        s3 = create_user("Student Three", "s3@college.edu", "Password123", "student")
        inactive = create_user("Inactive Stu", "s4@college.edu", "Password123", "student", is_active=False)
        staff1 = create_user("Staff One", "st1@college.edu", "Password123", "staff")
        staff2 = create_user("Staff Two", "st2@college.edu", "Password123", "staff")
        s1_id, s2_id, s3_id, inactive_id = s1.id, s2.id, s3.id, inactive.id

    login_as(client, "st1@college.edu", "Password123")
    page = client.get("/staff/assignments/create")
    assert page.status_code == 200
    token = extract_csrf(page.get_data(as_text=True))

    # Past deadline rejected
    past_dt = (utcnow() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    resp_past = client.post(
        "/staff/assignments/create",
        data={
            "csrf_token": token,
            "title": "Past Task",
            "subject": "CS101",
            "description": "Should fail due to past deadline.",
            "priority": "high",
            "deadline": past_dt,
            "recipient_ids": [str(s1_id)],
        },
    )
    assert resp_past.status_code == 400

    # Inactive student rejected
    future_dt = (utcnow() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
    resp_inactive = client.post(
        "/staff/assignments/create",
        data={
            "csrf_token": token,
            "title": "Invalid Student Task",
            "subject": "CS101",
            "description": "Should fail due to inactive recipient.",
            "priority": "medium",
            "deadline": future_dt,
            "recipient_ids": [str(inactive_id)],
        },
    )
    assert resp_inactive.status_code == 400

    # Valid multi-recipient assignment for s1 and s2 (not s3)
    resp_ok = client.post(
        "/staff/assignments/create",
        data={
            "csrf_token": token,
            "title": "Algorithms Lab 1",
            "subject": "CS201",
            "description": "Implement merge sort and analyze complexity.",
            "priority": "high",
            "deadline": future_dt,
            "recipient_ids": [str(s1_id), str(s2_id)],
        },
        follow_redirects=False,
    )
    assert resp_ok.status_code == 302

    with app.app_context():
        a = Assignment.query.filter_by(title="Algorithms Lab 1").first()
        assert a is not None
        assert len(a.recipients) == 2
        assert len(a.submissions) == 2
        a_id = a.id

    logout(client)

    # Staff 2 cannot see or edit Staff 1's assignment
    login_as(client, "st2@college.edu", "Password123")
    assert b"Algorithms Lab 1" not in client.get("/staff/").data
    assert client.get(f"/staff/assignments/{a_id}").status_code == 403
    assert client.get(f"/staff/assignments/{a_id}/edit").status_code == 403
    logout(client)

    # Student 3 cannot view or submit Student 1/2's assignment
    login_as(client, "s3@college.edu", "Password123")
    assert b"Algorithms Lab 1" not in client.get("/student/").data
    assert client.get(f"/student/assignments/{a_id}").status_code == 403
    tok3 = extract_csrf(client.get("/student/").get_data(as_text=True))
    assert (
        client.post(
            f"/student/assignments/{a_id}/submit",
            data={"csrf_token": tok3, "submission_text": "Unauthorized submit"},
        ).status_code
        == 403
    )


def test_submission_review_and_delete_protection(app, client):
    with app.app_context():
        s1 = create_user("Student One", "stu1@college.edu", "Password123", "student")
        st1 = create_user("Staff One", "stf1@college.edu", "Password123", "staff")
        hod = create_user("HOD One", "hod1@college.edu", "Password123", "hod")

        a = Assignment(
            title="Database Design",
            description="Submit ER diagram notes.",
            subject="DBMS",
            priority="high",
            deadline=utcnow() + timedelta(days=2),
            created_by_id=st1.id,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=s1.id))
        db.session.add(Submission(assignment_id=a.id, student_id=s1.id, status="pending"))
        db.session.commit()
        a_id, s1_id = a.id, s1.id

    # Student submits
    login_as(client, "stu1@college.edu", "Password123")
    detail_page = client.get(f"/student/assignments/{a_id}")
    assert detail_page.status_code == 200
    tok = extract_csrf(detail_page.get_data(as_text=True))

    sub_resp = client.post(
        f"/student/assignments/{a_id}/submit",
        data={"csrf_token": tok, "submission_text": "Completed ER schema and normalization."},
        follow_redirects=True,
    )
    assert sub_resp.status_code == 200

    # Duplicate submit without allow_resubmit=1 is rejected cleanly
    dup_resp = client.post(
        f"/student/assignments/{a_id}/submit",
        data={
            "csrf_token": tok,
            "submission_text": "Accidental double click",
            "allow_resubmit": "0",
        },
        follow_redirects=True,
    )
    assert b"already submitted" in dup_resp.data

    with app.app_context():
        sub = Submission.query.filter_by(assignment_id=a_id, student_id=s1_id).first()
        assert sub.status == "submitted"
        assert sub.submitted_at is not None
        assert "Completed ER schema" in sub.submission_text

    logout(client)

    # Staff cannot hard delete after submission; staff reviews submission
    login_as(client, "stf1@college.edu", "Password123")
    staff_detail = client.get(f"/staff/assignments/{a_id}")
    assert staff_detail.status_code == 200
    stf_tok = extract_csrf(staff_detail.get_data(as_text=True))

    del_resp = client.post(
        f"/staff/assignments/{a_id}/delete",
        data={"csrf_token": stf_tok},
        follow_redirects=True,
    )
    assert b"Cannot delete an assignment after students have submitted work" in del_resp.data

    rev_resp = client.post(
        f"/staff/assignments/{a_id}/submissions/{s1_id}/review",
        data={
            "csrf_token": stf_tok,
            "status": "reviewed",
            "feedback": "Well-structured ER diagram and 3NF proof.",
        },
        follow_redirects=True,
    )
    assert rev_resp.status_code == 200

    with app.app_context():
        sub = Submission.query.filter_by(assignment_id=a_id, student_id=s1_id).first()
        assert sub.status == "reviewed"
        assert "3NF proof" in sub.feedback
        assert sub.reviewed_at is not None

    logout(client)

    # Once reviewed, student cannot overwrite submission
    login_as(client, "stu1@college.edu", "Password123")
    locked_resp = client.post(
        f"/student/assignments/{a_id}/submit",
        data={
            "csrf_token": extract_csrf(client.get(f"/student/assignments/{a_id}").get_data(as_text=True)),
            "submission_text": "Attempt edit after review",
            "allow_resubmit": "1",
        },
        follow_redirects=True,
    )
    assert b"already been reviewed" in locked_resp.data
    logout(client)

    # HOD can view institution-wide assignments and inspect
    login_as(client, "hod1@college.edu", "Password123")
    assert b"Database Design" in client.get("/hod/assignments").data
    assert b"3NF proof" in client.get(f"/hod/assignments/{a_id}").data
