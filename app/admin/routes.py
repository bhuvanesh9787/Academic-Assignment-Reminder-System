from pathlib import Path
from flask import abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from sqlalchemy.orm import joinedload
from app.admin import admin_bp
from app.admin.forms import (
    CreateHODForm,
    CreateStaffForm,
    DepartmentForm,
    EditHODForm,
    EditStaffForm,
    ResetPasswordForm,
    SectionForm,
)
from app.auth.decorators import get_current_user, role_required
from app.extensions import db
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
from app.services.assignment_service import compute_effective_status


def _log_admin_action(
    actor_id: int | None,
    action: str,
    target_type: str,
    target_id: int | None,
    details: str,
) -> None:
    db.session.add(
        AdminAuditLog(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=(details or "")[:500],
        )
    )


def _department_blockers(dept_id: int) -> list[str]:
    blockers: list[str] = []
    sec_count = Section.query.filter_by(department_id=dept_id).count()
    if sec_count:
        blockers.append(f"{sec_count} section(s)")
    user_count = User.query.filter_by(department_id=dept_id).count()
    if user_count:
        blockers.append(f"{user_count} assigned user(s)")
    staff_alloc = StaffDepartmentAssignment.query.filter_by(department_id=dept_id).count()
    if staff_alloc:
        blockers.append(f"{staff_alloc} staff allocation(s)")
    assign_count = Assignment.query.filter_by(department_id=dept_id).count()
    if assign_count:
        blockers.append(f"{assign_count} assignment(s)")
    sub_count = (
        db.session.query(Submission)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(Assignment.department_id == dept_id)
        .count()
    )
    if sub_count:
        blockers.append(f"{sub_count} submission(s)")
    req_count = StudentJoinRequest.query.filter_by(department_id=dept_id).count()
    if req_count:
        blockers.append(f"{req_count} join request(s)")
    log_count = StudentApprovalLog.query.filter_by(department_id=dept_id).count()
    if log_count:
        blockers.append(f"{log_count} approval log(s)")
    return blockers


def _section_blockers(sec_id: int) -> list[str]:
    blockers: list[str] = []
    stu_count = User.query.filter_by(section_id=sec_id).count()
    if stu_count:
        blockers.append(f"{stu_count} student(s)")
    staff_alloc = StaffSectionAssignment.query.filter_by(section_id=sec_id).count()
    if staff_alloc:
        blockers.append(f"{staff_alloc} staff allocation(s)")
    assign_count = Assignment.query.filter_by(section_id=sec_id).count()
    if assign_count:
        blockers.append(f"{assign_count} assignment(s)")
    sub_count = (
        db.session.query(Submission)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(Assignment.section_id == sec_id)
        .count()
    )
    if sub_count:
        blockers.append(f"{sub_count} submission(s)")
    req_count = StudentJoinRequest.query.filter_by(section_id=sec_id).count()
    if req_count:
        blockers.append(f"{req_count} join request(s)")
    log_count = StudentApprovalLog.query.filter_by(section_id=sec_id).count()
    if log_count:
        blockers.append(f"{log_count} approval log(s)")
    return blockers


def _sync_staff_allocations(
    staff: User,
    department_ids: list[int],
    section_ids: list[int],
    actor_id: int | None,
) -> tuple[list[int], list[int]]:
    selected_sections = (
        Section.query.filter(Section.id.in_(section_ids)).all()
        if section_ids
        else []
    )
    valid_sec_ids = {s.id for s in selected_sections}
    implied_dept_ids = {s.department_id for s in selected_sections}

    selected_depts = (
        Department.query.filter(Department.id.in_(department_ids)).all()
        if department_ids
        else []
    )
    valid_dept_ids = {d.id for d in selected_depts} | implied_dept_ids

    StaffSectionAssignment.query.filter_by(staff_id=staff.id).delete(
        synchronize_session="fetch"
    )
    StaffDepartmentAssignment.query.filter_by(staff_id=staff.id).delete(
        synchronize_session="fetch"
    )
    db.session.flush()

    for dept_id in sorted(valid_dept_ids):
        db.session.add(
            StaffDepartmentAssignment(
                staff_id=staff.id,
                department_id=dept_id,
                assigned_by_id=actor_id,
            )
        )
    for sec in selected_sections:
        db.session.add(
            StaffSectionAssignment(
                staff_id=staff.id,
                department_id=sec.department_id,
                section_id=sec.id,
                assigned_by_id=actor_id,
            )
        )

    return sorted(valid_dept_ids), sorted(valid_sec_ids)


