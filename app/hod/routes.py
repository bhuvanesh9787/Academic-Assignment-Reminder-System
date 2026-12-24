from datetime import datetime, timedelta
from pathlib import Path
from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from sqlalchemy.orm import joinedload
from app.auth.decorators import get_current_user, role_required
from app.extensions import db
from app.hod import hod_bp
from app.models import (
    Assignment,
    AssignmentRecipient,
    Department,
    Section,
    StaffDepartmentAssignment,
    StaffSectionAssignment,
    Submission,
    User,
    utcnow,
)
from app.services.assignment_service import compute_effective_status


def _resolve_hod_department(hod_user: User) -> Department | None:
    if hod_user.department_id:
        return db.session.get(Department, hod_user.department_id)
    if hod_user.department:
        raw = hod_user.department.strip()
        return Department.query.filter(
            db.or_(
                db.func.lower(Department.code) == raw.lower(),
                db.func.lower(Department.name) == raw.lower(),
            )
        ).first()
    return None


def _hod_assignment_query(dept: Department | None):
    query = Assignment.query
    if dept is not None:
        query = query.filter(
            db.or_(
                Assignment.department_id == dept.id,
                db.and_(
                    Assignment.department_id.is_(None),
                    Assignment.recipients.any(
                        AssignmentRecipient.student.has(User.department_id == dept.id)
                    ),
                ),
            )
        )
    else:
        query = query.filter(Assignment.department_id.is_(None))
    return query


def _assignment_belongs_to_hod(assignment: Assignment, dept: Department | None) -> bool:
    if dept is None:
        return assignment.department_id is None
    if assignment.department_id == dept.id:
        return True
    if assignment.department_id is not None:
        return False
    return (
        AssignmentRecipient.query.join(User, User.id == AssignmentRecipient.student_id)
        .filter(
            AssignmentRecipient.assignment_id == assignment.id,
            User.department_id == dept.id,
        )
        .count()
        > 0
    )


