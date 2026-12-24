from datetime import timedelta
from app.extensions import db
from app.models import (
    Assignment,
    AssignmentRecipient,
    Department,
    Section,
    StudentJoinRequest,
    Submission,
    User,
    utcnow,
)
from tests.conftest import create_user, extract_csrf


def login_with_role(client, email: str, password: str, selected_role: str = ""):
    page = client.get("/login")
    tok = extract_csrf(page.get_data(as_text=True))
    data = {"csrf_token": tok, "email": email, "password": password}
    if selected_role:
        data["selected_role"] = selected_role
    return client.post("/login", data=data, follow_redirects=False)


def logout(client):
    tok = extract_csrf(client.get("/profile").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": tok})


def test_unified_login_has_two_roles_only_and_hidden_admin_login_works(app, client):
    with app.app_context():
        it = Department(name="Information Technology", code="IT", is_active=True)
        db.session.add(it)
        db.session.flush()
        it_a = Section(department_id=it.id, name="IT-A", is_active=True)
        db.session.add(it_a)
        db.session.flush()

        create_user("Stu User", "stu.login@college.edu", "Password123", "student", department_id=it.id, section_id=it_a.id)
        create_user("Staff User", "stf.login@college.edu", "Password123", "staff")
        create_user("HOD User", "hod.login@college.edu", "Password123", "hod", department_id=it.id)
        create_user("Hidden Admin", "admin.login@college.edu", "Password123", "admin")

    # 1. Unified centered login form shows only Student and Staff / HOD; no landing split-screen or Admin option
    login_html = client.get("/login").get_data(as_text=True)
    assert "Welcome Back" in login_html
    assert "Academic Reminder" in login_html
    assert 'value="student"' in login_html
    assert 'value="staff_hod"' in login_html
    assert "Staff / HOD" in login_html
    assert "Streamlined Assignments" not in login_html
    assert "Choose Your Portal" not in login_html
    assert 'value="admin"' not in login_html
    assert "Admin Portal" not in login_html

    # ?role=admin must not expose or select an Admin role
    admin_q = client.get("/login?role=admin").get_data(as_text=True)
    assert 'id="roleOptionStudent"' in admin_q
    assert 'value="admin"' not in admin_q

    # 2. Student login works via Student option
    r_stu = login_with_role(client, "stu.login@college.edu", "Password123", "student")
    assert r_stu.status_code == 302
    assert r_stu.headers["Location"].endswith("/student/")
    logout(client)

    # 3. Staff login works via Staff / HOD option
    r_stf = login_with_role(client, "stf.login@college.edu", "Password123", "staff_hod")
    assert r_stf.status_code == 302
    assert r_stf.headers["Location"].endswith("/staff/")
    logout(client)

    # 4. HOD login works via Staff / HOD option
    r_hod = login_with_role(client, "hod.login@college.edu", "Password123", "staff_hod")
    assert r_hod.status_code == 302
    assert r_hod.headers["Location"].endswith("/hod/")
    logout(client)

    # 5. Unauthorized / mismatched role selections are rejected
    r_stu_as_staff = login_with_role(client, "stu.login@college.edu", "Password123", "staff_hod")
    assert r_stu_as_staff.status_code == 403
    assert client.get("/staff/").status_code == 302  # Still unauthenticated

    r_stf_as_stu = login_with_role(client, "stf.login@college.edu", "Password123", "student")
    assert r_stf_as_stu.status_code == 403

    r_hod_as_stu = login_with_role(client, "hod.login@college.edu", "Password123", "student")
    assert r_hod_as_stu.status_code == 403

    # Spoofed selected_role=admin is rejected
    r_spoof = login_with_role(client, "admin.login@college.edu", "Password123", "admin")
    assert r_spoof.status_code == 403

    # 6. Incorrect credentials rejected
    r_bad = login_with_role(client, "admin.login@college.edu", "WrongPass99", "student")
    assert r_bad.status_code == 401

    # 7. Admin can log in transparently through either Student or Staff / HOD option
    for role_choice in ("student", "staff_hod"):
        r_adm = login_with_role(client, "admin.login@college.edu", "Password123", role_choice)
        assert r_adm.status_code == 302
        assert r_adm.headers["Location"].endswith("/admin/")
        assert client.get("/admin/").status_code == 200
        logout(client)


def test_admin_student_management_kpis_filters_pagination_details_and_permissions(app, client):
    with app.app_context():
        it = Department(name="Information Technology", code="IT", is_active=True)
        cse = Department(name="Computer Science", code="CSE", is_active=True)
        db.session.add_all([it, cse])
        db.session.flush()
        it_a = Section(department_id=it.id, name="IT-A", is_active=True)
        it_b = Section(department_id=it.id, name="IT-B", is_active=True)
        cse_a = Section(department_id=cse.id, name="CSE-A", is_active=True)
        db.session.add_all([it_a, it_b, cse_a])
        db.session.flush()

        create_user("Admin", "adm.sm@college.edu", "Password123", "admin")
        hod_it = create_user("HOD IT", "hod.sm@college.edu", "Password123", "hod", department_id=it.id)
        stf = create_user("Staff SM", "stf.sm@college.edu", "Password123", "staff")

        # Create 13 active IT-A students + 1 active CSE-A student + 1 pending IT-B + 1 suspended inactive IT-A
        active_it_students = []
        for idx in range(1, 14):
            u = create_user(
                f"IT Student {idx:02d}",
                f"itstu{idx:02d}@college.edu",
                "Password123",
                "student",
                is_active=True,
                department_id=it.id,
                section_id=it_a.id,
            )
            u.student_identifier = f"22IT{idx:03d}"
            active_it_students.append(u)

        cse_stu = create_user(
            "Riya Sharma",
            "riya.sharma@college.edu",
            "Password123",
            "student",
            is_active=True,
            department_id=cse.id,
            section_id=cse_a.id,
        )
        cse_stu.student_identifier = "22CS010"

        pending_stu = create_user(
            "Kiran Pending",
            "kiran.pending@college.edu",
            "Password123",
            "student",
            is_active=False,
            approval_status="pending",
        )
        pending_req = StudentJoinRequest(
            student_id=pending_stu.id,
            department_id=it.id,
            section_id=it_b.id,
            register_number="22IT099",
            year_of_study=2,
            status="pending",
        )
        db.session.add(pending_req)

        inactive_stu = create_user(
            "Inactive Suspended",
            "suspended@college.edu",
            "Password123",
            "student",
            is_active=False,
            department_id=it.id,
            section_id=it_a.id,
        )
        inactive_stu.is_suspended = True

        # Assignments for Riya Sharma (1 reviewed, 1 pending, 1 overdue)
        a_rev = Assignment(
            title="AI Essay",
            description="Write essay",
            department_id=cse.id,
            section_id=cse_a.id,
            deadline=utcnow() + timedelta(days=3),
            created_by_id=stf.id,
        )
        a_pend = Assignment(
            title="OS Lab",
            description="Implement threads",
            department_id=cse.id,
            section_id=cse_a.id,
            deadline=utcnow() + timedelta(days=5),
            created_by_id=stf.id,
        )
        a_over = Assignment(
            title="Old Quiz",
            description="Missed deadline",
            department_id=cse.id,
            section_id=cse_a.id,
            deadline=utcnow() - timedelta(days=2),
            created_by_id=stf.id,
        )
        db.session.add_all([a_rev, a_pend, a_over])
        db.session.flush()
        for a, st, fb in [
            (a_rev, "reviewed", "Great analysis"),
            (a_pend, "pending", None),
            (a_over, "pending", None),
        ]:
            db.session.add(AssignmentRecipient(assignment_id=a.id, student_id=cse_stu.id))
            db.session.add(
                Submission(
                    assignment_id=a.id,
                    student_id=cse_stu.id,
                    status=st,
                    submitted_at=(utcnow() if st == "reviewed" else None),
                    feedback=fb,
                )
            )
        db.session.commit()

        it_id, cse_id = it.id, cse.id
        it_a_id, cse_a_id = it_a.id, cse_a.id
        riya_id = cse_stu.id
        hod_id = hod_it.id

    # Non-admin roles cannot access Admin Student Management
    for email in ("stu.login@college.edu",):
        pass
    login_with_role(client, "riya.sharma@college.edu", "Password123", "student")
    assert client.get("/admin/students").status_code == 403
    assert client.get(f"/admin/students/{riya_id}").status_code == 403
    assert client.get("/admin/join-requests").status_code == 403
    logout(client)

    login_with_role(client, "stf.sm@college.edu", "Password123", "staff_hod")
    assert client.get("/admin/students").status_code == 403
    logout(client)

    login_with_role(client, "hod.sm@college.edu", "Password123", "staff_hod")
    assert client.get("/admin/students").status_code == 403
    logout(client)

    # Admin login & check Admin Dashboard Total Students link + Sidebar item
    login_with_role(client, "adm.sm@college.edu", "Password123", "student")
    dash_html = client.get("/admin/").get_data(as_text=True)
    assert 'href="/admin/students"' in dash_html
    assert "Student Management" in dash_html
    assert "View Students" in dash_html
    assert ">16<" in dash_html  # Total students: 13 + 1 + 1 + 1 = 16

    # Check Student Management page KPIs & pagination (16 students -> 2 pages at 12/page)
    sm_p1 = client.get("/admin/students")
    assert sm_p1.status_code == 200
    sm_html = sm_p1.get_data(as_text=True)
    assert "16 matching student(s)" in sm_html
    assert "Kiran Pending" in sm_html  # Appears in directory and pending join requests
    assert "22IT099" in sm_html

    sm_p2 = client.get("/admin/students?page=2")
    assert sm_p2.status_code == 200
    assert "IT Student 01" in sm_p2.get_data(as_text=True)

    # Search by name and by email
    by_name = client.get("/admin/students?q=Riya+Sharma").get_data(as_text=True)
    assert "Riya Sharma" in by_name
    assert "1 matching student(s)" in by_name

    by_email = client.get("/admin/students?q=riya.sharma%40college.edu").get_data(as_text=True)
    assert "Riya Sharma" in by_email
    assert "1 matching student(s)" in by_email

    # Department filter + incompatible section reset + combined filters
    dept_cse = client.get(f"/admin/students?department_id={cse_id}").get_data(as_text=True)
    assert "Riya Sharma" in dept_cse
    assert "1 matching student(s)" in dept_cse

    # Passing IT-A section_id with CSE department_id clears incompatible section cleanly
    dept_mismatch = client.get(
        f"/admin/students?department_id={cse_id}&section_id={it_a_id}"
    ).get_data(as_text=True)
    assert "Riya Sharma" in dept_mismatch

    # Status filters
    assert "14 matching student(s)" in client.get("/admin/students?status=active").get_data(as_text=True)
    assert "2 matching student(s)" in client.get("/admin/students?status=inactive").get_data(as_text=True)
    assert "1 matching student(s)" in client.get("/admin/students?status=pending").get_data(as_text=True)

    # Combined filters: IT + IT-A + active -> 13 students
    combo = client.get(
        f"/admin/students?department_id={it_id}&section_id={it_a_id}&status=active"
    ).get_data(as_text=True)
    assert "13 matching student(s)" in combo

    # Student Details page shows real academic stats and assignment rows
    detail_resp = client.get(f"/admin/students/{riya_id}?status=active")
    assert detail_resp.status_code == 200
    detail_html = detail_resp.get_data(as_text=True)
    assert "Riya Sharma" in detail_html
    assert "AI Essay" in detail_html
    assert "OS Lab" in detail_html
    assert "Old Quiz" in detail_html
    assert "Great analysis" in detail_html
    assert "1 / 3 (33%)" in detail_html

    # Non-student user ID returns 404 on student_detail
    assert client.get(f"/admin/students/{hod_id}").status_code == 404

    # Admin Join Requests page
    jr_resp = client.get("/admin/join-requests")
    assert jr_resp.status_code == 200
    assert "Kiran Pending" in jr_resp.get_data(as_text=True)

    # Admin sections API returns sections for department
    api_resp = client.get(f"/admin/api/departments/{it_id}/sections")
    assert api_resp.status_code == 200
    sec_names = [s["name"] for s in api_resp.get_json()["sections"]]
    assert set(sec_names) == {"IT-A", "IT-B"}
