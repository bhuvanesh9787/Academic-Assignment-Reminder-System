"""One-time safe SQLite-to-MySQL data import script.

Reads legacy `instance/database.db` in read-only mode without deleting or altering it,
validates users and assignments, hashes plaintext passwords, and inserts non-duplicate
records into the configured SQLAlchemy database (MySQL via DATABASE_URL).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Assignment, AssignmentRecipient, Submission, User, utcnow  # noqa: E402


def parse_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return None


def import_sqlite(sqlite_path: Path, dry_run: bool = False) -> None:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite file not found: {sqlite_path}")

    app = create_app()
    conn = sqlite3.connect(f"file:{sqlite_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    stats = {
        "users_imported": 0,
        "users_skipped": 0,
        "assignments_imported": 0,
        "assignments_skipped": 0,
        "warnings": [],
    }

    with app.app_context():
        user_rows = conn.execute("SELECT id, name, email, password, role FROM user").fetchall()
        for row in user_rows:
            email = User.normalize_email(row["email"])
            role = (row["role"] or "student").strip().lower()
            if not email or role not in User.VALID_ROLES:
                stats["warnings"].append(f"Skipped invalid user row id={row['id']} role={row['role']}")
                stats["users_skipped"] += 1
                continue

            if User.query.filter_by(email=email).first():
                stats["users_skipped"] += 1
                continue

            user = User(
                name=(row["name"] or email.split("@")[0]).strip(),
                email=email,
                role=role,
                is_active=True,
            )
            raw_pw = row["password"] or "ChangeMe123"
            if raw_pw.startswith(("scrypt:", "pbkdf2:")):
                user.password_hash = raw_pw
            else:
                user.set_password(raw_pw)
            db.session.add(user)
            stats["users_imported"] += 1

        if not dry_run:
            db.session.flush()

        assignment_rows = conn.execute(
            "SELECT id, title, description, deadline, assigned_by, assigned_to, created_at FROM assignment"
        ).fetchall()

        fallback_staff = User.query.filter_by(role="staff").first()

        for row in assignment_rows:
            title = (row["title"] or "").strip()
            deadline = parse_dt(row["deadline"])
            created_at = parse_dt(row["created_at"]) or utcnow()
            if not title or not deadline:
                stats["warnings"].append(f"Skipped invalid assignment row id={row['id']}")
                stats["assignments_skipped"] += 1
                continue

            assigned_by_raw = (row["assigned_by"] or "").strip()
            creator = User.query.filter(
                User.role.in_(["staff", "hod"]),
                db.or_(
                    User.email == User.normalize_email(assigned_by_raw),
                    User.name == assigned_by_raw,
                ),
            ).first()
            if not creator:
                creator = fallback_staff
            if not creator:
                stats["warnings"].append(
                    f"Skipped assignment '{title}': no matching staff creator for '{assigned_by_raw}'."
                )
                stats["assignments_skipped"] += 1
                continue

            recipient_email = User.normalize_email(row["assigned_to"])
            student = User.query.filter_by(email=recipient_email, role="student").first()
            if not student:
                stats["warnings"].append(
                    f"Skipped assignment '{title}': student '{recipient_email}' not found."
                )
                stats["assignments_skipped"] += 1
                continue

            existing = Assignment.query.filter_by(
                title=title, created_by_id=creator.id, deadline=deadline
            ).first()
            if existing:
                stats["assignments_skipped"] += 1
                continue

            assignment = Assignment(
                title=title,
                description=(row["description"] or "").strip() or "Imported legacy assignment.",
                created_by_id=creator.id,
                created_at=created_at,
                deadline=deadline,
                priority="medium",
            )
            db.session.add(assignment)
            if not dry_run:
                db.session.flush()
                db.session.add(
                    AssignmentRecipient(assignment_id=assignment.id, student_id=student.id)
                )
                db.session.add(
                    Submission(
                        assignment_id=assignment.id,
                        student_id=student.id,
                        status="pending",
                    )
                )
            stats["assignments_imported"] += 1

        if dry_run:
            db.session.rollback()
            print("[DRY RUN] No changes committed.")
        else:
            db.session.commit()

    conn.close()
    print("SQLite-to-SQL Migration Summary:")
    print(f"  Users imported:       {stats['users_imported']}")
    print(f"  Users skipped:        {stats['users_skipped']}")
    print(f"  Assignments imported: {stats['assignments_imported']}")
    print(f"  Assignments skipped:  {stats['assignments_skipped']}")
    if stats["warnings"]:
        print("  Warnings:")
        for w in stats["warnings"]:
            print(f"    - {w}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import legacy SQLite data into target SQL DB.")
    parser.add_argument(
        "--sqlite-path",
        default=str(ROOT_DIR / "instance" / "database.db"),
        help="Path to legacy SQLite database.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate without committing.")
    args = parser.parse_args()
    import_sqlite(Path(args.sqlite_path), dry_run=args.dry_run)
