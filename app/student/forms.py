from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import HiddenField, SubmitField, TextAreaField
from wtforms.validators import Length, Optional
from app.auth.forms import _strip


class SubmissionForm(FlaskForm):
    submission_text = TextAreaField(
        "Submission Note / Response",
        filters=[_strip],
        validators=[
            Optional(),
            Length(max=5000, message="Submission note cannot exceed 5000 characters."),
        ],
    )
    pdf_file = FileField(
        "PDF Attachment (Optional, max 10 MB)",
        validators=[FileAllowed(["pdf"], "Only PDF files (.pdf) are allowed.")],
    )
    allow_resubmit = HiddenField(default="0")
    submit = SubmitField("Submit Assignment")
