import re
from flask_wtf import FlaskForm
from wtforms import HiddenField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, ValidationError


def validate_password_strength(form, field):
    password = field.data or ""
    if len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("Password must include at least one letter and one number.")


def _strip(value):
    return value.strip() if isinstance(value, str) else value


class LoginForm(FlaskForm):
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
        "Password",
        validators=[DataRequired(message="Password is required.")],
    )
    selected_role = HiddenField(default="")
    submit = SubmitField("Login")


class RegisterForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[
            DataRequired(message="Full name is required."),
            Length(min=2, max=120, message="Name must be between 2 and 120 characters."),
        ],
    )
    email = StringField(
        "Email Address",
        filters=[_strip],
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=180),
        ],
    )
    register_number = StringField(
        "Register Number",
        filters=[_strip],
        validators=[
            DataRequired(message="Register number is required."),
            Length(min=2, max=64, message="Register number must be between 2 and 64 characters."),
        ],
    )
    department_id = SelectField(
        "Department",
        coerce=int,
        validators=[DataRequired(message="Please select a department.")],
    )
    section_id = SelectField(
        "Section",
        coerce=int,
        validators=[DataRequired(message="Please select a section.")],
    )
    year_of_study = SelectField(
        "Year of Study",
        coerce=int,
        choices=[(1, "1st Year"), (2, "2nd Year"), (3, "3rd Year"), (4, "4th Year")],
        validators=[DataRequired(message="Please select your year of study.")],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Password is required."),
            validate_password_strength,
        ],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(message="Please confirm your password."),
            EqualTo("password", message="Passwords do not match."),
        ],
    )
    submit = SubmitField("Register & Submit Join Request")


class StudentJoinRequestForm(FlaskForm):
    register_number = StringField(
        "Register Number",
        filters=[_strip],
        validators=[
            DataRequired(message="Register number is required."),
            Length(min=2, max=64),
        ],
    )
    department_id = SelectField(
        "Department",
        coerce=int,
        validators=[DataRequired(message="Please select a department.")],
    )
    section_id = SelectField(
        "Section",
        coerce=int,
        validators=[DataRequired(message="Please select a section.")],
    )
    year_of_study = SelectField(
        "Year of Study",
        coerce=int,
        choices=[(1, "1st Year"), (2, "2nd Year"), (3, "3rd Year"), (4, "4th Year")],
        validators=[DataRequired(message="Please select your year of study.")],
    )
    submit = SubmitField("Submit New Joining Request")


class ProfileForm(FlaskForm):
    name = StringField(
        "Full Name",
        filters=[_strip],
        validators=[
            DataRequired(message="Full name is required."),
            Length(min=2, max=120),
        ],
    )
    student_identifier = StringField(
        "Register Number / Student ID",
        filters=[_strip],
        validators=[Optional(), Length(max=64)],
    )
    department = StringField(
        "Department",
        filters=[_strip],
        validators=[Optional(), Length(max=120)],
    )
    submit = SubmitField("Save Profile")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField(
        "Current Password",
        validators=[DataRequired(message="Current password is required.")],
    )
    new_password = PasswordField(
        "New Password",
        validators=[
            DataRequired(message="New password is required."),
            validate_password_strength,
        ],
    )
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(message="Please confirm your new password."),
            EqualTo("new_password", message="Passwords do not match."),
        ],
    )
    submit = SubmitField("Update Password")
