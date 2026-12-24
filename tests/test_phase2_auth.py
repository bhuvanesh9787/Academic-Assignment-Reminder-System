from app.extensions import db
from app.models import StudentJoinRequest, User
from tests.conftest import create_department_and_section, create_user, extract_csrf


def login_as(client, email: str, password: str):
    page = client.get("/login")
    token = extract_csrf(page.get_data(as_text=True))
    return client.post(
        "/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=False,
    )


def test_student_registration_hashes_password_and_forces_student_role(app, client):
    with app.app_context():
        dept, sec = create_department_and_section("Computer Science", "CSE", "CSE-A")
        dept_id, sec_id = dept.id, sec.id

    resp = client.get("/register")
    assert resp.status_code == 200
    token = extract_csrf(resp.get_data(as_text=True))

    post_resp = client.post(
        "/register",
        data={
            "csrf_token": token,
            "name": "Alice Student",
            "email": "  Alice.Student@College.EDU ",
            "register_number": "CS2026-01",
            "department_id": str(dept_id),
            "section_id": str(sec_id),
            "year_of_study": "2",
            "password": "Password123",
            "confirm_password": "Password123",
            "role": "admin",  # Attempted privilege escalation
        },
        follow_redirects=False,
    )
    assert post_resp.status_code == 302

    with app.app_context():
        user = User.query.filter_by(email="alice.student@college.edu").first()
        assert user is not None
        assert user.role == "student"
        assert user.password_hash != "Password123"
        assert user.check_password("Password123")
        assert user.is_active is False
        assert user.approval_status == "pending"
        req = StudentJoinRequest.query.filter_by(student_id=user.id).first()
        assert req is not None
        assert req.status == "pending"
        assert req.department_id == dept_id
        assert req.section_id == sec_id


def test_registration_rejects_duplicate_email_case_insensitively(app, client):
    with app.app_context():
        dept, sec = create_department_and_section("Information Technology", "IT", "IT-A")
        dept_id, sec_id = dept.id, sec.id
        create_user("Existing", "bob@college.edu", "Password123", "student")

    token = extract_csrf(client.get("/register").get_data(as_text=True))
    resp = client.post(
        "/register",
        data={
            "csrf_token": token,
            "name": "Bob Two",
            "email": "BOB@college.edu",
            "register_number": "IT2026-02",
            "department_id": str(dept_id),
            "section_id": str(sec_id),
            "year_of_study": "1",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert resp.status_code == 400
    assert b"already registered" in resp.data


def test_inactive_user_cannot_login(app, client):
    with app.app_context():
        create_user("Inactive User", "inactive@college.edu", "Password123", "student", is_active=False)

    resp = login_as(client, "inactive@college.edu", "Password123")
    assert resp.status_code == 403
    assert b"deactivated" in resp.data


def test_csrf_is_enforced_on_post(client):
    resp = client.post("/login", data={"email": "x@y.com", "password": "Password123"})
    assert resp.status_code == 400


def test_role_based_access_control(app, client):
    with app.app_context():
        dept, _ = create_department_and_section("Information Technology", "IT", "IT-A")
        dept_id = dept.id
        create_user("Stu", "stu@college.edu", "Password123", "student")
        create_user("Staff", "staff@college.edu", "Password123", "staff")
        create_user("HOD", "hod@college.edu", "Password123", "hod", department_id=dept_id)
        create_user("Admin", "admin@college.edu", "Password123", "admin")

    # Unauthenticated redirects to login
    assert client.get("/student/").status_code == 302
    assert client.get("/staff/").status_code == 302
    assert client.get("/hod/").status_code == 302
    assert client.get("/admin/").status_code == 302

    # Student restrictions
    login_as(client, "stu@college.edu", "Password123")
    assert client.get("/student/").status_code == 200
    assert client.get("/staff/").status_code == 403
    assert client.get("/hod/").status_code == 403
    assert client.get("/admin/").status_code == 403

    token = extract_csrf(client.get("/student/").get_data(as_text=True))
    assert client.post("/logout", data={"csrf_token": token}).status_code == 302
    assert client.get("/student/").status_code == 302

    # Staff restrictions
    login_as(client, "staff@college.edu", "Password123")
    assert client.get("/staff/").status_code == 200
    assert client.get("/student/").status_code == 403
    assert client.get("/hod/").status_code == 403
    assert client.get("/admin/").status_code == 403

    token = extract_csrf(client.get("/staff/").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": token})

    # HOD restrictions (cannot access Admin or create users)
    login_as(client, "hod@college.edu", "Password123")
    assert client.get("/hod/").status_code == 200
    assert client.get("/student/").status_code == 403
    assert client.get("/staff/").status_code == 403
    assert client.get("/admin/").status_code == 403
    assert client.get("/admin/hods").status_code == 403
    assert client.get("/admin/staff").status_code == 403

    token = extract_csrf(client.get("/hod/").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": token})

    # Admin access and provisioning
    login_as(client, "admin@college.edu", "Password123")
    admin_page = client.get("/admin/staff")
    assert admin_page.status_code == 200
    admin_token = extract_csrf(admin_page.get_data(as_text=True))

    create_resp = client.post(
        "/admin/staff",
        data={
            "csrf_token": admin_token,
            "name": "New Staff",
            "email": "newstaff@college.edu",
            "password": "StaffPass123",
            "department_ids": [str(dept_id)],
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200

    with app.app_context():
        new_staff = User.query.filter_by(email="newstaff@college.edu").first()
        assert new_staff is not None
        assert new_staff.role == "staff"
        assert new_staff.check_password("StaffPass123")
        staff_id = new_staff.id

    client.post(f"/admin/staff/{staff_id}/toggle-active", data={"csrf_token": admin_token})
    with app.app_context():
        assert db.session.get(User, staff_id).is_active is False
