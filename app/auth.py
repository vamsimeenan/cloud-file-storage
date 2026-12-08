"""Registration, login, and token-based authentication."""

import re
import sqlite3
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="auth-token")


def _error(message, status):
    return jsonify({"error": message}), status


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    if not EMAIL_RE.match(email):
        return _error("a valid email is required", 400)
    if not isinstance(password, str) or len(password) < 8:
        return _error("password must be at least 8 characters", 400)
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email, generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return _error("email already registered", 409)
    return jsonify({"id": cur.lastrowid, "email": email}), 201


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], str(password)):
        return _error("invalid email or password", 401)
    return jsonify({"token": _serializer().dumps(user["id"])}), 200


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return _error("authentication required", 401)
        try:
            user_id = _serializer().loads(header[7:], max_age=current_app.config["TOKEN_MAX_AGE"])
        except (BadSignature, SignatureExpired):
            return _error("invalid or expired token", 401)
        user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return _error("invalid or expired token", 401)
        g.user = user
        return view(*args, **kwargs)

    return wrapped
