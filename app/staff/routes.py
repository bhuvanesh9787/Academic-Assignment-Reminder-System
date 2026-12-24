from datetime import datetime
from pathlib import Path
from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from sqlalchemy.orm import joinedload
from app.auth.decorators import get_current_user, role_required
from app.extensions import db
from app.models import (
    Assignment,
    AssignmentRecipient,
    Department,
    Section,
    StaffSectionAssignment,
    StudentApprovalLog,
    StudentJoinRequest,
    Submission,
    User,
    utcnow,
)
from app.services.assignment_service import compute_effective_status
from app.services.email_service import send_join_decision_email
from app.staff import staff_bp
from app.staff.forms import AssignmentForm, RejectJoinRequestForm, SubmissionReviewForm
from app.utils.datetime_utils import format_datetime_local_input, local_to_utc


def _eligible_students_for_staff(staff_user: User) -> list[User]:
    query = User.query.options(
        joinedload(User.department_obj),
        joinedload(User.section_obj),
    ).filter(
        User.role == "student",
        User.is_active.is_(True),
        User.is_suspended.is_(False),
        User.approval_status == "approved",
    )
    sec_ids = staff_user.assigned_section_ids
    dept_ids = staff_user.assigned_department_ids
    if sec_ids:
        query = query.filter(User.section_id.in_(sec_ids))
    elif dept_ids:
        query = query.filter(User.department_id.in_(dept_ids))
    return query.order_by(User.name.asc()).all()


def _staff_section_choices(staff_user: User) -> list[tuple[int, str]]:
    links = (
        StaffSectionAssignment.query.options(
            joinedload(StaffSectionAssignment.department),
            joinedload(StaffSectionAssignment.section),
        )
        .filter_by(staff_id=staff_user.id)
        .all()
    )
    choices = [(0, "Auto / Custom Student Selection")]
    for link in sorted(
        links,
        key=lambda l: (
            l.department.code if l.department else "",
            l.section.name if l.section else "",
        ),
    ):
        if link.section and link.department:
            choices.append((link.section_id, f"{link.department.code} — {link.section.name}"))
    return choices


def _format_student_choice(s: User) -> str:
    extra = []
    if s.department_obj:
        extra.append(s.department_obj.code)
    elif s.department:
        extra.append(s.department)
    if s.section_obj:
        extra.append(s.section_obj.name)
    suffix = f" - {' / '.join(extra)}" if extra else ""
    return f"{s.name} ({s.email}){suffix}"


def _load_owned_assignment(assignment_id: int, staff_id: int) -> Assignment:
    assignment = db.session.get(Assignment, assignment_id)
    if not assignment:
        abort(404)
    if assignment.created_by_id != staff_id:
        abort(403)
    return assignment


def _pending_join_request_count(staff_user: User) -> int:
    sec_ids = staff_user.assigned_section_ids
    if not sec_ids:
        return 0
    return StudentJoinRequest.query.filter(
        StudentJoinRequest.status == "pending",
        StudentJoinRequest.section_id.in_(sec_ids),
    ).count()