@hod_bp.route("/")
@role_required("hod")
def dashboard():
    hod_user = get_current_user()
    dept = _resolve_hod_department(hod_user)
    now = utcnow()

    role_filter = (request.args.get("role") or "all").strip().lower()
    search = (request.args.get("q") or "").strip()
    date_range = (request.args.get("range") or "all").strip().lower()

    range_cutoff = None
    if date_range == "7d":
        range_cutoff = now - timedelta(days=7)
    elif date_range == "30d":
        range_cutoff = now - timedelta(days=30)
    elif date_range == "90d":
        range_cutoff = now - timedelta(days=90)

    if dept is not None:
        sections = (
            Section.query.filter_by(department_id=dept.id)
            .order_by(Section.name.asc())
            .all()
        )
        dept_staff_ids = [
            row[0]
            for row in db.session.query(StaffDepartmentAssignment.staff_id)
            .filter_by(department_id=dept.id)
            .union(
                db.session.query(StaffSectionAssignment.staff_id).filter_by(
                    department_id=dept.id
                )
            )
            .all()
        ]
        dept_staff = (
            User.query.options(
                joinedload(User.staff_sections).joinedload(StaffSectionAssignment.section)
            )
            .filter(User.role == "staff", User.id.in_(dept_staff_ids))
            .order_by(User.name.asc())
            .all()
            if dept_staff_ids
            else []
        )
        dept_students = (
            User.query.options(joinedload(User.section_obj))
            .filter(
                User.role == "student",
                User.department_id == dept.id,
                User.approval_status == "approved",
            )
            .order_by(User.name.asc())
            .all()
        )
    else:
        sections = []
        dept_staff_ids = []
        dept_staff = User.query.filter(
            User.role == "staff", User.department_id.is_(None)
        ).all()
        dept_students = User.query.filter(
            User.role == "student",
            User.department_id.is_(None),
            User.approval_status == "approved",
        ).all()

    assignment_base = _hod_assignment_query(dept).filter(Assignment.is_archived.is_(False))
    if range_cutoff:
        assignment_base = assignment_base.filter(Assignment.created_at >= range_cutoff)
    dept_assignments = assignment_base.all()
    dept_assign_ids = [a.id for a in dept_assignments]

    if dept_assign_ids:
        sub_base = db.session.query(Submission).join(
            Assignment, Assignment.id == Submission.assignment_id
        ).filter(Assignment.id.in_(dept_assign_ids))
        if dept is not None:
            sub_base = sub_base.join(User, User.id == Submission.student_id).filter(
                db.or_(User.department_id == dept.id, Assignment.department_id == dept.id)
            )
        pending_count = sub_base.filter(
            Submission.status == "pending", Assignment.deadline >= now
        ).count()
        submitted_count = sub_base.filter(Submission.status == "submitted").count()
        reviewed_count = sub_base.filter(Submission.status == "reviewed").count()
        late_count = sub_base.filter(Submission.status == "late").count()
        overdue_count = sub_base.filter(
            Submission.status == "pending", Assignment.deadline < now
        ).count()
    else:
        pending_count = submitted_count = reviewed_count = late_count = overdue_count = 0

    kpis = {
        "sections": len(sections),
        "students": len(dept_students),
        "staff": len(dept_staff),
        "assignments": len(dept_assignments),
        "pending": pending_count,
        "submitted": submitted_count + reviewed_count + late_count,
        "reviewed": reviewed_count,
        "late": late_count,
        "overdue": overdue_count,
    }

    # Section-wise performance
    section_stats = []
    for sec in sections:
        sec_students = [s for s in dept_students if s.section_id == sec.id]
        sec_student_ids = {s.id for s in sec_students}
        sec_assignments = [
            a for a in dept_assignments if a.section_id == sec.id
        ]
        if sec_student_ids and dept_assign_ids:
            sec_subs = (
                db.session.query(Submission, Assignment.deadline)
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .filter(
                    Assignment.id.in_(dept_assign_ids),
                    Submission.student_id.in_(sec_student_ids),
                )
                .all()
            )
        else:
            sec_subs = []
        s_submitted = sum(
            1 for sub, _ in sec_subs if sub.status in ("submitted", "reviewed", "late")
        )
        s_pending = sum(
            1 for sub, dl in sec_subs if sub.status == "pending" and dl >= now
        )
        s_overdue = sum(
            1 for sub, dl in sec_subs if sub.status == "pending" and dl < now
        )
        total_subs = len(sec_subs)
        completion_pct = round((s_submitted / total_subs) * 100) if total_subs else 0
        section_stats.append(
            {
                "section": sec,
                "students_count": len(sec_students),
                "assignments_count": len(sec_assignments),
                "submitted": s_submitted,
                "pending": s_pending,
                "overdue": s_overdue,
                "completion_pct": completion_pct,
            }
        )

    # Staff-wise assignment statistics
    staff_stats = []
    for st in dept_staff:
        st_assignments = [a for a in dept_assignments if a.created_by_id == st.id]
        st_a_ids = [a.id for a in st_assignments]
        if st_a_ids:
            st_subs = (
                db.session.query(Submission, Assignment.deadline)
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .filter(Assignment.id.in_(st_a_ids))
                .all()
            )
        else:
            st_subs = []
        st_submitted = sum(
            1 for sub, _ in st_subs if sub.status in ("submitted", "reviewed", "late")
        )
        st_reviewed = sum(1 for sub, _ in st_subs if sub.status == "reviewed")
        st_pending = sum(
            1 for sub, dl in st_subs if sub.status == "pending" and dl >= now
        )
        st_overdue = sum(
            1 for sub, dl in st_subs if sub.status == "pending" and dl < now
        )
        dept_secs = [
            l.section.name
            for l in st.staff_sections
            if l.section and (dept is None or l.department_id == dept.id)
        ]
        staff_stats.append(
            {
                "staff": st,
                "sections": dept_secs,
                "assignments_count": len(st_assignments),
                "total_submissions": len(st_subs),
                "submitted": st_submitted,
                "reviewed": st_reviewed,
                "pending": st_pending,
                "overdue": st_overdue,
            }
        )

    # Department directory filtered by role & search (strictly scoped to HOD's department)
    combined_users = []
    if role_filter in ("all", "staff"):
        combined_users.extend(dept_staff)
    if role_filter in ("all", "student"):
        combined_users.extend(dept_students)

    if search:
        term = search.lower()
        combined_users = [
            u
            for u in combined_users
            if term in u.name.lower()
            or term in u.email.lower()
            or (u.student_identifier and term in u.student_identifier.lower())
        ]
    users = combined_users[:50]

    # Recent department activities
    activities = []
    for a in sorted(dept_assignments, key=lambda x: x.created_at, reverse=True)[:5]:
        activities.append(
            {
                "timestamp": a.created_at,
                "icon": "bi-journal-plus text-info",
                "text": f"{a.creator.name if a.creator else 'Staff'} created '{a.title}'",
                "url": url_for("hod.assignment_detail", assignment_id=a.id),
            }
        )
    if dept_assign_ids:
        recent_subs = (
            Submission.query.options(
                joinedload(Submission.student), joinedload(Submission.assignment)
            )
            .filter(
                Submission.assignment_id.in_(dept_assign_ids),
                Submission.submitted_at.isnot(None),
            )
            .order_by(Submission.submitted_at.desc())
            .limit(5)
            .all()
        )
        for s in recent_subs:
            activities.append(
                {
                    "timestamp": s.submitted_at,
                    "icon": "bi-check2-circle text-success",
                    "text": f"{s.student.name if s.student else 'Student'} submitted '{s.assignment.title if s.assignment else 'Assignment'}' ({s.status})",
                    "url": url_for("hod.assignment_detail", assignment_id=s.assignment_id),
                }
            )
    activities.sort(key=lambda item: item["timestamp"] or datetime.min, reverse=True)
    activities = activities[:10]

    return render_template(
        "hod_dashboard.html",
        department=dept,
        sections=sections,
        section_stats=section_stats,
        staff_stats=staff_stats,
        users=users,
        kpis=kpis,
        role_filter=role_filter,
        search=search,
        date_range=date_range,
        activities=activities,
    )


