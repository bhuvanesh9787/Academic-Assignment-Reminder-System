from functools import wraps
from flask import abort, flash, g, redirect, request, session, url_for
from app.extensions import db
from app.models import User


def get_current_user() -> User | None:
    uid = session.get("user_id")
    if not uid:
        g.pop("current_user", None)
        g.pop("_current_user_id", None)
        return None
    if getattr(g, "_current_user_id", None) == uid and hasattr(g, "current_user"):
        return g.current_user
    user = db.session.get(User, uid)
    if not user or (not user.can_access_portal and not user.can_view_join_status):
        session.clear()
        g.pop("current_user", None)
        g.pop("_current_user_id", None)
        return None
    g.current_user = user
    g._current_user_id = uid
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def role_required(*roles: str):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if user.role not in roles:
                abort(403)
            if not user.can_access_portal:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def pending_student_allowed(view):
    """Allow authenticated students (even pending/rejected) to view their join status."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        if user.role != "student" or user.is_suspended:
            abort(403)
        return view(*args, **kwargs)

    return wrapped