@admin_bp.route("/")
@role_required("admin")
def dashboard():
    now = utcnow()

    total_departments = Department.query.count()
    active_departments = Department.query.filter_by(is_active=True).count()
    total_sections = Section.query.count()
    active_sections = Section.query.filter_by(is_active=True).count()
    total_hods = User.query.filter_by(role="hod").count()
    total_staff = User.query.filter_by(role="staff").count()
    total_students = User.query.filter_by(role="student").count()
    pending_join_requests = StudentJoinRequest.query.filter_by(status="pending").count()

    total_assignments = Assignment.query.filter(Assignment.is_archived.is_(False)).count()
    sub_base = db.session.query(Submission).join(
        Assignment, Assignment.id == Submission.assignment_id
    ).filter(Assignment.is_archived.is_(False))

    submitted_count = sub_base.filter(
        Submission.status.in_(["submitted", "reviewed", "late"])
    ).count()
    pending_count = sub_base.filter(
        Submission.status == "pending", Assignment.deadline >= now
    ).count()
    overdue_count = sub_base.filter(
        Submission.status == "pending", Assignment.deadline < now
    ).count()

    kpis = {
        "departments": total_departments,
        "active_departments": active_departments,
        "sections": total_sections,
        "active_sections": active_sections,
        "hods": total_hods,
        "staff": total_staff,
        "students": total_students,
        "pending_join_requests": pending_join_requests,
        "assignments": total_assignments,
        "submitted": submitted_count,
        "pending": pending_count,
        "overdue": overdue_count,
    }

    departments = (
        Department.query.options(joinedload(Department.sections))
        .order_by(Department.name.asc())
        .all()
    )
    dept_overviews = []
    for dept in departments:
        hods = User.query.filter_by(role="hod", department_id=dept.id).all()
        staff_count = (
            db.session.query(StaffDepartmentAssignment.staff_id)
            .filter_by(department_id=dept.id)
            .distinct()
            .count()
        )
        student_count = User.query.filter_by(
            role="student", department_id=dept.id, approval_status="approved"
        ).count()
        dept_assignments = Assignment.query.filter_by(
            department_id=dept.id, is_archived=False
        ).all()
        dept_assign_ids = [a.id for a in dept_assignments]
        if dept_assign_ids:
            d_sub = (
                db.session.query(Submission)
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .filter(Assignment.id.in_(dept_assign_ids))
            )
            d_submitted = d_sub.filter(
                Submission.status.in_(["submitted", "reviewed", "late"])
            ).count()
            d_pending = d_sub.filter(
                Submission.status == "pending", Assignment.deadline >= now
            ).count()
            d_overdue = d_sub.filter(
                Submission.status == "pending", Assignment.deadline < now
            ).count()
        else:
            d_submitted = d_pending = d_overdue = 0

        dept_overviews.append(
            {
                "department": dept,
                "hods": hods,
                "sections_count": len(dept.sections),
                "staff_count": staff_count,
                "student_count": student_count,
                "assignments_count": len(dept_assignments),
                "submitted_count": d_submitted,
                "pending_count": d_pending,
                "overdue_count": d_overdue,
            }
        )

    audit_logs = (
        AdminAuditLog.query.options(joinedload(AdminAuditLog.actor))
        .order_by(AdminAuditLog.created_at.desc())
        .limit(12)
        .all()
    )

    return render_template(
        "admin/dashboard.html",
        kpis=kpis,
        dept_overviews=dept_overviews,
        audit_logs=audit_logs,
    )


# ---------------------------------------------------------------------------
# A. Department Management
# ---------------------------------------------------------------------------
@admin_bp.route("/departments", methods=["GET", "POST"])
@role_required("admin")
def departments():
    actor = get_current_user()
    form = DepartmentForm()

    if form.validate_on_submit():
        name = form.name.data.strip()
        code = form.code.data.strip().upper()
        if Department.query.filter(db.func.lower(Department.name) == name.lower()).first():
            form.name.errors.append("A department with this name already exists.")
        elif Department.query.filter(db.func.lower(Department.code) == code.lower()).first():
            form.code.errors.append("A department with this code already exists.")
        else:
            dept = Department(
                name=name,
                code=code,
                description=(form.description.data or "").strip() or None,
                is_active=bool(form.is_active.data),
            )
            db.session.add(dept)
            db.session.flush()
            _log_admin_action(
                actor.id,
                "department.create",
                "department",
                dept.id,
                f"Created department {dept.name} ({dept.code})",
            )
            db.session.commit()
            flash(f"Department '{dept.name} ({dept.code})' created.", "success")
            return redirect(url_for("admin.departments"))

    all_depts = Department.query.order_by(Department.name.asc()).all()
    dept_rows = []
    for d in all_depts:
        blockers = _department_blockers(d.id)
        dept_rows.append(
            {
                "department": d,
                "sections_count": Section.query.filter_by(department_id=d.id).count(),
                "hods": User.query.filter_by(role="hod", department_id=d.id).all(),
                "staff_count": StaffDepartmentAssignment.query.filter_by(department_id=d.id).count(),
                "students_count": User.query.filter_by(role="student", department_id=d.id).count(),
                "can_delete": len(blockers) == 0,
                "blockers": blockers,
            }
        )

    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "admin/departments.html",
        form=form,
        dept_rows=dept_rows,
    ), status_code


@admin_bp.route("/departments/<int:dept_id>/edit", methods=["POST"])
@role_required("admin")
def edit_department(dept_id: int):
    actor = get_current_user()
    dept = db.session.get(Department, dept_id)
    if not dept:
        abort(404)

    name = (request.form.get("name") or "").strip()
    code = (request.form.get("code") or "").strip().upper()
    description = (request.form.get("description") or "").strip() or None

    if len(name) < 2 or len(name) > 120:
        flash("Department name must be between 2 and 120 characters.", "danger")
        return redirect(url_for("admin.departments"))
    if len(code) < 2 or len(code) > 20:
        flash("Department code must be between 2 and 20 characters.", "danger")
        return redirect(url_for("admin.departments"))

    dup_name = Department.query.filter(
        db.func.lower(Department.name) == name.lower(), Department.id != dept.id
    ).first()
    dup_code = Department.query.filter(
        db.func.lower(Department.code) == code.lower(), Department.id != dept.id
    ).first()
    if dup_name or dup_code:
        flash("Another department already uses that name or code.", "warning")
        return redirect(url_for("admin.departments"))

    dept.name = name
    dept.code = code
    dept.description = description
    _log_admin_action(
        actor.id,
        "department.edit",
        "department",
        dept.id,
        f"Updated department to {dept.name} ({dept.code})",
    )
    db.session.commit()
    flash(f"Department '{dept.name}' updated.", "success")
    return redirect(url_for("admin.departments"))


