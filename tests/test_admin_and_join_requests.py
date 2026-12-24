from datetime import timedelta
from io import BytesIO
from app.extensions import db, mail
from app.models import (
    AdminAuditLog,
    Assignment,
    AssignmentRecipient,
    Department,
    Section,
    StaffDepartmentAssignment,
    StaffSectionAssignment,
    StudentApprovalLog,
    StudentJoinRequest,
    Submission,
    User,
    utcnow,
)
from tests.conftest import create_user, extract_csrf


def login_as(client, email: str, password: str):
    tok = extract_csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={"csrf_token": tok, "email": email, "password": password},
        follow_redirects=False,
    )


def logout(client):
    tok = extract_csrf(client.get("/profile").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": tok})


def test_admin_cli_and_full_department_section_hod_staff_management(app, client):
    # 1. Admin CLI creates Admin account; public admin registration does not exist
    runner = app.test_cli_runner()
    res = runner.invoke(
        args=[
            "create-admin",
            "--name",
            "Chief Admin",
            "--email",
            "admin@college.edu",
            "--password",
            "AdminPass123",
        ]
    )
    assert res.exit_code == 0
    assert "Created Admin account" in res.output

    with app.app_context():
        admin = User.query.filter_by(email="admin@college.edu").first()
        assert admin is not None and admin.role == "admin"

    # Admin login
    login_as(client, "admin@college.edu", "AdminPass123")
    dash = client.get("/admin/")
    assert dash.status_code == 200

    # Test 1 & 14: Admin can create and manage all departments
    dept_page = client.get("/admin/departments")
    tok = extract_csrf(dept_page.get_data(as_text=True))
    for d_name, d_code in [
        ("Information Technology", "IT"),
        ("Computer Science and Engineering", "CSE"),
        ("Electronics and Communication Engineering", "ECE"),
    ]:
        r = client.post(
            "/admin/departments",
            data={"csrf_token": tok, "name": d_name, "code": d_code, "is_active": "y"},
            follow_redirects=True,
        )
        assert r.status_code == 200

    with app.app_context():
        it = Department.query.filter_by(code="IT").first()
        cse = Department.query.filter_by(code="CSE").first()
        ece = Department.query.filter_by(code="ECE").first()
        assert it and cse and ece
        it_id, cse_id, ece_id = it.id, cse.id, ece.id

    # Test 2: Admin can create sections within departments
    sec_page = client.get("/admin/sections")
    tok = extract_csrf(sec_page.get_data(as_text=True))
    for d_id, s_name in [
        (it_id, "IT-A"),
        (it_id, "IT-B"),
        (cse_id, "CSE-A"),
        (ece_id, "ECE-A"),
    ]:
        r = client.post(
            "/admin/sections",
            data={"csrf_token": tok, "department_id": str(d_id), "name": s_name, "is_active": "y"},
            follow_redirects=True,
        )
        assert r.status_code == 200

    with app.app_context():
        it_a = Section.query.filter_by(name="IT-A").first()
        it_b = Section.query.filter_by(name="IT-B").first()
        cse_a = Section.query.filter_by(name="CSE-A").first()
        ece_a = Section.query.filter_by(name="ECE-A").first()
        assert it_a and it_b and cse_a and ece_a
        it_a_id, it_b_id, cse_a_id, ece_a_id = it_a.id, it_b.id, cse_a.id, ece_a.id

    # Test 3: Admin can create HOD accounts & assign department
    hod_page = client.get("/admin/hods")
    tok = extract_csrf(hod_page.get_data(as_text=True))
    r_hod = client.post(
        "/admin/hods",
        data={
            "csrf_token": tok,
            "name": "HOD IT",
            "email": "hod.it@college.edu",
            "department_id": str(it_id),
            "password": "HodPass123",
        },
        follow_redirects=True,
    )
    assert r_hod.status_code == 200
    with app.app_context():
        hod_it = User.query.filter_by(email="hod.it@college.edu").first()
        assert hod_it is not None
        assert hod_it.role == "hod"
        assert hod_it.department_id == it_id

    # Test 4, 5, 6: Admin creates Staff and allocates to multiple departments & sections
    staff_page = client.get("/admin/staff")
    tok = extract_csrf(staff_page.get_data(as_text=True))
    r_stf = client.post(
        "/admin/staff",
        data={
            "csrf_token": tok,
            "name": "Staff Multi",
            "email": "staff.multi@college.edu",
            "password": "StaffPass123",
            "department_ids": [str(it_id), str(cse_id)],
            "section_ids": [str(it_a_id), str(cse_a_id)],
        },
        follow_redirects=True,
    )
    assert r_stf.status_code == 200

    with app.app_context():
        stf = User.query.filter_by(email="staff.multi@college.edu").first()
        assert stf is not None
        assert stf.assigned_department_ids == {it_id, cse_id}
        assert stf.assigned_section_ids == {it_a_id, cse_a_id}
        assert AdminAuditLog.query.count() >= 7


def test_student_join_request_approval_rejection_concurrency_and_email(app, client):
    with app.app_context():
        it = Department(name="Information Technology", code="IT", is_active=True)
        cse = Department(name="Computer Science", code="CSE", is_active=True)
        db.session.add_all([it, cse])
        db.session.flush()
        it_a = Section(department_id=it.id, name="IT-A", is_active=True)
        cse_a = Section(department_id=cse.id, name="CSE-A", is_active=True)
        db.session.add_all([it_a, cse_a])
        db.session.flush()

        staff_it = create_user("Staff IT", "staff.it@college.edu", "Password123", "staff")
        staff_it2 = create_user("Staff IT2", "staff.it2@college.edu", "Password123", "staff")
        staff_cse = create_user("Staff CSE", "staff.cse@college.edu", "Password123", "staff")

        for s in (staff_it, staff_it2):
            db.session.add(StaffDepartmentAssignment(staff_id=s.id, department_id=it.id))
            db.session.add(StaffSectionAssignment(staff_id=s.id, department_id=it.id, section_id=it_a.id))
        db.session.add(StaffDepartmentAssignment(staff_id=staff_cse.id, department_id=cse.id))
        db.session.add(StaffSectionAssignment(staff_id=staff_cse.id, department_id=cse.id, section_id=cse_a.id))
        db.session.commit()
        it_id, it_a_id, cse_id, cse_a_id = it.id, it_a.id, cse.id, cse_a.id

    # Test 7: Student registers and submits joining request
    reg_page = client.get("/register")
    tok = extract_csrf(reg_page.get_data(as_text=True))
    reg_resp = client.post(
        "/register",
        data={
            "csrf_token": tok,
            "name": "Priya IT",
            "email": "priya@college.edu",
            "register_number": "22IT001",
            "department_id": str(it_id),
            "section_id": str(it_a_id),
            "year_of_study": "3",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=False,
    )
    assert reg_resp.status_code == 302

    # Test 8: Pending student can log in to check status, CANNOT access Student Dashboard
    login_resp = login_as(client, "priya@college.edu", "Password123")
    assert login_resp.status_code == 302
    assert "/student/join-status" in login_resp.headers["Location"]

    status_page = client.get("/student/join-status")
    assert status_page.status_code == 200
    assert b"Your request to join the department and section is waiting for staff approval." in status_page.data
    assert client.get("/student/").status_code == 403
    logout(client)

    with app.app_context():
        req_id = StudentJoinRequest.query.first().id

    # Test 10 & 15: Unauthorized staff (CSE staff) cannot approve IT request or create HOD/Admin accounts
    login_as(client, "staff.cse@college.edu", "Password123")
    stf_cse_tok = extract_csrf(client.get("/staff/join-requests").get_data(as_text=True))
    assert (
        client.post(
            f"/staff/join-requests/{req_id}/approve",
            data={"csrf_token": stf_cse_tok},
        ).status_code
        == 403
    )
    assert client.get("/admin/hods").status_code == 403
    assert client.post("/admin/hods", data={"csrf_token": stf_cse_tok}).status_code == 403
    logout(client)

    # Test 9 & 11: Authorized IT staff rejects first with reason -> email sent -> student sees rejection & resubmits
    login_as(client, "staff.it@college.edu", "Password123")
    jr_page = client.get("/staff/join-requests")
    assert b"22IT001" in jr_page.data
    stf_it_tok = extract_csrf(jr_page.get_data(as_text=True))

    with mail.record_messages() as outbox:
        rej_resp = client.post(
            f"/staff/join-requests/{req_id}/reject",
            data={"csrf_token": stf_it_tok, "reason": "Verify register number prefix."},
            follow_redirects=True,
        )
        assert rej_resp.status_code == 200
        assert len(outbox) == 1
        assert "REJECTED" in outbox[0].body
        assert "Verify register number prefix" in outbox[0].body
    logout(client)

    # Rejected student stays inactive, cannot open /student/, can resubmit
    login_as(client, "priya@college.edu", "Password123")
    assert client.get("/student/").status_code == 403
    status_html = client.get("/student/join-status").get_data(as_text=True)
    assert "Verify register number prefix" in status_html
    resub_tok = extract_csrf(status_html)
    resub_resp = client.post(
        "/student/join-request/resubmit",
        data={
            "csrf_token": resub_tok,
            "register_number": "22IT001-R",
            "department_id": str(it_id),
            "section_id": str(it_a_id),
            "year_of_study": "3",
        },
        follow_redirects=True,
    )
    assert resub_resp.status_code == 200
    assert b"waiting for staff approval" in resub_resp.data
    logout(client)

    with app.app_context():
        new_req = StudentJoinRequest.query.order_by(StudentJoinRequest.id.desc()).first()
        assert new_req.status == "pending"
        new_req_id = new_req.id

    # Authorized IT staff approves -> email sent -> second staff trying same request cannot approve again
    login_as(client, "staff.it@college.edu", "Password123")
    stf_tok1 = extract_csrf(client.get("/staff/join-requests").get_data(as_text=True))
    with mail.record_messages() as outbox:
        app_resp = client.post(
            f"/staff/join-requests/{new_req_id}/approve",
            data={"csrf_token": stf_tok1},
            follow_redirects=True,
        )
        assert app_resp.status_code == 200
        assert len(outbox) == 1
        assert "APPROVED" in outbox[0].body
    logout(client)

    # Second staff attempting simultaneous/duplicate approval gets warning & no second log
    login_as(client, "staff.it2@college.edu", "Password123")
    stf_tok2 = extract_csrf(client.get("/staff/join-requests").get_data(as_text=True))
    dup_app = client.post(
        f"/staff/join-requests/{new_req_id}/approve",
        data={"csrf_token": stf_tok2},
        follow_redirects=True,
    )
    assert b"already been processed" in dup_app.data
    logout(client)

    with app.app_context():
        stu = User.query.filter_by(email="priya@college.edu").first()
        assert stu.is_active is True
        assert stu.approval_status == "approved"
        assert stu.department_id == it_id
        assert stu.section_id == it_a_id
        assert StudentApprovalLog.query.filter_by(join_request_id=new_req_id).count() == 1

    # Test 12: Approved student can now access Student Dashboard
    login_as(client, "priya@college.edu", "Password123")
    assert client.get("/student/").status_code == 200


def test_hod_department_isolation_and_safe_deletion_and_pdf_submission(app, client):
    with app.app_context():
        it = Department(name="Information Technology", code="IT", is_active=True)
        cse = Department(name="Computer Science", code="CSE", is_active=True)
        db.session.add_all([it, cse])
        db.session.flush()
        it_a = Section(department_id=it.id, name="IT-A", is_active=True)
        cse_a = Section(department_id=cse.id, name="CSE-A", is_active=True)
        db.session.add_all([it_a, cse_a])
        db.session.flush()

        admin = create_user("Admin", "adm@college.edu", "Password123", "admin")
        hod_it = create_user("HOD IT", "hodit@college.edu", "Password123", "hod", department_id=it.id)
        stf_it = create_user("Staff IT", "stfit@college.edu", "Password123", "staff")
        stf_cse = create_user("Staff CSE", "stfcse@college.edu", "Password123", "staff")
        stu_it = create_user("Student IT", "stuit@college.edu", "Password123", "student", department_id=it.id, section_id=it_a.id)
        stu_cse = create_user("Student CSE", "stucse@college.edu", "Password123", "student", department_id=cse.id, section_id=cse_a.id)

        db.session.add(StaffDepartmentAssignment(staff_id=stf_it.id, department_id=it.id))
        db.session.add(StaffSectionAssignment(staff_id=stf_it.id, department_id=it.id, section_id=it_a.id))
        db.session.add(StaffDepartmentAssignment(staff_id=stf_cse.id, department_id=cse.id))
        db.session.add(StaffSectionAssignment(staff_id=stf_cse.id, department_id=cse.id, section_id=cse_a.id))

        a_it = Assignment(
            title="IT Cloud Assignment",
            description="Deploy microservice",
            department_id=it.id,
            section_id=it_a.id,
            deadline=utcnow() + timedelta(days=2),
            created_by_id=stf_it.id,
        )
        a_cse = Assignment(
            title="CSE Kernel Assignment",
            description="Write scheduler",
            department_id=cse.id,
            section_id=cse_a.id,
            deadline=utcnow() + timedelta(days=2),
            created_by_id=stf_cse.id,
        )
        db.session.add_all([a_it, a_cse])
        db.session.flush()
        db.session.add(AssignmentRecipient(assignment_id=a_it.id, student_id=stu_it.id))
        db.session.add(Submission(assignment_id=a_it.id, student_id=stu_it.id, status="pending"))
        db.session.add(AssignmentRecipient(assignment_id=a_cse.id, student_id=stu_cse.id))
        db.session.add(Submission(assignment_id=a_cse.id, student_id=stu_cse.id, status="pending"))
        db.session.commit()
        it_id, cse_id, a_it_id, a_cse_id, stu_it_id = it.id, cse.id, a_it.id, a_cse.id, stu_it.id

    # Student submits a PDF document
    login_as(client, "stuit@college.edu", "Password123")
    det = client.get(f"/student/assignments/{a_it_id}")
    tok = extract_csrf(det.get_data(as_text=True))
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    sub_resp = client.post(
        f"/student/assignments/{a_it_id}/submit",
        data={
            "csrf_token": tok,
            "submission_text": "Attached PDF lab report.",
            "pdf_file": (BytesIO(pdf_bytes), "report.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert sub_resp.status_code == 200
    assert b"report.pdf" in sub_resp.data
    pdf_dl = client.get(f"/student/assignments/{a_it_id}/pdf")
    assert pdf_dl.status_code == 200
    assert pdf_dl.data.startswith(b"%PDF-")
    logout(client)

    # Test 13: HOD sees ONLY their own department (IT), never CSE
    login_as(client, "hodit@college.edu", "Password123")
    hod_dash = client.get("/hod/")
    assert hod_dash.status_code == 200
    assert b"Staff IT" in hod_dash.data
    assert b"Student IT" in hod_dash.data
    assert b"Staff CSE" not in hod_dash.data
    assert b"Student CSE" not in hod_dash.data

    hod_assigns = client.get("/hod/assignments")
    assert b"IT Cloud Assignment" in hod_assigns.data
    assert b"CSE Kernel Assignment" not in hod_assigns.data

    assert client.get(f"/hod/assignments/{a_it_id}").status_code == 200
    assert client.get(f"/hod/assignments/{a_cse_id}").status_code == 403
    assert client.get(f"/hod/assignments/{a_it_id}/submissions/{stu_it_id}/pdf").status_code == 200
    logout(client)

    # Test 16: Department deletion cannot destroy historical assignment data
    login_as(client, "adm@college.edu", "Password123")
    adm_tok = extract_csrf(client.get("/admin/departments").get_data(as_text=True))
    del_resp = client.post(
        f"/admin/departments/{it_id}/delete",
        data={"csrf_token": adm_tok},
        follow_redirects=True,
    )
    assert del_resp.status_code == 200
    assert b"Cannot delete department" in del_resp.data
    with app.app_context():
        assert db.session.get(Department, it_id) is not None
        assert db.session.get(Assignment, a_it_id) is not None


def test_admin_edits_password_resets_allocations_and_safe_section_deletion(app, client):
    with app.app_context():
        create_user("Admin", "adm2@college.edu", "Password123", "admin")
        it = Department(name="Information Technology", code="IT", is_active=True)
        cse = Department(name="Computer Science", code="CSE", is_active=True)
        empty_dept = Department(name="Civil Engineering", code="CIVIL", is_active=True)
        db.session.add_all([it, cse, empty_dept])
        db.session.flush()
        it_a = Section(department_id=it.id, name="IT-A", is_active=True)
        empty_sec = Section(department_id=it.id, name="IT-EMPTY", is_active=True)
        cse_a = Section(department_id=cse.id, name="CSE-A", is_active=True)
        db.session.add_all([it_a, empty_sec, cse_a])
        db.session.flush()
        hod = create_user("HOD One", "hodone@college.edu", "Password123", "hod", department_id=it.id)
        stf = create_user("Staff One", "stfone@college.edu", "Password123", "staff")
        stu_it = create_user("Stu IT", "stuit2@college.edu", "Password123", "student", department_id=it.id, section_id=it_a.id)
        stu_cse = create_user("Stu CSE", "stucse2@college.edu", "Password123", "student", department_id=cse.id, section_id=cse_a.id)
        db.session.add(StaffDepartmentAssignment(staff_id=stf.id, department_id=it.id))
        db.session.add(StaffSectionAssignment(staff_id=stf.id, department_id=it.id, section_id=it_a.id))
        db.session.commit()
        it_id, cse_id, empty_dept_id = it.id, cse.id, empty_dept.id
        it_a_id, empty_sec_id, cse_a_id = it_a.id, empty_sec.id, cse_a.id
        hod_id, stf_id, stu_cse_id = hod.id, stf.id, stu_cse.id

    login_as(client, "adm2@college.edu", "Password123")
    tok = extract_csrf(client.get("/admin/hods").get_data(as_text=True))

    # Edit HOD department & reset password
    client.post(
        f"/admin/hods/{hod_id}/edit",
        data={"csrf_token": tok, "name": "HOD Moved", "email": "hodone@college.edu", "department_id": str(cse_id)},
    )
    client.post(
        f"/admin/hods/{hod_id}/reset-password",
        data={"csrf_token": tok, "new_password": "NewHodPass99", "confirm_password": "NewHodPass99"},
    )
    with app.app_context():
        h = db.session.get(User, hod_id)
        assert h.department_id == cse_id
        assert h.check_password("NewHodPass99")

    # Edit staff allocations & reset password & remove section/department
    client.post(
        f"/admin/staff/{stf_id}/edit",
        data={
            "csrf_token": tok,
            "name": "Staff One Edited",
            "email": "stfone@college.edu",
            "department_ids": [str(it_id), str(cse_id)],
            "section_ids": [str(it_a_id), str(cse_a_id)],
        },
    )
    client.post(
        f"/admin/staff/{stf_id}/reset-password",
        data={"csrf_token": tok, "new_password": "NewStaffPass99", "confirm_password": "NewStaffPass99"},
    )
    client.post(f"/admin/staff/{stf_id}/remove-section/{cse_a_id}", data={"csrf_token": tok})
    client.post(f"/admin/staff/{stf_id}/remove-department/{cse_id}", data={"csrf_token": tok})
    with app.app_context():
        s = db.session.get(User, stf_id)
        assert s.check_password("NewStaffPass99")
        assert s.assigned_department_ids == {it_id}
        assert s.assigned_section_ids == {it_a_id}

    # Safe section deletion: occupied IT-A blocked, empty IT-EMPTY succeeds
    client.post(f"/admin/sections/{it_a_id}/delete", data={"csrf_token": tok})
    client.post(f"/admin/sections/{empty_sec_id}/delete", data={"csrf_token": tok})
    # Safe department deletion: empty CIVIL succeeds
    client.post(f"/admin/departments/{empty_dept_id}/delete", data={"csrf_token": tok})
    with app.app_context():
        assert db.session.get(Section, it_a_id) is not None
        assert db.session.get(Section, empty_sec_id) is None
        assert db.session.get(Department, empty_dept_id) is None
    logout(client)

    # Staff allocated only to IT-A cannot create assignment for CSE-A student
    login_as(client, "stfone@college.edu", "NewStaffPass99")
    stf_tok = extract_csrf(client.get("/staff/assignments/create").get_data(as_text=True))
    future_dt = (utcnow() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    bad_assign = client.post(
        "/staff/assignments/create",
        data={
            "csrf_token": stf_tok,
            "title": "Cross Dept Task",
            "subject": "CS101",
            "description": "Unauthorized cross section student",
            "priority": "medium",
            "deadline": future_dt,
            "recipient_ids": [str(stu_cse_id)],
        },
    )
    assert bad_assign.status_code == 400

