import os


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY")

    DB_UNIX_SOCKET = os.environ.get(
        "DB_UNIX_SOCKET", "/run/mysqld/mysqld.sock"
    )
    DB_NAME = os.environ.get("DB_NAME", "chatapp")
    DB_USER = os.environ.get("DB_USER", "chatapp")
    DB_PASSWORD = os.environ.get("DB_PASSWORD")

    OLLAMA_URL = os.environ.get(
        "OLLAMA_URL", "http://127.0.0.1:11434"
    ).rstrip("/")
    OLLAMA_MODEL = os.environ.get(
        "OLLAMA_MODEL", "qwen3.5:0.8b"
    )

    OLLAMA_TIMEOUT = 180
    HISTORY_LIMIT = int(os.environ.get("HISTORY_LIMIT", "10"))
    MAX_CONTENT_LENGTH = 16 * 1024
    MAX_MESSAGE_LENGTH = 4000

    GIT_SHA = os.environ.get("GIT_SHA", "development")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", "false").lower()
        == "true"
    )
    SESSION_COOKIE_PATH = "/viikko5"
    SESSION_REFRESH_EACH_REQUEST = False