@admin_bp.route("/departments/<int:dept_id>/toggle-active", methods=["POST"])
@role_required("admin")
def toggle_department_active(dept_id: int):
    actor = get_current_user()
    dept = db.session.get(Department, dept_id)
    if not dept:
        abort(404)

    dept.is_active = not dept.is_active
    state = "activated" if dept.is_active else "deactivated"
    _log_admin_action(
        actor.id,
        f"department.{state}",
        "department",
        dept.id,
        f"Department {dept.name} ({dept.code}) {state}",
    )
    db.session.commit()
    flash(f"Department '{dept.name}' has been {state}.", "info")
    return redirect(url_for("admin.departments"))


@admin_bp.route("/departments/<int:dept_id>/delete", methods=["POST"])
@role_required("admin")
def delete_department(dept_id: int):
    actor = get_current_user()
    dept = db.session.get(Department, dept_id)
    if not dept:
        abort(404)

    blockers = _department_blockers(dept.id)
    if blockers:
        flash(
            f"Cannot delete department '{dept.name}' because it contains {', '.join(blockers)}. "
            "Deactivate it instead to preserve historical records.",
            "warning",
        )
        return redirect(url_for("admin.departments"))

    name = dept.name
    code = dept.code
    _log_admin_action(
        actor.id,
        "department.delete",
        "department",
        dept.id,
        f"Deleted empty department {name} ({code})",
    )
    db.session.delete(dept)
    db.session.commit()
    flash(f"Department '{name} ({code})' deleted.", "success")
    return redirect(url_for("admin.departments"))


# ---------------------------------------------------------------------------
# B. Section Management
# ---------------------------------------------------------------------------
@admin_bp.route("/sections", methods=["GET", "POST"])
@role_required("admin")
def sections():
    actor = get_current_user()
    departments = Department.query.order_by(Department.name.asc()).all()
    form = SectionForm()
    form.department_id.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]

    dept_filter = request.args.get("department_id", type=int)

    if form.validate_on_submit():
        dept = db.session.get(Department, form.department_id.data)
        sec_name = form.name.data.strip()
        if not dept:
            form.department_id.errors.append("Select a valid department.")
        elif Section.query.filter(
            Section.department_id == dept.id,
            db.func.lower(Section.name) == sec_name.lower(),
        ).first():
            form.name.errors.append(f"Section '{sec_name}' already exists in {dept.code}.")
        else:
            sec = Section(
                department_id=dept.id,
                name=sec_name,
                is_active=bool(form.is_active.data),
            )
            db.session.add(sec)
            db.session.flush()
            _log_admin_action(
                actor.id,
                "section.create",
                "section",
                sec.id,
                f"Created section {sec.name} under {dept.code}",
            )
            db.session.commit()
            flash(f"Section '{sec.name}' added to {dept.name}.", "success")
            return redirect(url_for("admin.sections", department_id=dept.id))

    query = Section.query.options(joinedload(Section.department))
    if dept_filter:
        query = query.filter(Section.department_id == dept_filter)
    all_sections = query.join(Department).order_by(Department.name.asc(), Section.name.asc()).all()

    section_rows = []
    for s in all_sections:
        blockers = _section_blockers(s.id)
        section_rows.append(
            {
                "section": s,
                "students_count": User.query.filter_by(section_id=s.id).count(),
                "staff_count": StaffSectionAssignment.query.filter_by(section_id=s.id).count(),
                "can_delete": len(blockers) == 0,
                "blockers": blockers,
            }
        )

    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "admin/sections.html",
        form=form,
        departments=departments,
        section_rows=section_rows,
        dept_filter=dept_filter,
    ), status_code


@admin_bp.route("/sections/<int:sec_id>/edit", methods=["POST"])
@role_required("admin")
def edit_section(sec_id: int):
    actor = get_current_user()
    sec = db.session.get(Section, sec_id)
    if not sec:
        abort(404)

    new_name = (request.form.get("name") or "").strip()
    new_dept_id = request.form.get("department_id", type=int) or sec.department_id
    dept = db.session.get(Department, new_dept_id)
    if not dept:
        flash("Selected department does not exist.", "danger")
        return redirect(url_for("admin.sections"))
    if not new_name or len(new_name) > 50:
        flash("Section name must be between 1 and 50 characters.", "danger")
        return redirect(url_for("admin.sections"))

    if new_dept_id != sec.department_id and _section_blockers(sec.id):
        flash(
            "Cannot move a section with existing students, staff allocations, or historical records to another department.",
            "warning",
        )
        return redirect(url_for("admin.sections"))

    dup = Section.query.filter(
        Section.department_id == dept.id,
        db.func.lower(Section.name) == new_name.lower(),
        Section.id != sec.id,
    ).first()
    if dup:
        flash(f"Section '{new_name}' already exists in {dept.code}.", "warning")
        return redirect(url_for("admin.sections"))

    sec.name = new_name
    sec.department_id = dept.id
    _log_admin_action(
        actor.id,
        "section.edit",
        "section",
        sec.id,
        f"Updated section to {sec.name} ({dept.code})",
    )
    db.session.commit()
    flash(f"Section '{sec.name}' updated.", "success")
    return redirect(url_for("admin.sections"))


