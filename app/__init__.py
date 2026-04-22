"""
app/__init__.py -- Flask application factory with Flask-SocketIO support.
"""

import os
import sys
import logging
from flask import Flask

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import SECRET_KEY, DEBUG, LOG_FILE
from database.db_init import init_db
from app.extensions import login_manager, socketio


def create_app() -> Flask:
    base   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmpl   = os.path.join(base, "dashboard", "templates")
    static = os.path.join(base, "dashboard", "static")

    app = Flask(__name__, template_folder=tmpl, static_folder=static)
    app.secret_key = SECRET_KEY
    app.debug      = DEBUG

    # ── Logging ─────────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    logging.basicConfig(
        filename=LOG_FILE, level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # ── DB ───────────────────────────────────────────────────────────────────
    init_db()

    # ── Flask-Login ──────────────────────────────────────────────────────────
    login_manager.init_app(app)
    login_manager.login_view = "main.login"
    login_manager.login_message_category = "info"

    # ── Flask-SocketIO ───────────────────────────────────────────────────────
    socketio.init_app(app, cors_allowed_origins="*", async_mode="threading")

    # Inject SocketIO into the attendance pipeline
    from attendance.attendance_manager import set_socketio
    set_socketio(socketio)

    # ── Blueprints ───────────────────────────────────────────────────────────
    from app.routes import main_bp
    app.register_blueprint(main_bp)

    import importlib
    importlib.import_module("app.models")

    return app
