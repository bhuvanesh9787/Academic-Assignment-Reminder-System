import re
import pytest
from app import create_app
from app.extensions import db
from app.models import Department, Section, User


@pytest.fixture
def app(tmp_path):
    application = create_app("testing")
    application.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not match:
        match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
    assert match, "CSRF token not found in response HTML"
    return match.group(1)


def create_user(
    name: str,
    email: str,
    password: str,
    role: str,
    is_active: bool = True,
    department_id: int | None = None,
    section_id: int | None = None,
    approval_status: str = "approved",
) -> User:
    user = User(
        name=name,
        email=User.normalize_email(email),
        role=role,
        is_active=is_active,
        department_id=department_id,
        section_id=section_id,
        approval_status=approval_status,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def create_department_and_section(
    dept_name: str = "Information Technology",
    dept_code: str = "IT",
    section_name: str = "IT-A",
) -> tuple[Department, Section]:
    dept = Department.query.filter_by(code=dept_code).first()
    if not dept:
        dept = Department(name=dept_name, code=dept_code, is_active=True)
        db.session.add(dept)
        db.session.flush()
    sec = Section.query.filter_by(department_id=dept.id, name=section_name).first()
    if not sec:
        sec = Section(department_id=dept.id, name=section_name, is_active=True)
        db.session.add(sec)
        db.session.flush()
    db.session.commit()
    return dept, sec
