from urllib.parse import urlparse
from flask import flash, jsonify, redirect, render_template, request, session, url_for
from app.auth import auth_bp
from app.auth.decorators import get_current_user, login_required
from app.auth.forms import ChangePasswordForm, LoginForm, ProfileForm, RegisterForm
from app.extensions import db
from app.models import Department, Section, StudentJoinRequest, User


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


def _dashboard_url_for_user(user: User) -> str:
    if user.role == "admin":
        return url_for("admin.dashboard")
    if user.role == "hod":
        return url_for("hod.dashboard")
    if user.role == "staff":
        return url_for("staff.dashboard")
    if user.role == "student":
        if user.can_access_portal:
            return url_for("student.dashboard")
        return url_for("student.join_status")
    return url_for("auth.login")


def populate_dept_section_choices(form) -> tuple[list[Department], list[Section]]:
    departments = (
        Department.query.filter_by(is_active=True)
        .order_by(Department.name.asc())
        .all()
    )
    sections = (
        Section.query.join(Department, Department.id == Section.department_id)
        .filter(Section.is_active.is_(True), Department.is_active.is_(True))
        .order_by(Department.code.asc(), Section.name.asc())
        .all()
    )
    form.department_id.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]
    form.section_id.choices = [
        (s.id, f"{s.name} ({s.department.code})") for s in sections
    ]
    return departments, sections


@auth_bp.route("/")
def index():
    user = get_current_user()
    if user:
        return redirect(_dashboard_url_for_user(user))
    return redirect(url_for("auth.login"))


@auth_bp.route("/api/departments/<int:department_id>/sections")
def department_sections_api(department_id: int):
    dept = Department.query.filter_by(id=department_id, is_active=True).first()
    if not dept:
        return jsonify({"sections": []}), 404
    sections = (
        Section.query.filter_by(department_id=dept.id, is_active=True)
        .order_by(Section.name.asc())
        .all()
    )
    return jsonify(
        {"sections": [{"id": s.id, "name": s.name} for s in sections]}
    )


ALLOWED_LOGIN_ROLES = ("student", "staff_hod")


