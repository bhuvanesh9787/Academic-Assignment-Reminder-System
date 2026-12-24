import uuid
from pathlib import Path
from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from sqlalchemy.orm import joinedload
from werkzeug.utils import secure_filename
from app.auth.decorators import get_current_user, pending_student_allowed, role_required
from app.auth.forms import StudentJoinRequestForm
from app.auth.routes import populate_dept_section_choices
from app.extensions import db
from app.models import (
    Assignment,
    AssignmentRecipient,
    Department,
    Section,
    StudentJoinRequest,
    Submission,
    utcnow,
)
from app.services.assignment_service import compute_effective_status
from app.student import student_bp
from app.student.forms import SubmissionForm


def _save_submission_pdf(file_storage, assignment_id: int, student_id: int) -> tuple[str | None, str | None, int | None, str | None]:
    """Validate and store an uploaded PDF safely. Returns (filename, rel_path, size_bytes, error)."""
    if not file_storage or not file_storage.filename:
        return None, None, None, None

    orig_name = secure_filename(file_storage.filename)
    if not orig_name.lower().endswith(".pdf"):
        return None, None, None, "Only PDF files (.pdf) are allowed."

    data = file_storage.read()
    max_bytes = current_app.config.get("MAX_PDF_SIZE_BYTES", 10 * 1024 * 1024)
    if not data:
        return None, None, None, "Uploaded PDF file is empty."
    if len(data) > max_bytes:
        return None, None, None, f"PDF exceeds maximum size limit ({max_bytes // (1024 * 1024)} MB)."
    if not data.lstrip().startswith(b"%PDF-"):
        return None, None, None, "Uploaded file is not a valid PDF document."

    upload_root = Path(current_app.config["UPLOAD_FOLDER"])
    dest_dir = upload_root / str(assignment_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    disk_name = f"{student_id}_{uuid.uuid4().hex}.pdf"
    dest_path = dest_dir / disk_name
    dest_path.write_bytes(data)

    rel_path = f"{assignment_id}/{disk_name}"
    return orig_name, rel_path, len(data), None


@student_bp.route("/join-status")
@pending_student_allowed
def join_status():
    user = get_current_user()
    if user.can_access_portal:
        return redirect(url_for("student.dashboard"))

    requests_history = (
        StudentJoinRequest.query.options(
            joinedload(StudentJoinRequest.department),
            joinedload(StudentJoinRequest.section),
            joinedload(StudentJoinRequest.reviewer),
        )
        .filter_by(student_id=user.id)
        .order_by(StudentJoinRequest.created_at.desc())
        .all()
    )
    latest_request = requests_history[0] if requests_history else None

    resubmit_form = StudentJoinRequestForm()
    departments, sections = populate_dept_section_choices(resubmit_form)
    if latest_request:
        resubmit_form.register_number.data = latest_request.register_number
        resubmit_form.year_of_study.data = latest_request.year_of_study

    return render_template(
        "student/join_status.html",
        latest_request=latest_request,
        requests_history=requests_history,
        resubmit_form=resubmit_form,
        departments=departments,
        sections=sections,
    )


@student_bp.route("/join-request/resubmit", methods=["POST"])
@pending_student_allowed
def resubmit_join_request():
    user = get_current_user()
    if user.can_access_portal:
        return redirect(url_for("student.dashboard"))

    has_pending = StudentJoinRequest.query.filter_by(
        student_id=user.id, status="pending"
    ).first()
    if has_pending:
        flash(
            "You already have a pending joining request. Your request to join the department and section is waiting for staff approval.",
            "info",
        )
        return redirect(url_for("student.join_status"))

    form = StudentJoinRequestForm()
    populate_dept_section_choices(form)

    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("student.join_status"))

    dept = Department.query.filter_by(id=form.department_id.data, is_active=True).first()
    section = Section.query.filter_by(id=form.section_id.data, is_active=True).first()
    if not dept or not section or section.department_id != dept.id:
        flash("Select an active section belonging to the chosen department.", "danger")
        return redirect(url_for("student.join_status"))

    reg_no = (form.register_number.data or "").strip()
    year = int(form.year_of_study.data)

    user.approval_status = "pending"
    user.is_active = False
    user.student_identifier = reg_no
    user.year_of_study = year
    user.department = dept.code

    db.session.add(
        StudentJoinRequest(
            student_id=user.id,
            department_id=dept.id,
            section_id=section.id,
            register_number=reg_no,
            year_of_study=year,
            status="pending",
        )
    )
    db.session.commit()
    flash(
        "New joining request submitted. Your request to join the department and section is waiting for staff approval.",
        "success",
    )
    return redirect(url_for("student.join_status"))


