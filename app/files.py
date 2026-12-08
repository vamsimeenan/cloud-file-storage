"""Upload, list, download, delete, usage, and expiring share links."""

import hashlib
import io
import time
import uuid

from flask import Blueprint, current_app, g, jsonify, render_template, request, send_file
from itsdangerous import BadSignature, URLSafeSerializer
from werkzeug.utils import secure_filename

from .auth import login_required
from .db import get_db

bp = Blueprint("files", __name__)
MAX_SHARE_SECONDS = 7 * 24 * 3600
DEFAULT_SHARE_SECONDS = 3600


def _now():
    return time.time()


def _error(message, status):
    return jsonify({"error": message}), status


def _storage():
    return current_app.extensions["storage"]


def _share_serializer():
    return URLSafeSerializer(current_app.config["SECRET_KEY"], salt="share-link")


def _public(row):
    return {k: row[k] for k in ("id", "name", "size", "content_type", "sha256", "created_at")}


def _own_file(file_id):
    return (
        get_db()
        .execute("SELECT * FROM files WHERE id = ? AND user_id = ?", (file_id, g.user["id"]))
        .fetchone()
    )


def _used_bytes(user_id):
    row = (
        get_db()
        .execute("SELECT COALESCE(SUM(size), 0) AS used FROM files WHERE user_id = ?", (user_id,))
        .fetchone()
    )
    return row["used"]


def _send(row):
    data = _storage().get(row["storage_key"])
    return send_file(
        io.BytesIO(data),
        mimetype=row["content_type"],
        as_attachment=True,
        download_name=row["name"],
    )


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@bp.post("/files")
@login_required
def upload():
    upload_ = request.files.get("file")
    if upload_ is None:
        return _error("no file provided (use multipart field 'file')", 400)
    name = secure_filename(upload_.filename or "")
    if not name:
        return _error("invalid file name", 400)
    data = upload_.read()
    if not data:
        return _error("file is empty", 400)

    quota = current_app.config["USER_QUOTA_BYTES"]
    if _used_bytes(g.user["id"]) + len(data) > quota:
        return _error("storage quota exceeded", 413)

    key = f"{g.user['id']}/{uuid.uuid4().hex}"
    content_type = upload_.mimetype or "application/octet-stream"
    _storage().put(key, data, content_type)

    db = get_db()
    cur = db.execute(
        "INSERT INTO files (user_id, name, storage_key, size, content_type, sha256)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (g.user["id"], name, key, len(data), content_type, hashlib.sha256(data).hexdigest()),
    )
    db.commit()
    row = db.execute("SELECT * FROM files WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(_public(row)), 201


@bp.get("/files")
@login_required
def list_files():
    rows = (
        get_db()
        .execute("SELECT * FROM files WHERE user_id = ? ORDER BY id DESC", (g.user["id"],))
        .fetchall()
    )
    return jsonify([_public(r) for r in rows]), 200


@bp.get("/files/<int:file_id>/download")
@login_required
def download(file_id):
    row = _own_file(file_id)
    if row is None:
        return _error("file not found", 404)
    return _send(row)


@bp.delete("/files/<int:file_id>")
@login_required
def delete(file_id):
    row = _own_file(file_id)
    if row is None:
        return _error("file not found", 404)
    _storage().delete(row["storage_key"])
    db = get_db()
    db.execute("DELETE FROM files WHERE id = ?", (file_id,))
    db.commit()
    return "", 204


@bp.get("/usage")
@login_required
def usage():
    count = (
        get_db()
        .execute("SELECT COUNT(*) AS n FROM files WHERE user_id = ?", (g.user["id"],))
        .fetchone()["n"]
    )
    return (
        jsonify(
            {
                "used_bytes": _used_bytes(g.user["id"]),
                "quota_bytes": current_app.config["USER_QUOTA_BYTES"],
                "file_count": count,
            }
        ),
        200,
    )


@bp.post("/files/<int:file_id>/share")
@login_required
def share(file_id):
    row = _own_file(file_id)
    if row is None:
        return _error("file not found", 404)
    data = request.get_json(silent=True) or {}
    expires_in = data.get("expires_in", DEFAULT_SHARE_SECONDS)
    if (
        isinstance(expires_in, bool)
        or not isinstance(expires_in, int)
        or not 1 <= expires_in <= MAX_SHARE_SECONDS
    ):
        return _error(f"expires_in must be an integer between 1 and {MAX_SHARE_SECONDS}", 400)
    token = _share_serializer().dumps({"f": file_id, "exp": int(_now()) + expires_in})
    return jsonify({"url": f"/s/{token}", "expires_in": expires_in}), 201


@bp.get("/s/<token>")
def shared_download(token):
    try:
        payload = _share_serializer().loads(token)
    except BadSignature:
        return _error("invalid share link", 404)
    if _now() > payload["exp"]:
        return _error("share link has expired", 410)
    row = get_db().execute("SELECT * FROM files WHERE id = ?", (payload["f"],)).fetchone()
    if row is None:
        return _error("file no longer exists", 404)
    return _send(row)