@admin_bp.route("/sections/<int:sec_id>/toggle-active", methods=["POST"])
@role_required("admin")
def toggle_section_active(sec_id: int):
    actor = get_current_user()
    sec = db.session.get(Section, sec_id)
    if not sec:
        abort(404)

    sec.is_active = not sec.is_active
    state = "activated" if sec.is_active else "deactivated"
    _log_admin_action(
        actor.id,
        f"section.{state}",
        "section",
        sec.id,
        f"Section {sec.name} {state}",
    )
    db.session.commit()
    flash(f"Section '{sec.name}' has been {state}.", "info")
    return redirect(url_for("admin.sections"))


@admin_bp.route("/sections/<int:sec_id>/delete", methods=["POST"])
@role_required("admin")
def delete_section(sec_id: int):
    actor = get_current_user()
    sec = db.session.get(Section, sec_id)
    if not sec:
        abort(404)

    blockers = _section_blockers(sec.id)
    if blockers:
        flash(
            f"Cannot delete section '{sec.name}' because it contains {', '.join(blockers)}. "
            "Deactivate it instead to preserve records.",
            "warning",
        )
        return redirect(url_for("admin.sections"))

    name = sec.name
    _log_admin_action(
        actor.id,
        "section.delete",
        "section",
        sec.id,
        f"Deleted empty section {name}",
    )
    db.session.delete(sec)
    db.session.commit()
    flash(f"Section '{name}' deleted.", "success")
    return redirect(url_for("admin.sections"))


# ---------------------------------------------------------------------------
# C. HOD Management
# ---------------------------------------------------------------------------
@admin_bp.route("/hods", methods=["GET", "POST"])
@role_required("admin")
def hods():
    actor = get_current_user()
    departments = Department.query.order_by(Department.name.asc()).all()
    form = CreateHODForm()
    form.department_id.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]

    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        dept = db.session.get(Department, form.department_id.data)
        if User.query.filter_by(email=email).first():
            form.email.errors.append("A user with this email already exists.")
        elif not dept:
            form.department_id.errors.append("Select a valid department.")
        else:
            hod = User(
                name=form.name.data.strip(),
                email=email,
                role="hod",
                department=dept.code,
                department_id=dept.id,
                approval_status="approved",
                is_suspended=False,
                is_active=True,
            )
            hod.set_password(form.password.data)
            db.session.add(hod)
            db.session.flush()
            _log_admin_action(
                actor.id,
                "hod.create",
                "user",
                hod.id,
                f"Created HOD {hod.email} for department {dept.code}",
            )
            db.session.commit()
            flash(f"HOD account created for {hod.name} ({dept.code}).", "success")
            return redirect(url_for("admin.hods"))

    hod_list = (
        User.query.options(joinedload(User.department_obj))
        .filter_by(role="hod")
        .order_by(User.name.asc())
        .all()
    )
    reset_form = ResetPasswordForm()
    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "admin/hods.html",
        form=form,
        reset_form=reset_form,
        hods=hod_list,
        departments=departments,
    ), status_code


@admin_bp.route("/hods/<int:hod_id>/edit", methods=["POST"])
@role_required("admin")
def edit_hod(hod_id: int):
    actor = get_current_user()
    hod = User.query.filter_by(id=hod_id, role="hod").first()
    if not hod:
        abort(404)

    form = EditHODForm()
    departments = Department.query.order_by(Department.name.asc()).all()
    form.department_id.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]

    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("admin.hods"))

    email = User.normalize_email(form.email.data)
    dup = User.query.filter(User.email == email, User.id != hod.id).first()
    if dup:
        flash("Another user already uses that email address.", "warning")
        return redirect(url_for("admin.hods"))

    dept = db.session.get(Department, form.department_id.data)
    if not dept:
        flash("Selected department does not exist.", "danger")
        return redirect(url_for("admin.hods"))

    hod.name = form.name.data.strip()
    hod.email = email
    hod.department_id = dept.id
    hod.department = dept.code
    _log_admin_action(
        actor.id,
        "hod.edit",
        "user",
        hod.id,
        f"Updated HOD {hod.email}, department={dept.code}",
    )
    db.session.commit()
    flash(f"HOD '{hod.name}' updated ({dept.code}).", "success")
    return redirect(url_for("admin.hods"))


@admin_bp.route("/hods/<int:hod_id>/toggle-active", methods=["POST"])
@role_required("admin")
def toggle_hod_active(hod_id: int):
    actor = get_current_user()
    hod = User.query.filter_by(id=hod_id, role="hod").first()
    if not hod:
        abort(404)

    hod.is_active = not hod.is_active
    hod.is_suspended = not hod.is_active
    state = "activated" if hod.is_active else "deactivated"
    _log_admin_action(
        actor.id, f"hod.{state}", "user", hod.id, f"HOD {hod.email} {state}"
    )
    db.session.commit()
    flash(f"HOD '{hod.name}' has been {state}.", "info")
    return redirect(url_for("admin.hods"))