def _next_url_matches_role(next_url: str | None, role: str) -> bool:
    if not _is_safe_next_url(next_url):
        return False
    role_prefixes = {
        "student": "/student",
        "staff": "/staff",
        "hod": "/hod",
        "admin": "/admin",
    }
    for r, prefix in role_prefixes.items():
        if next_url.startswith(prefix) and r != role:
            return False
    return True


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    current = get_current_user()
    if current:
        return redirect(_dashboard_url_for_user(current))

    form = LoginForm()
    raw_role = (
        request.form.get("selected_role")
        or request.args.get("role")
        or form.selected_role.data
        or ""
    ).strip().lower()

    if request.method == "GET":
        selected_role = raw_role if raw_role in ALLOWED_LOGIN_ROLES else "student"
        form.selected_role.data = selected_role
        return render_template("login.html", form=form, selected_role=selected_role)

    # POST handling: allow empty selected_role for direct API/test posts,
    # reject spoofed role values outside ALLOWED_LOGIN_ROLES.
    if raw_role and raw_role not in ALLOWED_LOGIN_ROLES:
        flash("Invalid login role selected.", "danger")
        return render_template("login.html", form=form, selected_role="student"), 403

    selected_role = raw_role
    ui_role = selected_role if selected_role in ALLOWED_LOGIN_ROLES else "student"

    if not form.validate_on_submit():
        return render_template(
            "login.html", form=form, selected_role=ui_role
        ), 400

    email = User.normalize_email(form.email.data)
    password = form.password.data or ""
    user = User.query.filter_by(email=email).first()

    if not user or not user.check_password(password):
        flash("Invalid email or password.", "danger")
        return render_template(
            "login.html", form=form, selected_role=ui_role
        ), 401

    if not user.can_access_portal and not user.can_view_join_status:
        flash("Your account is deactivated. Please contact your HOD/administrator.", "danger")
        return render_template(
            "login.html", form=form, selected_role=ui_role
        ), 403

    # Enforce role option matching for non-admin accounts:
    # - Student option -> student only
    # - Staff / HOD option -> staff or hod
    # - Admin -> allowed via either option, always routed to Admin dashboard
    if user.role != "admin":
        if selected_role == "student" and user.role != "student":
            flash(
                "This account belongs to Staff / HOD. Please select 'Staff / HOD'.",
                "danger",
            )
            return render_template(
                "login.html", form=form, selected_role=ui_role
            ), 403
        if selected_role == "staff_hod" and user.role not in ("staff", "hod"):
            flash(
                "This account belongs to a Student. Please select 'Student'.",
                "danger",
            )
            return render_template(
                "login.html", form=form, selected_role=ui_role
            ), 403

    session.clear()
    session["user_id"] = user.id
    session["role"] = user.role

    if user.can_view_join_status:
        if user.approval_status == "pending":
            flash(
                "Your request to join the department and section is waiting for staff approval.",
                "info",
            )
        else:
            flash("Your joining request was rejected. Review the reason below.", "warning")
        return redirect(url_for("student.join_status"))

    flash(f"Welcome back, {user.name}!", "success")
    next_url = request.args.get("next") or request.form.get("next")
    if _next_url_matches_role(next_url, user.role):
        return redirect(next_url)
    return redirect(_dashboard_url_for_user(user))


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    current = get_current_user()
    if current:
        return redirect(_dashboard_url_for_user(current))

    form = RegisterForm()
    departments, sections = populate_dept_section_choices(form)

    if request.method == "POST":
        if not departments or not sections:
            flash(
                "Registration is temporarily unavailable until departments and sections are configured by Admin.",
                "warning",
            )
            return render_template(
                "register.html", form=form, departments=departments, sections=sections
            ), 400

        if form.validate_on_submit():
            email = User.normalize_email(form.email.data)
            if User.query.filter_by(email=email).first():
                form.email.errors.append("An account with this email is already registered.")
                flash("Email is already registered.", "warning")
                return render_template(
                    "register.html", form=form, departments=departments, sections=sections
                ), 400

            dept = Department.query.filter_by(
                id=form.department_id.data, is_active=True
            ).first()
            section = Section.query.filter_by(
                id=form.section_id.data, is_active=True
            ).first()
            if not dept:
                form.department_id.errors.append("Selected department is invalid or inactive.")
                return render_template(
                    "register.html", form=form, departments=departments, sections=sections
                ), 400
            if not section or section.department_id != dept.id:
                form.section_id.errors.append(
                    "Selected section does not belong to the chosen department."
                )
                return render_template(
                    "register.html", form=form, departments=departments, sections=sections
                ), 400

            reg_no = (form.register_number.data or "").strip()
            year = int(form.year_of_study.data)

            # Public registration always creates pending student accounts only.
            user = User(
                name=(form.name.data or "").strip(),
                email=email,
                role="student",
                student_identifier=reg_no,
                department=dept.code,
                department_id=None,
                section_id=None,
                year_of_study=year,
                approval_status="pending",
                is_suspended=False,
                is_active=False,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.flush()

            join_req = StudentJoinRequest(
                student_id=user.id,
                department_id=dept.id,
                section_id=section.id,
                register_number=reg_no,
                year_of_study=year,
                status="pending",
            )
            db.session.add(join_req)
            db.session.commit()

            flash(
                "Registration received! Your request to join the department and section is waiting for staff approval.",
                "success",
            )
            return redirect(url_for("auth.login"))

        return render_template(
            "register.html", form=form, departments=departments, sections=sections
        ), 400

    return render_template(
        "register.html", form=form, departments=departments, sections=sections
    )


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    profile_form = ProfileForm(obj=user)
    password_form = ChangePasswordForm()

    if "save_profile" in request.form and profile_form.validate_on_submit():
        user.name = (profile_form.name.data or "").strip()
        # Department / section / role governance stays managed by Admin & Staff approvals.
        if user.role == "student" and profile_form.student_identifier.data is not None:
            user.student_identifier = (profile_form.student_identifier.data or "").strip() or None
        if user.department_id is None and profile_form.department.data is not None:
            user.department = (profile_form.department.data or "").strip() or None
        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    if "change_password" in request.form and password_form.validate_on_submit():
        if not user.check_password(password_form.current_password.data):
            password_form.current_password.errors.append("Current password is incorrect.")
            flash("Current password is incorrect.", "danger")
            return render_template(
                "auth/profile.html",
                profile_form=profile_form,
                password_form=password_form,
            ), 400
        user.set_password(password_form.new_password.data)
        db.session.commit()
        flash("Password updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    return render_template(
        "auth/profile.html",
        profile_form=profile_form,
        password_form=password_form,
    )