@student_bp.route("/")
@role_required("student")
def dashboard():
    user = get_current_user()
    now = utcnow()

    search = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "all").strip().lower()
    priority_filter = (request.args.get("priority") or "all").strip().lower()
    sort_by = (request.args.get("sort") or "deadline_asc").strip().lower()
    page = request.args.get("page", 1, type=int)
    per_page = 9

    base_links = (
        db.session.query(Assignment, Submission)
        .join(AssignmentRecipient, AssignmentRecipient.assignment_id == Assignment.id)
        .outerjoin(
            Submission,
            db.and_(
                Submission.assignment_id == Assignment.id,
                Submission.student_id == user.id,
            ),
        )
        .filter(
            AssignmentRecipient.student_id == user.id,
            Assignment.is_archived.is_(False),
        )
    )

    all_rows = base_links.all()
    counts = {
        "total": len(all_rows),
        "pending": 0,
        "submitted": 0,
        "reviewed": 0,
        "overdue": 0,
    }
    upcoming_items = []
    for assignment, submission in all_rows:
        info = compute_effective_status(assignment, submission, now=now)
        if info.effective_status == "pending":
            counts["pending"] += 1
            upcoming_items.append((assignment, submission, info))
        elif info.effective_status == "overdue":
            counts["overdue"] += 1
        elif info.effective_status == "reviewed":
            counts["reviewed"] += 1
            counts["submitted"] += 1
        elif info.effective_status in ("submitted", "late"):
            counts["submitted"] += 1

    upcoming_items.sort(key=lambda item: item[0].deadline)
    upcoming_items = upcoming_items[:5]

    query = (
        db.session.query(Assignment, Submission)
        .join(AssignmentRecipient, AssignmentRecipient.assignment_id == Assignment.id)
        .outerjoin(
            Submission,
            db.and_(
                Submission.assignment_id == Assignment.id,
                Submission.student_id == user.id,
            ),
        )
        .options(joinedload(Assignment.creator))
        .filter(
            AssignmentRecipient.student_id == user.id,
            Assignment.is_archived.is_(False),
        )
    )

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
            db.or_(Submission.id.is_(None), Submission.status == "pending"),
            Assignment.deadline >= now,
        )
    elif status_filter == "overdue":
        query = query.filter(
            db.or_(Submission.id.is_(None), Submission.status == "pending"),
            Assignment.deadline < now,
        )
    elif status_filter == "submitted":
        query = query.filter(Submission.status.in_(["submitted", "reviewed", "late"]))
    elif status_filter == "reviewed":
        query = query.filter(Submission.status == "reviewed")
    elif status_filter == "late":
        query = query.filter(Submission.status == "late")

    if sort_by == "deadline_desc":
        query = query.order_by(Assignment.deadline.desc())
    elif sort_by == "created_desc":
        query = query.order_by(Assignment.created_at.desc())
    else:
        query = query.order_by(Assignment.deadline.asc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    items = [
        (assignment, submission, compute_effective_status(assignment, submission, now=now))
        for assignment, submission in pagination.items
    ]

    return render_template(
        "student_dashboard.html",
        items=items,
        pagination=pagination,
        counts=counts,
        upcoming_items=upcoming_items,
        search=search,
        status_filter=status_filter,
        priority_filter=priority_filter,
        sort_by=sort_by,
        submission_form=SubmissionForm(),
    )


@student_bp.route("/assignments/<int:assignment_id>")
@role_required("student")
def assignment_detail(assignment_id: int):
    user = get_current_user()
    link = AssignmentRecipient.query.filter_by(
        assignment_id=assignment_id, student_id=user.id
    ).first()
    if not link:
        abort(403)

    assignment = db.session.get(Assignment, assignment_id)
    if not assignment or assignment.is_archived:
        abort(404)

    submission = Submission.query.filter_by(
        assignment_id=assignment.id, student_id=user.id
    ).first()
    status_info = compute_effective_status(assignment, submission)

    form = SubmissionForm()
    if submission and submission.submission_text and request.method == "GET":
        form.submission_text.data = submission.submission_text
    if submission and submission.status in ("submitted", "late"):
        form.allow_resubmit.data = "1"

    return render_template(
        "student/assignment_detail.html",
        assignment=assignment,
        submission=submission,
        status_info=status_info,
        form=form,
    )


@student_bp.route("/assignments/<int:assignment_id>/pdf")
@role_required("student")
def download_submission_pdf(assignment_id: int):
    user = get_current_user()
    link = AssignmentRecipient.query.filter_by(
        assignment_id=assignment_id, student_id=user.id
    ).first()
    if not link:
        abort(403)

    submission = Submission.query.filter_by(
        assignment_id=assignment_id, student_id=user.id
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


@student_bp.route("/assignments/<int:assignment_id>/submit", methods=["POST"])
@role_required("student")
def submit_assignment(assignment_id: int):
    user = get_current_user()
    link = AssignmentRecipient.query.filter_by(
        assignment_id=assignment_id, student_id=user.id
    ).first()
    if not link:
        abort(403)

    assignment = db.session.get(Assignment, assignment_id)
    if not assignment or assignment.is_archived:
        abort(404)

    submission = Submission.query.filter_by(
        assignment_id=assignment.id, student_id=user.id
    ).first()

    if submission and submission.status == "reviewed":
        flash("This assignment has already been reviewed and cannot be modified.", "warning")
        return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))

    form = SubmissionForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))

    if (
        submission
        and submission.submitted_at is not None
        and submission.status in ("submitted", "late")
        and form.allow_resubmit.data != "1"
    ):
        flash("You have already submitted this assignment. Use Update Submission to revise it.", "warning")
        return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))

    text_val = (form.submission_text.data or "").strip()
    pdf_file = request.files.get("pdf_file")
    has_new_pdf = bool(pdf_file and pdf_file.filename)
    has_existing_pdf = bool(submission and submission.pdf_path)

    if len(text_val) < 2 and not has_new_pdf and not has_existing_pdf:
        flash("Please enter a submission note (at least 2 characters) or upload a PDF file.", "danger")
        return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))

    pdf_name = pdf_rel = pdf_size = None
    if has_new_pdf:
        pdf_name, pdf_rel, pdf_size, pdf_err = _save_submission_pdf(
            pdf_file, assignment.id, user.id
        )
        if pdf_err:
            flash(pdf_err, "danger")
            return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))

    now = utcnow()
    new_status = "late" if now > assignment.deadline else "submitted"

    if not submission:
        submission = Submission(
            assignment_id=assignment.id,
            student_id=user.id,
        )
        db.session.add(submission)

    was_update = submission.submitted_at is not None
    if text_val:
        submission.submission_text = text_val
    if pdf_rel:
        submission.pdf_filename = pdf_name
        submission.pdf_path = pdf_rel
        submission.pdf_size_bytes = pdf_size
    submission.submitted_at = now
    submission.status = new_status
    db.session.commit()

    if was_update:
        flash("Submission updated successfully.", "success")
    elif new_status == "late":
        flash("Assignment submitted (marked as late since the deadline passed).", "warning")
    else:
        flash("Assignment submitted successfully!", "success")

    next_target = request.form.get("return_to")
    if next_target == "dashboard":
        return redirect(url_for("student.dashboard"))
    return redirect(url_for("student.assignment_detail", assignment_id=assignment.id))