@admin_bp.route("/hods/<int:hod_id>/reset-password", methods=["POST"])
@role_required("admin")
def reset_hod_password(hod_id: int):
    actor = get_current_user()
    hod = User.query.filter_by(id=hod_id, role="hod").first()
    if not hod:
        abort(404)

    form = ResetPasswordForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("admin.hods"))

    hod.set_password(form.new_password.data)
    _log_admin_action(
        actor.id, "hod.reset_password", "user", hod.id, f"Reset password for HOD {hod.email}"
    )
    db.session.commit()
    flash(f"Password reset successfully for HOD {hod.name}.", "success")
    return redirect(url_for("admin.hods"))


# ---------------------------------------------------------------------------
# D. Staff Management & Multi-Department / Multi-Section Allocations
# ---------------------------------------------------------------------------
@admin_bp.route("/staff", methods=["GET", "POST"])
@role_required("admin")
def staff_list():
    actor = get_current_user()
    departments = Department.query.order_by(Department.name.asc()).all()
    sections = (
        Section.query.options(joinedload(Section.department))
        .join(Department)
        .order_by(Department.code.asc(), Section.name.asc())
        .all()
    )

    form = CreateStaffForm()
    form.department_ids.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]
    form.section_ids.choices = [
        (s.id, f"{s.department.code} - {s.name}") for s in sections
    ]

    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        if User.query.filter_by(email=email).first():
            form.email.errors.append("A user with this email already exists.")
        else:
            staff = User(
                name=form.name.data.strip(),
                email=email,
                role="staff",
                approval_status="approved",
                is_suspended=False,
                is_active=True,
            )
            staff.set_password(form.password.data)
            db.session.add(staff)
            db.session.flush()

            dept_ids, sec_ids = _sync_staff_allocations(
                staff,
                form.department_ids.data or [],
                form.section_ids.data or [],
                actor.id,
            )
            _log_admin_action(
                actor.id,
                "staff.create",
                "user",
                staff.id,
                f"Created staff {staff.email} with depts={dept_ids} sections={sec_ids}",
            )
            db.session.commit()
            flash(f"Staff account created for {staff.name}.", "success")
            return redirect(url_for("admin.staff_list"))

    staff_members = (
        User.query.options(
            joinedload(User.staff_departments).joinedload(StaffDepartmentAssignment.department),
            joinedload(User.staff_sections).joinedload(StaffSectionAssignment.section),
        )
        .filter_by(role="staff")
        .order_by(User.name.asc())
        .all()
    )
    reset_form = ResetPasswordForm()
    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "admin/staff.html",
        form=form,
        reset_form=reset_form,
        staff_members=staff_members,
        departments=departments,
        sections=sections,
    ), status_code


@admin_bp.route("/staff/<int:staff_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_staff(staff_id: int):
    actor = get_current_user()
    staff = (
        User.query.options(
            joinedload(User.staff_departments).joinedload(StaffDepartmentAssignment.department),
            joinedload(User.staff_sections).joinedload(StaffSectionAssignment.section),
        )
        .filter_by(id=staff_id, role="staff")
        .first()
    )
    if not staff:
        abort(404)

    departments = Department.query.order_by(Department.name.asc()).all()
    sections = (
        Section.query.options(joinedload(Section.department))
        .join(Department)
        .order_by(Department.code.asc(), Section.name.asc())
        .all()
    )

    form = EditStaffForm(obj=staff)
    form.department_ids.choices = [(d.id, f"{d.name} ({d.code})") for d in departments]
    form.section_ids.choices = [
        (s.id, f"{s.department.code} - {s.name}") for s in sections
    ]

    if request.method == "GET":
        form.department_ids.data = [link.department_id for link in staff.staff_departments]
        form.section_ids.data = [link.section_id for link in staff.staff_sections]

    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        dup = User.query.filter(User.email == email, User.id != staff.id).first()
        if dup:
            form.email.errors.append("Another user already uses that email address.")
            return render_template(
                "admin/staff_edit.html",
                staff=staff,
                form=form,
                departments=departments,
                sections=sections,
            ), 400

        staff.name = form.name.data.strip()
        staff.email = email
        dept_ids, sec_ids = _sync_staff_allocations(
            staff,
            form.department_ids.data or [],
            form.section_ids.data or [],
            actor.id,
        )
        _log_admin_action(
            actor.id,
            "staff.edit_allocations",
            "user",
            staff.id,
            f"Updated staff {staff.email} depts={dept_ids} sections={sec_ids}",
        )
        db.session.commit()
        flash(f"Staff '{staff.name}' details and allocations saved.", "success")
        return redirect(url_for("admin.staff_list"))

    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "admin/staff_edit.html",
        staff=staff,
        form=form,
        departments=departments,
        sections=sections,
    ), status_code


@admin_bp.route("/staff/<int:staff_id>/remove-department/<int:dept_id>", methods=["POST"])
@role_required("admin")
def remove_staff_department(staff_id: int, dept_id: int):
    actor = get_current_user()
    staff = User.query.filter_by(id=staff_id, role="staff").first()
    if not staff:
        abort(404)

    StaffSectionAssignment.query.filter_by(
        staff_id=staff.id, department_id=dept_id
    ).delete(synchronize_session="fetch")
    StaffDepartmentAssignment.query.filter_by(
        staff_id=staff.id, department_id=dept_id
    ).delete(synchronize_session="fetch")
    _log_admin_action(
        actor.id,
        "staff.remove_department",
        "user",
        staff.id,
        f"Removed department_id={dept_id} from staff {staff.email}",
    )
    db.session.commit()
    flash("Department and its section allocations removed from staff member.", "info")
    return redirect(url_for("admin.edit_staff", staff_id=staff.id))


