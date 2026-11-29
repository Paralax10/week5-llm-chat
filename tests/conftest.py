import os

# Test-only values. Never use these in production.
os.environ.setdefault("FLASK_SECRET_KEY", "test-only-secret")
os.environ.setdefault("DB_PASSWORD", "test-only-password")
os.environ.setdefault("GIT_SHA", "test-commit")

from app import create_app


def make_test_client():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-only-secret",
            "GIT_SHA": "test-commit",
        }
    )
    return app.test_client()
