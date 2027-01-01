import os

from sqlalchemy import URL


def _flag(name, default):
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def load_config():
    secret = os.environ.get("SECRET_KEY", "").strip()
    if not secret:
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")
    return {
        "SECRET_KEY": secret,
        "SQLALCHEMY_DATABASE_URI": URL.create(
            "mysql+pymysql",
            username=os.environ.get("DB_USER", "root"),
            password=os.environ.get("DB_PASSWORD", ""),
            host=os.environ.get("DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("DB_PORT", "3306")),
            database=os.environ.get("DB_NAME", "knowledge_base"),
            query={"charset": "utf8mb4"},
        ),
        # MySQL drops idle connections, so check them before use.
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True, "pool_recycle": 1800},
        "ALLOW_REGISTRATION": _flag("ALLOW_REGISTRATION", "true"),
        "SESSION_COOKIE_SECURE": _flag("SESSION_COOKIE_SECURE", "false"),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        # Tokens last as long as the session; otherwise autosave would start
        # failing once an editor tab had been open for an hour.
        "WTF_CSRF_TIME_LIMIT": None,
        # Pasted images are stored inside the document.
        "MAX_CONTENT_LENGTH": 16 * 1024 * 1024,
    }