@admin_bp.route("/staff/<int:staff_id>/remove-section/<int:sec_id>", methods=["POST"])
@role_required("admin")
def remove_staff_section(staff_id: int, sec_id: int):
    actor = get_current_user()
    staff = User.query.filter_by(id=staff_id, role="staff").first()
    if not staff:
        abort(404)

    StaffSectionAssignment.query.filter_by(
        staff_id=staff.id, section_id=sec_id
    ).delete(synchronize_session="fetch")
    _log_admin_action(
        actor.id,
        "staff.remove_section",
        "user",
        staff.id,
        f"Removed section_id={sec_id} from staff {staff.email}",
    )
    db.session.commit()
    flash("Section allocation removed from staff member.", "info")
    return redirect(url_for("admin.edit_staff", staff_id=staff.id))


@admin_bp.route("/staff/<int:staff_id>/toggle-active", methods=["POST"])
@role_required("admin")
def toggle_staff_active(staff_id: int):
    actor = get_current_user()
    staff = User.query.filter_by(id=staff_id, role="staff").first()
    if not staff:
        abort(404)

    staff.is_active = not staff.is_active
    staff.is_suspended = not staff.is_active
    state = "activated" if staff.is_active else "deactivated"
    _log_admin_action(
        actor.id, f"staff.{state}", "user", staff.id, f"Staff {staff.email} {state}"
    )
    db.session.commit()
    flash(f"Staff '{staff.name}' has been {state}.", "info")
    return redirect(url_for("admin.staff_list"))


@admin_bp.route("/staff/<int:staff_id>/reset-password", methods=["POST"])
@role_required("admin")
def reset_staff_password(staff_id: int):
    actor = get_current_user()
    staff = User.query.filter_by(id=staff_id, role="staff").first()
    if not staff:
        abort(404)

    form = ResetPasswordForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("admin.staff_list"))

    staff.set_password(form.new_password.data)
    _log_admin_action(
        actor.id,
        "staff.reset_password",
        "user",
        staff.id,
        f"Reset password for staff {staff.email}",
    )
    db.session.commit()
    flash(f"Password reset successfully for staff {staff.name}.", "success")
    return redirect(url_for("admin.staff_list"))


# ---------------------------------------------------------------------------
# E. Institution Assignments Monitoring & Admin Utilities
# ---------------------------------------------------------------------------
@admin_bp.route("/assignments")
@role_required("admin")
def assignments():
    now = utcnow()
    dept_id = request.args.get("department_id", type=int)
    status_filter = (request.args.get("status") or "all").strip().lower()
    search = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Assignment.query.options(
        joinedload(Assignment.creator),
        joinedload(Assignment.department),
        joinedload(Assignment.section),
        joinedload(Assignment.recipients),
        joinedload(Assignment.submissions),
    )
    if dept_id:
        query = query.filter(Assignment.department_id == dept_id)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            db.or_(
                Assignment.title.ilike(like_term),
                Assignment.subject.ilike(like_term),
            )
        )
    if status_filter == "pending":
        query = query.filter(
            Assignment.is_archived.is_(False),
            Assignment.deadline >= now,
            Assignment.submissions.any(Submission.status == "pending"),
        )
    elif status_filter == "overdue":
        query = query.filter(
            Assignment.is_archived.is_(False),
            Assignment.deadline < now,
            Assignment.submissions.any(Submission.status == "pending"),
        )
    elif status_filter == "submitted":
        query = query.filter(
            Assignment.submissions.any(Submission.status.in_(["submitted", "reviewed", "late"]))
        )

    pagination = query.order_by(Assignment.deadline.desc()).paginate(
        page=page, per_page=12, error_out=False
    )
    rows = []
    for a in pagination.items:
        subs = a.submissions
        rows.append(
            {
                "assignment": a,
                "total_recipients": len(a.recipients),
                "submitted_count": sum(
                    1 for s in subs if s.status in ("submitted", "reviewed", "late")
                ),
                "pending_count": sum(1 for s in subs if s.status == "pending"),
            }
        )

    departments = Department.query.order_by(Department.name.asc()).all()
    return render_template(
        "admin/assignments.html",
        rows=rows,
        pagination=pagination,
        departments=departments,
        dept_id=dept_id,
        status_filter=status_filter,
        search=search,
    )


@admin_bp.route("/assignments/<int:assignment_id>")
@role_required("admin")
def assignment_detail(assignment_id: int):
    assignment = db.session.get(Assignment, assignment_id)
    if not assignment:
        abort(404)
    now = utcnow()
    links = (
        AssignmentRecipient.query.options(joinedload(AssignmentRecipient.student))
        .filter_by(assignment_id=assignment.id)
        .all()
    )
    subs_by_student = {
        s.student_id: s for s in Submission.query.filter_by(assignment_id=assignment.id).all()
    }
    recipient_rows = [
        {
            "student": link.student,
            "submission": subs_by_student.get(link.student_id),
            "status_info": compute_effective_status(
                assignment, subs_by_student.get(link.student_id), now=now
            ),
        }
        for link in links
    ]
    return render_template(
        "admin/assignment_detail.html",
        assignment=assignment,
        recipient_rows=recipient_rows,
    )