@staff_bp.route("/")
@role_required("staff")
def dashboard():
    user = get_current_user()
    now = utcnow()

    search = (request.args.get("q") or "").strip()
    subject_filter = (request.args.get("subject") or "all").strip()
    status_filter = (request.args.get("status") or "all").strip().lower()
    priority_filter = (request.args.get("priority") or "all").strip().lower()
    sort_by = (request.args.get("sort") or "deadline_asc").strip().lower()
    page = request.args.get("page", 1, type=int)
    per_page = 10

    total_created = Assignment.query.filter_by(created_by_id=user.id, is_archived=False).count()
    total_assigned_links = (
        db.session.query(AssignmentRecipient)
        .join(Assignment, Assignment.id == AssignmentRecipient.assignment_id)
        .filter(Assignment.created_by_id == user.id, Assignment.is_archived.is_(False))
        .count()
    )
    pending_submissions = (
        db.session.query(Submission)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(
            Assignment.created_by_id == user.id,
            Assignment.is_archived.is_(False),
            Submission.status == "pending",
            Assignment.deadline >= now,
        )
        .count()
    )
    submitted_submissions = (
        db.session.query(Submission)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(
            Assignment.created_by_id == user.id,
            Assignment.is_archived.is_(False),
            Submission.status.in_(["submitted", "reviewed", "late"]),
        )
        .count()
    )
    overdue_submissions = (
        db.session.query(Submission)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(
            Assignment.created_by_id == user.id,
            Assignment.is_archived.is_(False),
            Submission.status == "pending",
            Assignment.deadline < now,
        )
        .count()
    )

    counts = {
        "created": total_created,
        "assigned_students": total_assigned_links,
        "pending": pending_submissions,
        "submitted": submitted_submissions,
        "overdue": overdue_submissions,
        "pending_join_requests": _pending_join_request_count(user),
    }

    distinct_subjects = [
        row[0]
        for row in db.session.query(Assignment.subject)
        .filter(
            Assignment.created_by_id == user.id,
            Assignment.subject.isnot(None),
            Assignment.subject != "",
        )
        .distinct()
        .order_by(Assignment.subject.asc())
        .all()
    ]

    query = Assignment.query.options(
        joinedload(Assignment.recipients).joinedload(AssignmentRecipient.student),
        joinedload(Assignment.submissions),
        joinedload(Assignment.department),
        joinedload(Assignment.section),
    ).filter(Assignment.created_by_id == user.id)

    if status_filter == "archived":
        query = query.filter(Assignment.is_archived.is_(True))
    else:
        query = query.filter(Assignment.is_archived.is_(False))

    if search:
        like_term = f"%{search}%"
        query = query.filter(
            db.or_(
                Assignment.title.ilike(like_term),
                Assignment.description.ilike(like_term),
                Assignment.subject.ilike(like_term),
            )
        )

    if subject_filter and subject_filter != "all":
        query = query.filter(Assignment.subject == subject_filter)

    if priority_filter in Assignment.VALID_PRIORITIES:
        query = query.filter(Assignment.priority == priority_filter)

    if status_filter == "upcoming":
        query = query.filter(Assignment.deadline >= now)
    elif status_filter == "overdue":
        query = query.filter(Assignment.deadline < now)
    elif status_filter == "has_pending":
        query = query.filter(
            Assignment.submissions.any(Submission.status == "pending")
        )
    elif status_filter == "all_submitted":
        query = query.filter(
            Assignment.submissions.any(),
            ~Assignment.submissions.any(Submission.status == "pending"),
        )

    if sort_by == "deadline_desc":
        query = query.order_by(Assignment.deadline.desc())
    elif sort_by == "created_desc":
        query = query.order_by(Assignment.created_at.desc())
    else:
        query = query.order_by(Assignment.deadline.asc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    assignment_rows = []
    for a in pagination.items:
        subs = a.submissions
        total_rec = len(a.recipients)
        sub_done = sum(1 for s in subs if s.status in ("submitted", "reviewed", "late"))
        sub_rev = sum(1 for s in subs if s.status == "reviewed")
        is_overdue = a.deadline < now and any(s.status == "pending" for s in subs)
        assignment_rows.append(
            {
                "assignment": a,
                "total_recipients": total_rec,
                "submitted_count": sub_done,
                "reviewed_count": sub_rev,
                "pending_count": max(0, total_rec - sub_done),
                "is_overdue": is_overdue,
            }
        )

    return render_template(
        "staff_dashboard.html",
        assignment_rows=assignment_rows,
        pagination=pagination,
        counts=counts,
        subjects=distinct_subjects,
        search=search,
        subject_filter=subject_filter,
        status_filter=status_filter,
        priority_filter=priority_filter,
        sort_by=sort_by,
    )


# ---------------------------------------------------------------------------
# Student Joining Request Approvals
# ---------------------------------------------------------------------------
@staff_bp.route("/join-requests")
@role_required("staff")
def join_requests():
    user = get_current_user()
    status_filter = (request.args.get("status") or "pending").strip().lower()

    alloc_links = (
        StaffSectionAssignment.query.options(
            joinedload(StaffSectionAssignment.department),
            joinedload(StaffSectionAssignment.section),
        )
        .filter_by(staff_id=user.id)
        .all()
    )
    allowed_pairs = [(l.department_id, l.section_id) for l in alloc_links]

    requests_list: list[StudentJoinRequest] = []
    approval_logs: list[StudentApprovalLog] = []
    if allowed_pairs:
        pair_filters = [
            db.and_(
                StudentJoinRequest.department_id == d_id,
                StudentJoinRequest.section_id == s_id,
            )
            for d_id, s_id in allowed_pairs
        ]
        query = StudentJoinRequest.query.options(
            joinedload(StudentJoinRequest.student),
            joinedload(StudentJoinRequest.department),
            joinedload(StudentJoinRequest.section),
            joinedload(StudentJoinRequest.reviewer),
        ).filter(db.or_(*pair_filters))

        if status_filter in StudentJoinRequest.VALID_STATUSES:
            query = query.filter(StudentJoinRequest.status == status_filter)

        requests_list = query.order_by(StudentJoinRequest.created_at.desc()).all()

        log_filters = [
            db.and_(
                StudentApprovalLog.department_id == d_id,
                StudentApprovalLog.section_id == s_id,
            )
            for d_id, s_id in allowed_pairs
        ]
        approval_logs = (
            StudentApprovalLog.query.options(
                joinedload(StudentApprovalLog.student),
                joinedload(StudentApprovalLog.staff),
                joinedload(StudentApprovalLog.department),
                joinedload(StudentApprovalLog.section),
            )
            .filter(db.or_(*log_filters))
            .order_by(StudentApprovalLog.decided_at.desc())
            .limit(30)
            .all()
        )

    reject_form = RejectJoinRequestForm()
    return render_template(
        "staff/join_requests.html",
        requests_list=requests_list,
        approval_logs=approval_logs,
        alloc_links=alloc_links,
        status_filter=status_filter,
        reject_form=reject_form,
    )


def _authorize_staff_for_request(staff_user: User, join_req: StudentJoinRequest) -> None:
    target_user = db.session.get(User, join_req.student_id)
    if not target_user or target_user.role != "student":
        abort(403)
    alloc = StaffSectionAssignment.query.filter_by(
        staff_id=staff_user.id,
        department_id=join_req.department_id,
        section_id=join_req.section_id,
    ).first()
    if not alloc:
        abort(403)


@staff_bp.route("/join-requests/<int:req_id>/approve", methods=["POST"])
@role_required("staff")
def approve_join_request(req_id: int):
    user = get_current_user()
    join_req = db.session.get(StudentJoinRequest, req_id)
    if not join_req:
        abort(404)

    _authorize_staff_for_request(user, join_req)

    now = utcnow()
    updated = (
        StudentJoinRequest.query.filter(
            StudentJoinRequest.id == join_req.id,
            StudentJoinRequest.status == "pending",
        )
        .update(
            {
                "status": "approved",
                "reviewed_by_id": user.id,
                "reviewed_at": now,
                "rejection_reason": None,
                "version": StudentJoinRequest.version + 1,
                "updated_at": now,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.session.rollback()
        flash("This request has already been processed by another staff member.", "warning")
        return redirect(url_for("staff.join_requests"))

    student = db.session.get(User, join_req.student_id)
    dept = db.session.get(Department, join_req.department_id)
    section = db.session.get(Section, join_req.section_id)

    student.is_active = True
    student.is_suspended = False
    student.approval_status = "approved"
    student.department_id = join_req.department_id
    student.section_id = join_req.section_id
    student.department = dept.code if dept else student.department
    student.student_identifier = join_req.register_number
    student.year_of_study = join_req.year_of_study

    db.session.add(
        StudentApprovalLog(
            join_request_id=join_req.id,
            student_id=student.id,
            staff_id=user.id,
            department_id=join_req.department_id,
            section_id=join_req.section_id,
            decision="approved",
            decided_at=now,
        )
    )
    db.session.commit()

    send_join_decision_email(student, dept, section, "approved", user.name)
    flash(f"Approved {student.name} ({join_req.register_number}) for {section.name}.", "success")
    return redirect(url_for("staff.join_requests"))


@staff_bp.route("/join-requests/<int:req_id>/reject", methods=["POST"])
@role_required("staff")
def reject_join_request(req_id: int):
    user = get_current_user()
    join_req = db.session.get(StudentJoinRequest, req_id)
    if not join_req:
        abort(404)

    _authorize_staff_for_request(user, join_req)

    form = RejectJoinRequestForm()
    reason = (form.reason.data or "").strip() if form.validate_on_submit() else (request.form.get("reason") or "").strip()
    if len(reason) < 3:
        flash("Please provide a rejection reason (at least 3 characters).", "danger")
        return redirect(url_for("staff.join_requests"))

    now = utcnow()
    updated = (
        StudentJoinRequest.query.filter(
            StudentJoinRequest.id == join_req.id,
            StudentJoinRequest.status == "pending",
        )
        .update(
            {
                "status": "rejected",
                "reviewed_by_id": user.id,
                "reviewed_at": now,
                "rejection_reason": reason[:500],
                "version": StudentJoinRequest.version + 1,
                "updated_at": now,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.session.rollback()
        flash("This request has already been processed by another staff member.", "warning")
        return redirect(url_for("staff.join_requests"))

    student = db.session.get(User, join_req.student_id)
    dept = db.session.get(Department, join_req.department_id)
    section = db.session.get(Section, join_req.section_id)

    student.is_active = False
    student.approval_status = "rejected"
    student.department_id = None
    student.section_id = None

    db.session.add(
        StudentApprovalLog(
            join_request_id=join_req.id,
            student_id=student.id,
            staff_id=user.id,
            department_id=join_req.department_id,
            section_id=join_req.section_id,
            decision="rejected",
            reason=reason[:500],
            decided_at=now,
        )
    )
    db.session.commit()

    send_join_decision_email(student, dept, section, "rejected", user.name, reason=reason)
    flash(f"Rejected joining request for {student.name}.", "info")
    return redirect(url_for("staff.join_requests"))


# ---------------------------------------------------------------------------
# Assignment CRUD & Submission Review
# ---------------------------------------------------------------------------
@staff_bp.route("/assignments/create", methods=["GET", "POST"])
@role_required("staff")
def create_assignment():
    user = get_current_user()
    students = _eligible_students_for_staff(user)
    form = AssignmentForm()
    form.section_id.choices = _staff_section_choices(user)
    form.recipient_ids.choices = [(s.id, _format_student_choice(s)) for s in students]

    if form.validate_on_submit():
        try:
            local_deadline = datetime.strptime(form.deadline.data.strip(), "%Y-%m-%dT%H:%M")
            deadline_utc = local_to_utc(local_deadline)
        except ValueError:
            form.deadline.errors.append("Enter a valid date and time.")
            return render_template("create_assignment.html", form=form, students=students, editing=False), 400

        if deadline_utc <= utcnow():
            form.deadline.errors.append("Deadline must be in the future.")
            return render_template("create_assignment.html", form=form, students=students, editing=False), 400

        selected_ids = list(dict.fromkeys(form.recipient_ids.data or []))
        eligible_ids = {s.id for s in students}
        if not selected_ids or any(sid not in eligible_ids for sid in selected_ids):
            form.recipient_ids.errors.append(
                "All selected recipients must be active, approved student accounts in your assigned sections."
            )
            return render_template("create_assignment.html", form=form, students=students, editing=False), 400

        valid_students = User.query.filter(
            User.id.in_(selected_ids),
            User.role == "student",
            User.is_active.is_(True),
            User.approval_status == "approved",
        ).all()
        if len(valid_students) != len(selected_ids):
            form.recipient_ids.errors.append("All selected recipients must be active student accounts.")
            return render_template("create_assignment.html", form=form, students=students, editing=False), 400

        dept_id = None
        sec_id = None
        chosen_sec_id = form.section_id.data or 0
        if chosen_sec_id > 0:
            if chosen_sec_id not in user.assigned_section_ids:
                abort(403)
            sec = db.session.get(Section, chosen_sec_id)
            if sec:
                sec_id = sec.id
                dept_id = sec.department_id
        else:
            rec_depts = {s.department_id for s in valid_students if s.department_id}
            rec_secs = {s.section_id for s in valid_students if s.section_id}
            if len(rec_depts) == 1:
                dept_id = next(iter(rec_depts))
            if len(rec_secs) == 1:
                sec_id = next(iter(rec_secs))

        assignment = Assignment(
            title=form.title.data.strip(),
            subject=(form.subject.data or "").strip() or None,
            description=form.description.data.strip(),
            priority=form.priority.data,
            deadline=deadline_utc,
            created_by_id=user.id,
            department_id=dept_id,
            section_id=sec_id,
        )
        db.session.add(assignment)
        db.session.flush()

        for student in valid_students:
            db.session.add(AssignmentRecipient(assignment_id=assignment.id, student_id=student.id))
            db.session.add(
                Submission(assignment_id=assignment.id, student_id=student.id, status="pending")
            )
        db.session.commit()

        from app.services.reminder_service import schedule_assignment_reminders
        schedule_assignment_reminders(assignment)

        flash(
            f"Assignment '{assignment.title}' created for {len(valid_students)} student(s).",
            "success",
        )
        return redirect(url_for("staff.assignment_detail", assignment_id=assignment.id))

    status_code = 400 if request.method == "POST" else 200
    return render_template("create_assignment.html", form=form, students=students, editing=False), status_code


@staff_bp.route("/assignments/<int:assignment_id>")
@role_required("staff")
def assignment_detail(assignment_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)
    now = utcnow()

    recipient_rows = []
    links = (
        AssignmentRecipient.query.options(joinedload(AssignmentRecipient.student))
        .filter_by(assignment_id=assignment.id)
        .all()
    )
    subs_by_student = {
        s.student_id: s
        for s in Submission.query.filter_by(assignment_id=assignment.id).all()
    }
    for link in links:
        sub = subs_by_student.get(link.student_id)
        info = compute_effective_status(assignment, sub, now=now)
        review_form = SubmissionReviewForm(
            status=(sub.status if sub and sub.status != "pending" else "reviewed"),
            feedback=(sub.feedback if sub else ""),
        )
        recipient_rows.append(
            {
                "student": link.student,
                "assigned_at": link.assigned_at,
                "submission": sub,
                "status_info": info,
                "review_form": review_form,
            }
        )

    return render_template(
        "staff/assignment_detail.html",
        assignment=assignment,
        recipient_rows=recipient_rows,
        reminder_logs=sorted(assignment.reminders, key=lambda r: r.scheduled_at),
    )


@staff_bp.route("/assignments/<int:assignment_id>/submissions/<int:student_id>/pdf")
@role_required("staff")
def download_submission_pdf(assignment_id: int, student_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)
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


@staff_bp.route("/assignments/<int:assignment_id>/edit", methods=["GET", "POST"])
@role_required("staff")
def edit_assignment(assignment_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)
    students = _eligible_students_for_staff(user)

    current_recipient_ids = [r.student_id for r in assignment.recipients]
    submitted_student_ids = {
        s.student_id
        for s in assignment.submissions
        if s.status in ("submitted", "reviewed", "late")
    }

    form = AssignmentForm(obj=assignment)
    form.section_id.choices = _staff_section_choices(user)
    form.recipient_ids.choices = [(s.id, _format_student_choice(s)) for s in students]
    if request.method == "GET":
        form.deadline.data = format_datetime_local_input(assignment.deadline)
        form.recipient_ids.data = current_recipient_ids
        form.section_id.data = assignment.section_id or 0

    if form.validate_on_submit():
        try:
            local_deadline = datetime.strptime(form.deadline.data.strip(), "%Y-%m-%dT%H:%M")
            deadline_utc = local_to_utc(local_deadline)
        except ValueError:
            form.deadline.errors.append("Enter a valid date and time.")
            return render_template(
                "create_assignment.html",
                form=form,
                students=students,
                editing=True,
                assignment=assignment,
                locked_student_ids=submitted_student_ids,
            ), 400

        selected_ids = set(form.recipient_ids.data or [])
        if not selected_ids:
            form.recipient_ids.errors.append("Select at least one active student.")
            return render_template(
                "create_assignment.html",
                form=form,
                students=students,
                editing=True,
                assignment=assignment,
                locked_student_ids=submitted_student_ids,
            ), 400

        missing_submitted = submitted_student_ids - selected_ids
        if missing_submitted:
            form.recipient_ids.errors.append(
                "Cannot remove students who have already submitted work."
            )
            return render_template(
                "create_assignment.html",
                form=form,
                students=students,
                editing=True,
                assignment=assignment,
                locked_student_ids=submitted_student_ids,
            ), 400

        eligible_ids = {s.id for s in students} | submitted_student_ids
        if any(sid not in eligible_ids for sid in selected_ids):
            form.recipient_ids.errors.append("All selected recipients must be active students in your sections.")
            return render_template(
                "create_assignment.html",
                form=form,
                students=students,
                editing=True,
                assignment=assignment,
                locked_student_ids=submitted_student_ids,
            ), 400

        valid_students = User.query.filter(
            User.id.in_(selected_ids),
            User.role == "student",
            User.is_active.is_(True),
        ).all()
        if len(valid_students) != len(selected_ids):
            form.recipient_ids.errors.append("All selected recipients must be active students.")
            return render_template(
                "create_assignment.html",
                form=form,
                students=students,
                editing=True,
                assignment=assignment,
                locked_student_ids=submitted_student_ids,
            ), 400

        assignment.title = form.title.data.strip()
        assignment.subject = (form.subject.data or "").strip() or None
        assignment.description = form.description.data.strip()
        assignment.priority = form.priority.data
        assignment.deadline = deadline_utc

        chosen_sec_id = form.section_id.data or 0
        if chosen_sec_id > 0:
            if chosen_sec_id not in user.assigned_section_ids:
                abort(403)
            sec = db.session.get(Section, chosen_sec_id)
            if sec:
                assignment.section_id = sec.id
                assignment.department_id = sec.department_id

        existing_ids = set(current_recipient_ids)
        to_add = selected_ids - existing_ids
        to_remove = existing_ids - selected_ids

        if to_remove:
            AssignmentRecipient.query.filter(
                AssignmentRecipient.assignment_id == assignment.id,
                AssignmentRecipient.student_id.in_(to_remove),
            ).delete(synchronize_session="fetch")
            Submission.query.filter(
                Submission.assignment_id == assignment.id,
                Submission.student_id.in_(to_remove),
                Submission.status == "pending",
            ).delete(synchronize_session="fetch")
            db.session.flush()

        for sid in to_add:
            db.session.add(AssignmentRecipient(assignment_id=assignment.id, student_id=sid))
            if not Submission.query.filter_by(assignment_id=assignment.id, student_id=sid).first():
                db.session.add(
                    Submission(assignment_id=assignment.id, student_id=sid, status="pending")
                )

        db.session.commit()
        from app.services.reminder_service import (
            schedule_assignment_reminders,
            sync_pending_reminder_deadlines,
        )
        sync_pending_reminder_deadlines(assignment)
        if to_add:
            schedule_assignment_reminders(assignment, only_student_ids=to_add)
        flash("Assignment updated successfully.", "success")
        return redirect(url_for("staff.assignment_detail", assignment_id=assignment.id))

    status_code = 400 if request.method == "POST" else 200
    return render_template(
        "create_assignment.html",
        form=form,
        students=students,
        editing=True,
        assignment=assignment,
        locked_student_ids=submitted_student_ids,
    ), status_code


@staff_bp.route("/assignments/<int:assignment_id>/archive", methods=["POST"])
@role_required("staff")
def toggle_archive(assignment_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)
    assignment.is_archived = not assignment.is_archived
    db.session.commit()
    label = "archived" if assignment.is_archived else "restored"
    flash(f"Assignment '{assignment.title}' has been {label}.", "info")
    return redirect(url_for("staff.dashboard"))


@staff_bp.route("/assignments/<int:assignment_id>/delete", methods=["POST"])
@role_required("staff")
def delete_assignment(assignment_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)

    has_submissions = Submission.query.filter(
        Submission.assignment_id == assignment.id,
        Submission.status.in_(["submitted", "reviewed", "late"]),
    ).count() > 0

    if has_submissions:
        flash(
            "Cannot delete an assignment after students have submitted work. Archive it instead.",
            "warning",
        )
        return redirect(url_for("staff.assignment_detail", assignment_id=assignment.id))

    title = assignment.title
    db.session.delete(assignment)
    db.session.commit()
    flash(f"Assignment '{title}' deleted.", "success")
    return redirect(url_for("staff.dashboard"))


@staff_bp.route("/assignments/<int:assignment_id>/submissions/<int:student_id>/review", methods=["POST"])
@role_required("staff")
def review_submission(assignment_id: int, student_id: int):
    user = get_current_user()
    assignment = _load_owned_assignment(assignment_id, user.id)

    link = AssignmentRecipient.query.filter_by(
        assignment_id=assignment.id, student_id=student_id
    ).first()
    if not link:
        abort(404)

    form = SubmissionReviewForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("staff.assignment_detail", assignment_id=assignment.id))

    submission = Submission.query.filter_by(
        assignment_id=assignment.id, student_id=student_id
    ).first()
    if not submission:
        submission = Submission(assignment_id=assignment.id, student_id=student_id)
        db.session.add(submission)

    submission.status = form.status.data
    submission.feedback = (form.feedback.data or "").strip() or None
    submission.reviewed_by_id = user.id
    submission.reviewed_at = utcnow()
    db.session.commit()

    flash("Submission review saved.", "success")
    return redirect(url_for("staff.assignment_detail", assignment_id=assignment.id))