@hod_bp.route("/assignments")
@role_required("hod")
def assignments():
    hod_user = get_current_user()
    dept = _resolve_hod_department(hod_user)
    now = utcnow()
    search = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "all").strip().lower()
    priority_filter = (request.args.get("priority") or "all").strip().lower()
    date_range = (request.args.get("range") or "all").strip().lower()
    section_filter = request.args.get("section_id", type=int)
    page = request.args.get("page", 1, type=int)

    query = _hod_assignment_query(dept).options(
        joinedload(Assignment.creator),
        joinedload(Assignment.section),
        joinedload(Assignment.recipients),
        joinedload(Assignment.submissions),
    )

    if section_filter:
        query = query.filter(Assignment.section_id == section_filter)

    if date_range == "7d":
        query = query.filter(Assignment.created_at >= now - timedelta(days=7))
    elif date_range == "30d":
        query = query.filter(Assignment.created_at >= now - timedelta(days=30))
    elif date_range == "90d":
        query = query.filter(Assignment.created_at >= now - timedelta(days=90))

    if search:
        like_term = f"%{search}%"
        query = query.filter(
            db.or_(
                Assignment.title.ilike(like_term),
                Assignment.description.ilike(like_term),
                Assignment.subject.ilike(like_term),
            )
        )

    if priority_filter in Assignment.VALID_PRIORITIES:
        query = query.filter(Assignment.priority == priority_filter)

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
    elif status_filter == "reviewed":
        query = query.filter(Assignment.submissions.any(Submission.status == "reviewed"))
    elif status_filter == "archived":
        query = query.filter(Assignment.is_archived.is_(True))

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
                "is_overdue": a.deadline < now and any(s.status == "pending" for s in subs),
            }
        )

    dept_sections = (
        Section.query.filter_by(department_id=dept.id).order_by(Section.name.asc()).all()
        if dept
        else []
    )

    return render_template(
        "hod/assignments.html",
        department=dept,
        dept_sections=dept_sections,
        section_filter=section_filter,
        rows=rows,
        pagination=pagination,
        search=search,
        status_filter=status_filter,
        priority_filter=priority_filter,
        date_range=date_range,
    )


@hod_bp.route("/assignments/<int:assignment_id>")
@role_required("hod")
def assignment_detail(assignment_id: int):
    hod_user = get_current_user()
    dept = _resolve_hod_department(hod_user)
    assignment = db.session.get(Assignment, assignment_id)
    if not assignment:
        abort(404)
    if not _assignment_belongs_to_hod(assignment, dept):
        abort(403)

    now = utcnow()
    links = (
        AssignmentRecipient.query.options(joinedload(AssignmentRecipient.student))
        .filter_by(assignment_id=assignment.id)
        .all()
    )
    if dept is not None:
        links = [
            l for l in links if l.student and (l.student.department_id == dept.id or assignment.department_id == dept.id)
        ]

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
        "hod/assignment_detail.html",
        department=dept,
        assignment=assignment,
        recipient_rows=recipient_rows,
    )


@hod_bp.route("/assignments/<int:assignment_id>/submissions/<int:student_id>/pdf")
@role_required("hod")
def download_submission_pdf(assignment_id: int, student_id: int):
    hod_user = get_current_user()
    dept = _resolve_hod_department(hod_user)
    assignment = db.session.get(Assignment, assignment_id)
    if not assignment:
        abort(404)
    if not _assignment_belongs_to_hod(assignment, dept):
        abort(403)

    submission = Submission.query.filter_by(
        assignment_id=assignment.id, student_id=student_id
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


@hod_bp.route("/test-email", methods=["POST"])
@role_required("hod")
def test_email():
    from app.services.email_service import is_mail_configured, send_email

    actor = get_current_user()
    if not is_mail_configured():
        flash("Email is not configured in .env (MAIL_USERNAME / MAIL_PASSWORD missing).", "warning")
        return redirect(url_for("hod.dashboard"))

    ok, err = send_email(
        actor.email,
        "Academic Reminder - SMTP Configuration Test",
        f"Hello {actor.name},\n\nYour Academic Reminder email configuration is working.",
    )
    if ok:
        flash(f"Test email sent to {actor.email}.", "success")
    else:
        flash(err or "Test email delivery failed.", "danger")
    return redirect(url_for("hod.dashboard"))