@admin_bp.route("/assignments/<int:assignment_id>/submissions/<int:student_id>/pdf")
@role_required("admin")
def download_submission_pdf(assignment_id: int, student_id: int):
    submission = Submission.query.filter_by(
        assignment_id=assignment_id, student_id=student_id
    ).first()
    if not submission or not submission.pdf_path:
        abort(404)
    upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target = (upload_root / submission.pdf_path).resolve()
    if not str(target).startswith(str(upload_root)) or not target.is_file():
        abort(404)
    return send_file(
        target,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=submission.pdf_filename or "submission.pdf",
    )


@admin_bp.route("/test-email", methods=["POST"])
@role_required("admin")
def test_email():
    from app.services.email_service import is_mail_configured, send_email

    actor = get_current_user()
    if not is_mail_configured():
        flash(
            "Email is not configured in .env (MAIL_USERNAME / MAIL_PASSWORD missing).",
            "warning",
        )
        return redirect(url_for("admin.dashboard"))

    ok, err = send_email(
        actor.email,
        "Academic Reminder - Admin SMTP Configuration Test",
        f"Hello {actor.name},\n\nYour Academic Reminder email configuration is working.",
    )
    if ok:
        flash(f"Test email sent to {actor.email}.", "success")
    else:
        flash(err or "Test email delivery failed.", "danger")
    return redirect(url_for("admin.dashboard"))


# ---------------------------------------------------------------------------
# F. Student Management & Join Requests Visibility (Admin)
# ---------------------------------------------------------------------------
def _student_initials(name: str | None) -> str:
    parts = [p for p in (name or "").strip().split() if p]
    if not parts:
        return "ST"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _student_status_meta(student: User) -> dict[str, str]:
    if student.is_active and not student.is_suspended:
        return {
            "key": "active",
            "label": "Active",
            "badge_class": "bg-success-subtle text-success border border-success-subtle",
            "icon": "bi-check-circle-fill",
        }
    if student.approval_status == "pending" and not student.is_suspended:
        return {
            "key": "pending",
            "label": "Pending Approval",
            "badge_class": "bg-warning-subtle text-warning border border-warning-subtle",
            "icon": "bi-hourglass-split",
        }
    if student.approval_status == "rejected" and not student.is_suspended:
        return {
            "key": "rejected",
            "label": "Inactive (Rejected)",
            "badge_class": "bg-danger-subtle text-danger border border-danger-subtle",
            "icon": "bi-x-circle-fill",
        }
    return {
        "key": "inactive",
        "label": "Inactive",
        "badge_class": "bg-danger-subtle text-danger border border-danger-subtle",
        "icon": "bi-slash-circle-fill",
    }


@admin_bp.route("/api/departments/<int:dept_id>/sections")
@role_required("admin")
def department_sections_api(dept_id: int):
    dept = db.session.get(Department, dept_id)
    if not dept:
        return jsonify({"sections": []}), 404
    secs = (
        Section.query.filter_by(department_id=dept.id)
        .order_by(Section.name.asc())
        .all()
    )
    return jsonify({"sections": [{"id": s.id, "name": s.name} for s in secs]})


