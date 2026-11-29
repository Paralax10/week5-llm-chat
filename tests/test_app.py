
import pymysql
import requests

from tests.conftest import make_test_client


def test_health_returns_commit():
    client = make_test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "status": "ok",
        "commit": "test-commit",
    }


def test_home_page_loads():
    client = make_test_client()

    response = client.get("/")

    assert response.status_code == 200
    assert b"Local AI Chat" in response.data


def test_empty_message_is_rejected():
    client = make_test_client()

    response = client.post(
        "/api/chat",
        json={"message": "   "},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "Message cannot be empty"


def test_invalid_request_is_rejected():
    client = make_test_client()

    response = client.post("/api/chat", json=[])

    assert response.status_code == 400


def test_chat_uses_mocked_database_and_ollama(monkeypatch):
    """Test a complete chat request without MariaDB or Ollama."""
    inserted_rows = []
    ollama_request = {}

    class FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, params=None):
            pass

        def fetchall(self):
            return []

        def executemany(self, query, rows):
            inserted_rows.extend(rows)

    class FakeConnection:
        def cursor(self):
            return FakeCursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    class FakeOllamaResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "message": {
                    "content": "This is a mocked AI response."
                }
            }

    def fake_database_connect(**kwargs):
        assert kwargs["database"] == "chatapp"
        return FakeConnection()

    def fake_ollama_post(url, json, timeout):
        ollama_request["url"] = url
        ollama_request["payload"] = json
        ollama_request["timeout"] = timeout
        return FakeOllamaResponse()

    monkeypatch.setattr(
        pymysql, "connect", fake_database_connect
    )
    monkeypatch.setattr(
        requests, "post", fake_ollama_post
    )

    client = make_test_client()

    response = client.post(
        "/api/chat",
        json={"message": "Hello, AI!"},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "reply": "This is a mocked AI response."
    }

    # Verify that the application sent a request to Ollama.
    assert ollama_request["url"].endswith("/api/chat")
    assert ollama_request["payload"]["messages"][-1] == {
        "role": "user",
        "content": "Hello, AI!",
    }

    # Verify that both messages were saved to the database.
    assert len(inserted_rows) == 2
    assert inserted_rows[0][1:] == ("user", "Hello, AI!")
    assert inserted_rows[1][1:] == (
        "assistant",
        "This is a mocked AI response.",
    )
def test_documentation_page_loads():
    client = make_test_client()

    response = client.get("/documentation")

    assert response.status_code == 200
    assert b"CI/CD and Self-Hosted LLM Chat" in response.data
    assert b"Architecture and request path" in response.data


def test_ci_failure_demo():
    """Temporary test proving that CI blocks a failing deployment."""
    assert 1 == 2
