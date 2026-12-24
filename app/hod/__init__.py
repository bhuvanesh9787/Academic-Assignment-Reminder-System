from flask import Blueprint

hod_bp = Blueprint("hod", __name__, url_prefix="/hod")

from app.hod import routes  # noqa: E402, F401