@admin_bp.route("/students")
@role_required("admin")
def students():
    search = (request.args.get("q") or "").strip()
    dept_id = request.args.get("department_id", type=int)
    section_id = request.args.get("section_id", type=int)
    status_filter = (request.args.get("status") or "all").strip().lower()
    page = request.args.get("page", 1, type=int)
    per_page = 12

    if status_filter not in ("all", "active", "inactive", "pending", "rejected"):
        status_filter = "all"

    # Ensure section belongs to selected department when department_id is set
    if dept_id and section_id:
        sec_check = db.session.get(Section, section_id)
        if not sec_check or sec_check.department_id != dept_id:
            section_id = None

    # Real SQL KPI counts across the entire college
    total_students = User.query.filter_by(role="student").count()
    active_students = User.query.filter_by(
        role="student", is_active=True, is_suspended=False
    ).count()
    inactive_students = User.query.filter(
        User.role == "student",
        db.or_(User.is_active.is_(False), User.is_suspended.is_(True)),
    ).count()
    pending_join_requests_count = StudentJoinRequest.query.filter_by(
        status="pending"
    ).count()

    kpis = {
        "total": total_students,
        "active": active_students,
        "inactive": inactive_students,
        "pending_requests": pending_join_requests_count,
    }

    query = User.query.options(
        joinedload(User.department_obj),
        joinedload(User.section_obj),
        joinedload(User.join_requests).joinedload(StudentJoinRequest.department),
        joinedload(User.join_requests).joinedload(StudentJoinRequest.section),
    ).filter(User.role == "student")

    if search:
        like_term = f"%{search}%"
        query = query.filter(
            db.or_(
                User.name.ilike(like_term),
                User.email.ilike(like_term),
            )
        )

    if dept_id:
        query = query.filter(User.department_id == dept_id)

    if section_id:
        query = query.filter(User.section_id == section_id)

    if status_filter == "active":
        query = query.filter(User.is_active.is_(True), User.is_suspended.is_(False))
    elif status_filter == "inactive":
        query = query.filter(
            db.or_(User.is_active.is_(False), User.is_suspended.is_(True))
        )
    elif status_filter == "pending":
        query = query.filter(User.approval_status == "pending")
    elif status_filter == "rejected":
        query = query.filter(User.approval_status == "rejected")

    pagination = query.order_by(User.created_at.desc(), User.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    student_rows = []
    for stu in pagination.items:
        latest_req = stu.join_requests[0] if stu.join_requests else None
        student_rows.append(
            {
                "student": stu,
                "initials": _student_initials(stu.name),
                "status_meta": _student_status_meta(stu),
                "latest_request": latest_req,
            }
        )

    departments = Department.query.order_by(Department.name.asc()).all()
    all_sections = (
        Section.query.options(joinedload(Section.department))
        .join(Department)
        .order_by(Department.code.asc(), Section.name.asc())
        .all()
    )

    pending_requests = (
        StudentJoinRequest.query.options(
            joinedload(StudentJoinRequest.student),
            joinedload(StudentJoinRequest.department),
            joinedload(StudentJoinRequest.section),
        )
        .filter_by(status="pending")
        .order_by(StudentJoinRequest.created_at.desc())
        .limit(20)
        .all()
    )

    filter_params = {
        "q": search,
        "department_id": dept_id,
        "section_id": section_id,
        "status": status_filter,
    }

    return render_template(
        "admin/students.html",
        kpis=kpis,
        student_rows=student_rows,
        pagination=pagination,
        departments=departments,
        all_sections=all_sections,
        pending_requests=pending_requests,
        search=search,
        dept_id=dept_id,
        section_id=section_id,
        status_filter=status_filter,
        filter_params=filter_params,
    )


@admin_bp.route("/students/<int:student_id>")
@role_required("admin")
def student_detail(student_id: int):
    student = (
        User.query.options(
            joinedload(User.department_obj),
            joinedload(User.section_obj),
        )
        .filter_by(id=student_id, role="student")
        .first()
    )
    if not student:
        abort(404)

    now = utcnow()
    links = (
        db.session.query(AssignmentRecipient, Assignment, Submission)
        .join(Assignment, Assignment.id == AssignmentRecipient.assignment_id)
        .outerjoin(
            Submission,
            db.and_(
                Submission.assignment_id == Assignment.id,
                Submission.student_id == student.id,
            ),
        )
        .options(joinedload(Assignment.creator))
        .filter(
            AssignmentRecipient.student_id == student.id,
            Assignment.is_archived.is_(False),
        )
        .order_by(Assignment.deadline.desc())
        .all()
    )

    stats = {
        "total_assigned": len(links),
        "submitted": 0,
        "completed": 0,
        "pending": 0,
        "overdue": 0,
        "progress_pct": 0,
    }
    assignment_rows = []
    for link, assignment, sub in links:
        info = compute_effective_status(assignment, sub, now=now)
        if info.effective_status in ("submitted", "reviewed", "late"):
            stats["submitted"] += 1
        if info.effective_status == "reviewed":
            stats["completed"] += 1
        elif info.effective_status == "pending":
            stats["pending"] += 1
        elif info.effective_status == "overdue":
            stats["overdue"] += 1

        assignment_rows.append(
            {
                "link": link,
                "assignment": assignment,
                "submission": sub,
                "status_info": info,
            }
        )

    if stats["total_assigned"] > 0:
        stats["progress_pct"] = round(
            (stats["submitted"] / stats["total_assigned"]) * 100
        )

    join_requests_history = (
        StudentJoinRequest.query.options(
            joinedload(StudentJoinRequest.department),
            joinedload(StudentJoinRequest.section),
            joinedload(StudentJoinRequest.reviewer),
        )
        .filter_by(student_id=student.id)
        .order_by(StudentJoinRequest.created_at.desc())
        .all()
    )

    back_params = {}
    for key in ("q", "department_id", "section_id", "status", "page"):
        val = request.args.get(key)
        if val:
            back_params[key] = val

    return render_template(
        "admin/student_detail.html",
        student=student,
        initials=_student_initials(student.name),
        status_meta=_student_status_meta(student),
        stats=stats,
        assignment_rows=assignment_rows,
        join_requests_history=join_requests_history,
        back_params=back_params,
    )


@admin_bp.route("/join-requests")
@role_required("admin")
def join_requests():
    status_filter = (request.args.get("status") or "pending").strip().lower()
    dept_id = request.args.get("department_id", type=int)
    page = request.args.get("page", 1, type=int)

    if status_filter not in ("all", "pending", "approved", "rejected"):
        status_filter = "pending"

    query = StudentJoinRequest.query.options(
        joinedload(StudentJoinRequest.student),
        joinedload(StudentJoinRequest.department),
        joinedload(StudentJoinRequest.section),
        joinedload(StudentJoinRequest.reviewer),
    )
    if status_filter != "all":
        query = query.filter(StudentJoinRequest.status == status_filter)
    if dept_id:
        query = query.filter(StudentJoinRequest.department_id == dept_id)

    pagination = query.order_by(StudentJoinRequest.created_at.desc()).paginate(
        page=page, per_page=15, error_out=False
    )
    departments = Department.query.order_by(Department.name.asc()).all()

    counts = {
        "pending": StudentJoinRequest.query.filter_by(status="pending").count(),
        "approved": StudentJoinRequest.query.filter_by(status="approved").count(),
        "rejected": StudentJoinRequest.query.filter_by(status="rejected").count(),
        "all": StudentJoinRequest.query.count(),
    }

    return render_template(
        "admin/join_requests.html",
        pagination=pagination,
        requests_list=pagination.items,
        departments=departments,
        dept_id=dept_id,
        status_filter=status_filter,
        counts=counts,
    )
