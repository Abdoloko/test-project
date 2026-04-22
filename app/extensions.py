"""
extensions.py — Flask extension singletons (avoids circular imports).
"""

from flask_login import LoginManager
from flask_socketio import SocketIO

login_manager = LoginManager()
socketio      = SocketIO()
