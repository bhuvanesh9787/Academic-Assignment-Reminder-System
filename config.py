import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_reminder_hours(raw: str | None) -> list[float]:
    if not raw:
        return [24.0, 1.0]
    hours: list[float] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            val = float(part)
            if val > 0:
                hours.append(val)
        except ValueError:
            continue
    return hours or [24.0, 1.0]


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or "dev-insecure-fallback-change-me"
    SQLALCHEMY_DATABASE_URI = (
        os.getenv("DATABASE_URL")
        or f"sqlite:///{(BASE_DIR / 'instance' / 'app_dev.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = _parse_bool(os.getenv("MAIL_USE_TLS"), default=True)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME") or None
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD") or None
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or MAIL_USERNAME

    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "UTC")
    REMINDER_INTERVALS_HOURS = _parse_reminder_hours(
        os.getenv("REMINDER_INTERVALS_HOURS")
    )
    PER_PAGE = int(os.getenv("ITEMS_PER_PAGE", "10"))
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "uploads" / "submissions")
    MAX_PDF_SIZE_BYTES = int(os.getenv("MAX_PDF_SIZE_BYTES", str(10 * 1024 * 1024)))
    MAX_CONTENT_LENGTH = MAX_PDF_SIZE_BYTES + (2 * 1024 * 1024)


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    MAIL_SUPPRESS_SEND = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
