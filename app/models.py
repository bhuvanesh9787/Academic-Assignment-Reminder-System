from datetime import datetime, timezone
from werkzeug.security import check_password_hash, generate_password_hash
from app.extensions import db


def utcnow() -> datetime:
    """Return a naive UTC datetime for consistent SQL storage across MySQL and SQLite."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    sections = db.relationship(
        "Section",
        back_populates="department",
        order_by="Section.name.asc()",
    )
    users = db.relationship(
        "User",
        foreign_keys="User.department_id",
        back_populates="department_obj",
    )
    staff_assignments = db.relationship(
        "StaffDepartmentAssignment",
        back_populates="department",
        cascade="all, delete-orphan",
    )
    assignments = db.relationship(
        "Assignment",
        foreign_keys="Assignment.department_id",
        back_populates="department",
    )

    def __repr__(self) -> str:
        return f"<Department id={self.id} code={self.code}>"


class Section(db.Model):
    __tablename__ = "sections"
    __table_args__ = (
        db.UniqueConstraint("department_id", "name", name="uq_section_department_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(50), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    department = db.relationship("Department", back_populates="sections")
    students = db.relationship(
        "User",
        foreign_keys="User.section_id",
        back_populates="section_obj",
    )
    staff_assignments = db.relationship(
        "StaffSectionAssignment",
        back_populates="section",
        cascade="all, delete-orphan",
    )
    assignments = db.relationship(
        "Assignment",
        foreign_keys="Assignment.section_id",
        back_populates="section",
    )

    def __repr__(self) -> str:
        return f"<Section id={self.id} name={self.name}>"


class User(db.Model):
    __tablename__ = "users"

    VALID_ROLES = ("student", "staff", "hod", "admin")
    APPROVAL_STATUSES = ("pending", "approved", "rejected")

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(
        db.Enum("student", "staff", "hod", "admin", name="user_role_enum"),
        nullable=False,
        default="student",
        index=True,
    )
    student_identifier = db.Column(db.String(64), nullable=True)
    department = db.Column(db.String(120), nullable=True)
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    section_id = db.Column(
        db.Integer,
        db.ForeignKey("sections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    year_of_study = db.Column(db.Integer, nullable=True)
    approval_status = db.Column(
        db.Enum("pending", "approved", "rejected", name="user_approval_status_enum"),
        nullable=False,
        default="approved",
        index=True,
    )
    is_suspended = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    department_obj = db.relationship(
        "Department", foreign_keys=[department_id], back_populates="users"
    )
    section_obj = db.relationship(
        "Section", foreign_keys=[section_id], back_populates="students"
    )
    staff_departments = db.relationship(
        "StaffDepartmentAssignment",
        foreign_keys="StaffDepartmentAssignment.staff_id",
        back_populates="staff",
        cascade="all, delete-orphan",
    )
    staff_sections = db.relationship(
        "StaffSectionAssignment",
        foreign_keys="StaffSectionAssignment.staff_id",
        back_populates="staff",
        cascade="all, delete-orphan",
    )
    join_requests = db.relationship(
        "StudentJoinRequest",
        foreign_keys="StudentJoinRequest.student_id",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="StudentJoinRequest.created_at.desc()",
    )

    created_assignments = db.relationship(
        "Assignment",
        foreign_keys="Assignment.created_by_id",
        back_populates="creator",
        cascade="all, delete-orphan",
    )
    assigned_links = db.relationship(
        "AssignmentRecipient",
        foreign_keys="AssignmentRecipient.student_id",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    submissions = db.relationship(
        "Submission",
        foreign_keys="Submission.student_id",
        back_populates="student",
        cascade="all, delete-orphan",
    )

    @staticmethod
    def normalize_email(email: str) -> str:
        return (email or "").strip().lower()

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        if not self.password_hash or not password:
            return False
        return check_password_hash(self.password_hash, password)

    @property
    def can_access_portal(self) -> bool:
        if not self.is_active or self.is_suspended:
            return False
        if self.role == "student" and self.approval_status != "approved":
            return False
        return True

    @property
    def can_view_join_status(self) -> bool:
        return (
            self.role == "student"
            and not self.is_suspended
            and self.approval_status in ("pending", "rejected")
        )

    @property
    def assigned_department_ids(self) -> set[int]:
        ids = {link.department_id for link in self.staff_departments}
        ids.update(link.department_id for link in self.staff_sections)
        return ids

    @property
    def assigned_section_ids(self) -> set[int]:
        return {link.section_id for link in self.staff_sections}

    def __repr__(self) -> str:
        return f"<User id={self.id} role={self.role}>"


class StaffDepartmentAssignment(db.Model):
    __tablename__ = "staff_department_assignments"
    __table_args__ = (
        db.UniqueConstraint("staff_id", "department_id", name="uq_staff_department"),
    )

    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    staff = db.relationship(
        "User", foreign_keys=[staff_id], back_populates="staff_departments"
    )
    department = db.relationship("Department", back_populates="staff_assignments")
    assigned_by = db.relationship("User", foreign_keys=[assigned_by_id])


class StaffSectionAssignment(db.Model):
    __tablename__ = "staff_section_assignments"
    __table_args__ = (
        db.UniqueConstraint("staff_id", "section_id", name="uq_staff_section"),
    )

    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section_id = db.Column(
        db.Integer,
        db.ForeignKey("sections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    staff = db.relationship(
        "User", foreign_keys=[staff_id], back_populates="staff_sections"
    )
    department = db.relationship("Department")
    section = db.relationship("Section", back_populates="staff_assignments")
    assigned_by = db.relationship("User", foreign_keys=[assigned_by_id])


class StudentJoinRequest(db.Model):
    __tablename__ = "student_join_requests"

    VALID_STATUSES = ("pending", "approved", "rejected")

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    section_id = db.Column(
        db.Integer,
        db.ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    register_number = db.Column(db.String(64), nullable=False, index=True)
    year_of_study = db.Column(db.Integer, nullable=False)
    status = db.Column(
        db.Enum("pending", "approved", "rejected", name="join_request_status_enum"),
        nullable=False,
        default="pending",
        index=True,
    )
    reviewed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewed_at = db.Column(db.DateTime, nullable=True)
    rejection_reason = db.Column(db.String(500), nullable=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    student = db.relationship(
        "User", foreign_keys=[student_id], back_populates="join_requests"
    )
    department = db.relationship("Department")
    section = db.relationship("Section")
    reviewer = db.relationship("User", foreign_keys=[reviewed_by_id])
    approval_logs = db.relationship(
        "StudentApprovalLog",
        back_populates="join_request",
        cascade="all, delete-orphan",
    )


class StudentApprovalLog(db.Model):
    __tablename__ = "student_approval_logs"

    id = db.Column(db.Integer, primary_key=True)
    join_request_id = db.Column(
        db.Integer,
        db.ForeignKey("student_join_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    staff_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    section_id = db.Column(
        db.Integer,
        db.ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    decision = db.Column(
        db.Enum("approved", "rejected", name="approval_decision_enum"),
        nullable=False,
        index=True,
    )
    reason = db.Column(db.String(500), nullable=True)
    decided_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    join_request = db.relationship("StudentJoinRequest", back_populates="approval_logs")
    student = db.relationship("User", foreign_keys=[student_id])
    staff = db.relationship("User", foreign_keys=[staff_id])
    department = db.relationship("Department")
    section = db.relationship("Section")


class AdminAuditLog(db.Model):
    __tablename__ = "admin_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action = db.Column(db.String(80), nullable=False, index=True)
    target_type = db.Column(db.String(50), nullable=False)
    target_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    actor = db.relationship("User", foreign_keys=[actor_id])


class Assignment(db.Model):
    __tablename__ = "assignments"

    VALID_PRIORITIES = ("low", "medium", "high")

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    section_id = db.Column(
        db.Integer,
        db.ForeignKey("sections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    deadline = db.Column(db.DateTime, nullable=False, index=True)
    priority = db.Column(
        db.Enum("low", "medium", "high", name="assignment_priority_enum"),
        nullable=False,
        default="medium",
    )
    subject = db.Column(db.String(120), nullable=True, index=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    creator = db.relationship(
        "User", foreign_keys=[created_by_id], back_populates="created_assignments"
    )
    department = db.relationship(
        "Department", foreign_keys=[department_id], back_populates="assignments"
    )
    section = db.relationship(
        "Section", foreign_keys=[section_id], back_populates="assignments"
    )
    recipients = db.relationship(
        "AssignmentRecipient",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )
    submissions = db.relationship(
        "Submission",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )
    reminders = db.relationship(
        "ReminderLog",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )


class AssignmentRecipient(db.Model):
    __tablename__ = "assignment_recipients"
    __table_args__ = (
        db.UniqueConstraint("assignment_id", "student_id", name="uq_assignment_recipient"),
    )

    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    assignment = db.relationship("Assignment", back_populates="recipients")
    student = db.relationship("User", foreign_keys=[student_id], back_populates="assigned_links")


class Submission(db.Model):
    __tablename__ = "submissions"
    __table_args__ = (
        db.UniqueConstraint("assignment_id", "student_id", name="uq_submission_assignment_student"),
    )

    VALID_STATUSES = ("pending", "submitted", "reviewed", "late")

    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submission_text = db.Column(db.Text, nullable=True)
    pdf_filename = db.Column(db.String(255), nullable=True)
    pdf_path = db.Column(db.String(500), nullable=True)
    pdf_size_bytes = db.Column(db.Integer, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(
        db.Enum("pending", "submitted", "reviewed", "late", name="submission_status_enum"),
        nullable=False,
        default="pending",
        index=True,
    )
    feedback = db.Column(db.Text, nullable=True)
    reviewed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    assignment = db.relationship("Assignment", back_populates="submissions")
    student = db.relationship("User", foreign_keys=[student_id], back_populates="submissions")
    reviewer = db.relationship("User", foreign_keys=[reviewed_by_id])


class ReminderLog(db.Model):
    __tablename__ = "reminder_logs"
    __table_args__ = (
        db.UniqueConstraint(
            "assignment_id",
            "student_id",
            "reminder_type",
            name="uq_reminder_assignment_student_type",
        ),
    )

    VALID_STATUSES = ("pending", "sent", "failed")

    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reminder_type = db.Column(db.String(40), nullable=False)
    scheduled_at = db.Column(db.DateTime, nullable=False, index=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(
        db.Enum("pending", "sent", "failed", name="reminder_status_enum"),
        nullable=False,
        default="pending",
        index=True,
    )
    error_message = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    assignment = db.relationship("Assignment", back_populates="reminders")
    student = db.relationship("User", foreign_keys=[student_id])
