import os
import click
from datetime import datetime, timezone
from flask import Flask, render_template
from config import config_by_name
from app.extensions import csrf, db, mail, migrate


def create_app(config_name: str | None = None) -> Flask:
    env_name = config_name or os.getenv("FLASK_ENV", "development")
    cfg_class = config_by_name.get(env_name, config_by_name["development"])

    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(cfg_class)

    if env_name == "production":
        secret = app.config.get("SECRET_KEY", "")
        if not secret or secret == "dev-insecure-fallback-change-me":
            raise RuntimeError("FLASK_SECRET_KEY must be set in production.")
        if not os.getenv("DATABASE_URL"):
            raise RuntimeError("DATABASE_URL must be configured in production.")

    db.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)
    csrf.init_app(app)

    from app.admin import admin_bp
    from app.auth import auth_bp
    from app.hod import hod_bp
    from app.staff import staff_bp
    from app.student import student_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(hod_bp)

    from app.auth.decorators import get_current_user
    from app.utils.datetime_utils import (
        format_datetime_local_input,
        format_local_dt,
        utc_isoformat_z,
    )

    app.jinja_env.filters["local_dt"] = format_local_dt
    app.jinja_env.filters["local_input_dt"] = format_datetime_local_input
    app.jinja_env.filters["utc_iso"] = utc_isoformat_z

    @app.context_processor
    def inject_globals():
        from app.models import (
            Assignment,
            AssignmentRecipient,
            StudentJoinRequest,
            Submission,
            User,
            utcnow,
        )

        user = get_current_user()
        nav_alert_count = 0
        nav_alert_label = "No pending alerts"
        nav_alert_url = "#"

        if user:
            now = utcnow()
            if user.role == "student":
                if not user.can_access_portal:
                    nav_alert_count = 1
                    nav_alert_label = "Joining request status"
                    nav_alert_url = "/student/join-status"
                else:
                    nav_alert_count = (
                        db.session.query(Assignment)
                        .join(
                            AssignmentRecipient,
                            AssignmentRecipient.assignment_id == Assignment.id,
                        )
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
                            db.or_(Submission.id.is_(None), Submission.status == "pending"),
                        )
                        .count()
                    )
                    nav_alert_label = f"{nav_alert_count} pending assignment(s)"
                    nav_alert_url = "/student/?status=pending"
            elif user.role == "staff":
                sub_count = (
                    db.session.query(Submission)
                    .join(Assignment, Assignment.id == Submission.assignment_id)
                    .filter(
                        Assignment.created_by_id == user.id,
                        Assignment.is_archived.is_(False),
                        Submission.status.in_(["submitted", "late"]),
                    )
                    .count()
                )
                sec_ids = user.assigned_section_ids
                join_count = (
                    StudentJoinRequest.query.filter(
                        StudentJoinRequest.status == "pending",
                        StudentJoinRequest.section_id.in_(sec_ids),
                    ).count()
                    if sec_ids
                    else 0
                )
                nav_alert_count = sub_count + join_count
                nav_alert_label = f"{join_count} join request(s), {sub_count} submission(s)"
                nav_alert_url = (
                    "/staff/join-requests" if join_count > 0 else "/staff/?status=all"
                )
            elif user.role == "hod":
                from app.hod.routes import _hod_assignment_query, _resolve_hod_department

                dept = _resolve_hod_department(user)
                assign_ids = [
                    a.id
                    for a in _hod_assignment_query(dept)
                    .filter(Assignment.is_archived.is_(False))
                    .all()
                ]
                if assign_ids:
                    nav_alert_count = (
                        db.session.query(Submission)
                        .join(Assignment, Assignment.id == Submission.assignment_id)
                        .filter(
                            Assignment.id.in_(assign_ids),
                            Submission.status == "pending",
                            Assignment.deadline < now,
                        )
                        .count()
                    )
                nav_alert_label = f"{nav_alert_count} overdue department submission(s)"
                nav_alert_url = "/hod/assignments?status=overdue"
            elif user.role == "admin":
                overdue_count = (
                    db.session.query(Submission)
                    .join(Assignment, Assignment.id == Submission.assignment_id)
                    .filter(
                        Assignment.is_archived.is_(False),
                        Submission.status == "pending",
                        Assignment.deadline < now,
                    )
                    .count()
                )
                pending_joins = StudentJoinRequest.query.filter_by(status="pending").count()
                nav_alert_count = overdue_count + pending_joins
                nav_alert_label = (
                    f"{pending_joins} pending join request(s), {overdue_count} overdue submission(s)"
                )
                nav_alert_url = "/admin/assignments?status=overdue"

        return {
            "current_user": user,
            "current_year": datetime.now(timezone.utc).year,
            "app_timezone": app.config.get("APP_TIMEZONE", "UTC"),
            "nav_alert_count": nav_alert_count,
            "nav_alert_label": nav_alert_label,
            "nav_alert_url": nav_alert_url,
        }

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    @app.cli.command("create-admin")
    @click.option("--name", prompt="Admin Full Name", help="Full name of the Admin account.")
    @click.option("--email", prompt="Admin Email", help="Unique email for the Admin account.")
    @click.option(
        "--password",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="Strong password (min 8 chars, letter + number).",
    )
    def create_admin_command(name: str, email: str, password: str):
        """Create a college-level Admin account securely via CLI."""
        from app.models import AdminAuditLog, User

        normalized = User.normalize_email(email)
        if (
            len(password) < 8
            or not any(c.isalpha() for c in password)
            or not any(c.isdigit() for c in password)
        ):
            raise click.ClickException(
                "Password must be at least 8 characters and include a letter and a number."
            )
        if User.query.filter_by(email=normalized).first():
            raise click.ClickException(f"A user with email {normalized} already exists.")

        admin = User(
            name=name.strip(),
            email=normalized,
            role="admin",
            department="Administration",
            approval_status="approved",
            is_suspended=False,
            is_active=True,
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.flush()
        db.session.add(
            AdminAuditLog(
                actor_id=admin.id,
                action="admin.cli_create",
                target_type="user",
                target_id=admin.id,
                details=f"Initial Admin account created via CLI: {admin.email}",
            )
        )
        db.session.commit()
        click.echo(f"Created Admin account: {admin.email}")

    @app.cli.command("create-hod")
    @click.option("--name", prompt="HOD Full Name", help="Full name of the HOD account.")
    @click.option("--email", prompt="HOD Email", help="Unique email for the HOD account.")
    @click.option(
        "--password",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="Strong password (min 8 chars, letter + number).",
    )
    @click.option("--department", default="IT", help="Department code or name.")
    def create_hod_command(name: str, email: str, password: str, department: str):
        """Create an initial HOD account linked to a department."""
        from app.models import Department, User

        normalized = User.normalize_email(email)
        if (
            len(password) < 8
            or not any(c.isalpha() for c in password)
            or not any(c.isdigit() for c in password)
        ):
            raise click.ClickException(
                "Password must be at least 8 characters and include a letter and a number."
            )
        if User.query.filter_by(email=normalized).first():
            raise click.ClickException(f"A user with email {normalized} already exists.")

        dept_input = (department or "").strip()
        dept_obj = None
        if dept_input:
            dept_obj = Department.query.filter(
                db.or_(
                    db.func.lower(Department.code) == dept_input.lower(),
                    db.func.lower(Department.name) == dept_input.lower(),
                )
            ).first()

        hod = User(
            name=name.strip(),
            email=normalized,
            role="hod",
            department=dept_obj.code if dept_obj else (dept_input or None),
            department_id=dept_obj.id if dept_obj else None,
            approval_status="approved",
            is_suspended=False,
            is_active=True,
        )
        hod.set_password(password)
        db.session.add(hod)
        db.session.commit()
        click.echo(f"Created HOD account: {hod.email}")

    @app.cli.command("seed-academics")
    def seed_academics_command():
        """Idempotently seed standard college departments and sections."""
        from app.models import Department, Section

        catalog = [
            ("Information Technology", "IT", ["IT-A", "IT-B", "IT-C"]),
            ("Computer Science and Engineering", "CSE", ["CSE-A", "CSE-B", "CSE-C"]),
            ("Electronics and Communication Engineering", "ECE", ["ECE-A", "ECE-B"]),
            ("Electrical and Electronics Engineering", "EEE", ["EEE-A", "EEE-B"]),
            ("Mechanical Engineering", "MECH", ["MECH-A", "MECH-B"]),
            ("Artificial Intelligence and Data Science", "AI & DS", ["AI&DS-A", "AI&DS-B"]),
        ]
        created_depts = 0
        created_secs = 0
        for d_name, d_code, sec_names in catalog:
            dept = Department.query.filter(
                db.or_(
                    db.func.lower(Department.code) == d_code.lower(),
                    db.func.lower(Department.name) == d_name.lower(),
                )
            ).first()
            if not dept:
                dept = Department(name=d_name, code=d_code, is_active=True)
                db.session.add(dept)
                db.session.flush()
                created_depts += 1
            for s_name in sec_names:
                sec = Section.query.filter_by(department_id=dept.id, name=s_name).first()
                if not sec:
                    db.session.add(Section(department_id=dept.id, name=s_name, is_active=True))
                    created_secs += 1
        db.session.commit()
        click.echo(f"Seeded {created_depts} department(s) and {created_secs} section(s).")

    @app.cli.command("process-reminders")
    def process_reminders_command():
        """Process all pending due reminders from the SQL reminder queue."""
        from app.services.reminder_service import process_due_reminders

        stats = process_due_reminders()
        click.echo(
            f"Processed reminders -> sent={stats['sent']}, skipped={stats['skipped']}, failed={stats['failed']}"
        )

    from app.services.reminder_service import init_scheduler
    init_scheduler(app)

    return app
