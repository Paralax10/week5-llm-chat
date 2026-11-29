import logging
import uuid

import pymysql
import requests
from flask import (
    Flask,
    current_app,
    jsonify,
    render_template,
    request,
    session,
)
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("FLASK_SECRET_KEY is not configured")

    if not app.config.get("DB_PASSWORD") and not app.testing:
        raise RuntimeError("DB_PASSWORD is not configured")

    # Trust forwarded headers from our single local Nginx proxy.
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
        x_prefix=1,
    )

    def conversation_id():
        """Return the UUID belonging to this browser session."""
        if "conversation_id" not in session:
            session["conversation_id"] = str(uuid.uuid4())

        return session["conversation_id"]

    def get_db_connection():
        """Connect to MariaDB through its local Unix socket."""
        return pymysql.connect(
            unix_socket=current_app.config["DB_UNIX_SOCKET"],
            user=current_app.config["DB_USER"],
            password=current_app.config["DB_PASSWORD"],
            database=current_app.config["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5,
            read_timeout=10,
            write_timeout=10,
            autocommit=False,
        )

    def read_messages(session_id):
        """Read all messages belonging to one browser session."""
        connection = get_db_connection()

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT role, content, created_at
                    FROM messages
                    WHERE session_id = %s
                    ORDER BY id ASC
                    """,
                    (session_id,),
                )
                rows = cursor.fetchall()

            return [
                {
                    "role": row["role"],
                    "content": row["content"],
                    "created_at": row["created_at"].isoformat(
                        sep=" ", timespec="seconds"
                    ),
                }
                for row in rows
            ]
        finally:
            connection.close()

    def read_history(session_id):
        """Read the most recent messages for the model's context."""
        connection = get_db_connection()

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT role, content
                    FROM messages
                    WHERE session_id = %s
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (
                        session_id,
                        current_app.config["HISTORY_LIMIT"],
                    ),
                )
                rows = list(cursor.fetchall())

            # Restore chronological order for the model.
            rows.reverse()
            return rows
        finally:
            connection.close()

    def save_messages(session_id, user_message, assistant_message):
        """Save the user's message and model reply together."""
        connection = get_db_connection()

        try:
            with connection.cursor() as cursor:
                cursor.executemany(
                    """
                    INSERT INTO messages (session_id, role, content)
                    VALUES (%s, %s, %s)
                    """,
                    [
                        (session_id, "user", user_message),
                        (session_id, "assistant", assistant_message),
                    ],
                )

            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @app.get("/")
    def index():
        conversation_id()
        return render_template("index.html")

    @app.get("/documentation")
    def documentation():
        return render_template("documentation.html")

    @app.get("/health")
    def health():
        return jsonify(
            status="ok",
            commit=current_app.config["GIT_SHA"],
        )

    @app.get("/api/messages")
    def api_messages():
        sid = conversation_id()

        try:
            return jsonify(messages=read_messages(sid))
        except pymysql.MySQLError:
            logger.exception("Could not read conversation history")
            return jsonify(error="Could not load conversation history"), 503

    @app.post("/api/chat")
    def api_chat():
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify(error="Expected a JSON request"), 400

        user_message = data.get("message")

        if not isinstance(user_message, str):
            return jsonify(error="Message must be text"), 400

        user_message = user_message.strip()

        if not user_message:
            return jsonify(error="Message cannot be empty"), 400

        if len(user_message) > current_app.config["MAX_MESSAGE_LENGTH"]:
            return jsonify(error="Message is too long"), 413

        sid = conversation_id()

        try:
            history = read_history(sid)
        except pymysql.MySQLError:
            logger.exception("Could not read model conversation history")
            return jsonify(error="Database is temporarily unavailable"), 503

        ollama_messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful assistant. Answer clearly, "
                    "accurately and concisely. Use the language chosen "
                    "by the user."
                ),
            }
        ]

        ollama_messages.extend(
            {
                "role": row["role"],
                "content": row["content"],
            }
            for row in history
        )

        ollama_messages.append(
            {"role": "user", "content": user_message}
        )

        payload = {
            "model": current_app.config["OLLAMA_MODEL"],
            "messages": ollama_messages,
            "think": False,
            "stream": False,
            "options": {
                "temperature": 1.0,
                "top_p": 1.0,
                "top_k": 20,
                "min_p": 0.0,
                "presence_penalty": 2.0,
                "repeat_penalty": 1.0,
                "num_predict": 256,
            },
        }

        try:
            response = requests.post(
                f"{current_app.config['OLLAMA_URL']}/api/chat",
                json=payload,
                timeout=current_app.config["OLLAMA_TIMEOUT"],
            )
            response.raise_for_status()
            result = response.json()

        except requests.RequestException:
            logger.exception("Ollama request failed")
            return jsonify(error="The language model is unavailable"), 502
        except ValueError:
            logger.exception("Ollama returned invalid JSON")
            return jsonify(error="Invalid response from the language model"), 502

        assistant_message = (
            result.get("message", {}).get("content", "").strip()
        )

        if not assistant_message:
            return jsonify(error="The model returned an empty response"), 502

        try:
            save_messages(sid, user_message, assistant_message)
        except pymysql.MySQLError:
            logger.exception("Could not save conversation")
            return jsonify(error="Could not save the conversation"), 503

        return jsonify(reply=assistant_message)

    return app


app = create_app()
