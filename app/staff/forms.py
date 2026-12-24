from flask_wtf import FlaskForm
from wtforms import SelectField, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional
from app.auth.forms import _strip


class AssignmentForm(FlaskForm):
    title = StringField(
        "Title",
        filters=[_strip],
        validators=[DataRequired(message="Title is required."), Length(min=2, max=200)],
    )
    subject = StringField(
        "Subject / Course (Optional)",
        filters=[_strip],
        validators=[Optional(), Length(max=120)],
    )
    section_id = SelectField(
        "Department / Section (Optional)",
        coerce=int,
        validators=[Optional()],
    )
    priority = SelectField(
        "Priority",
        choices=[("low", "Low"), ("medium", "Medium"), ("high", "High")],
        default="medium",
    )
    description = TextAreaField(
        "Description",
        filters=[_strip],
        validators=[
            DataRequired(message="Description is required."),
            Length(min=4, max=5000, message="Description must be between 4 and 5000 characters."),
        ],
    )
    deadline = StringField(
        "Deadline",
        filters=[_strip],
        validators=[DataRequired(message="Deadline is required.")],
    )
    recipient_ids = SelectMultipleField(
        "Assign To Students",
        coerce=int,
        validators=[DataRequired(message="Select at least one active student.")],
    )
    submit = SubmitField("Save Assignment")


class SubmissionReviewForm(FlaskForm):
    status = SelectField(
        "Submission Status",
        choices=[
            ("reviewed", "Reviewed"),
            ("submitted", "Submitted"),
            ("late", "Late"),
            ("pending", "Pending (Request Resubmission)"),
        ],
        default="reviewed",
    )
    feedback = TextAreaField(
        "Staff Feedback",
        filters=[_strip],
        validators=[Optional(), Length(max=3000)],
    )
    submit = SubmitField("Save Review")


class RejectJoinRequestForm(FlaskForm):
    reason = TextAreaField(
        "Rejection Reason",
        filters=[_strip],
        validators=[
            DataRequired(message="Please provide a rejection reason."),
            Length(min=3, max=500),
        ],
    )
    submit = SubmitField("Reject Request")
