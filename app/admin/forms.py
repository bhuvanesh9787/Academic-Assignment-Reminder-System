from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    PasswordField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional
from app.auth.forms import _strip, validate_password_strength


def _upper_strip(value):
    return value.strip().upper() if isinstance(value, str) else value


class DepartmentForm(FlaskForm):
    name = StringField(
        "Department Name",
        filters=[_strip],
        validators=[
            DataRequired(message="Department name is required."),
            Length(min=2, max=120),
        ],
    )
    code = StringField(
        "Department Code",
        filters=[_upper_strip],
        validators=[
            DataRequired(message="Department code is required."),
            Length(min=2, max=20),
        ],
    )
    description = StringField(
        "Description (Optional)",
        filters=[_strip],
        validators=[Optional(), Length(max=255)],
    )
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Department")


class SectionForm(FlaskForm):
    department_id = SelectField(
        "Department",
        coerce=int,
        validators=[DataRequired(message="Department is required.")],
    )
    name = StringField(
        "Section Name",
        filters=[_strip],
        validators=[
            DataRequired(message="Section name is required."),
            Length(min=1, max=50),
        ],
    )
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Section")


class CreateHODForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[DataRequired(message="Full name is required."), Length(min=2, max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=180),
        ],
    )
    department_id = SelectField(
        "Assigned Department",
        coerce=int,
        validators=[DataRequired(message="Department is required.")],
    )
    password = PasswordField(
        "Initial Password",
        validators=[
            DataRequired(message="Initial password is required."),
            validate_password_strength,
        ],
    )
    submit = SubmitField("Create HOD Account")


class EditHODForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[DataRequired(message="Full name is required."), Length(min=2, max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=180),
        ],
    )
    department_id = SelectField(
        "Assigned Department",
        coerce=int,
        validators=[DataRequired(message="Department is required.")],
    )
    submit = SubmitField("Save HOD Changes")


class CreateStaffForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[DataRequired(message="Full name is required."), Length(min=2, max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=180),
        ],
    )
    password = PasswordField(
        "Initial Password",
        validators=[
            DataRequired(message="Initial password is required."),
            validate_password_strength,
        ],
    )
    department_ids = SelectMultipleField(
        "Allocate Departments",
        coerce=int,
        validators=[Optional()],
    )
    section_ids = SelectMultipleField(
        "Allocate Sections",
        coerce=int,
        validators=[Optional()],
    )
    submit = SubmitField("Create Staff Account")


class EditStaffForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[DataRequired(message="Full name is required."), Length(min=2, max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=180),
        ],
    )
    department_ids = SelectMultipleField(
        "Allocate Departments",
        coerce=int,
        validators=[Optional()],
    )
    section_ids = SelectMultipleField(
        "Allocate Sections",
        coerce=int,
        validators=[Optional()],
    )
    submit = SubmitField("Save Staff & Allocations")


class ResetPasswordForm(FlaskForm):
    new_password = PasswordField(
        "New Password",
        validators=[
            DataRequired(message="New password is required."),
            validate_password_strength,
        ],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(message="Please confirm the new password."),
            EqualTo("new_password", message="Passwords do not match."),
        ],
    )
    submit = SubmitField("Reset Password")
