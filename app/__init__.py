"""Cloud-based file storage application factory."""

import os
import secrets

from flask import Flask, jsonify

from . import auth, files
from .db import close_db, init_db
from .storage import build_storage


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get("DATABASE", "data/app.db"),
        STORAGE_BACKEND=os.environ.get("STORAGE_BACKEND", "local"),
        LOCAL_STORAGE_DIR=os.environ.get("LOCAL_STORAGE_DIR", "data/files"),
        S3_BUCKET=os.environ.get("S3_BUCKET", ""),
        S3_ENDPOINT_URL=os.environ.get("S3_ENDPOINT_URL", ""),
        S3_REGION=os.environ.get("S3_REGION", ""),
        USER_QUOTA_BYTES=int(os.environ.get("USER_QUOTA_BYTES", 50 * 1024 * 1024)),
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)),
        TOKEN_MAX_AGE=int(os.environ.get("TOKEN_MAX_AGE", 24 * 3600)),
    )
    if config:
        app.config.update(config)

    db_dir = os.path.dirname(os.path.abspath(app.config["DATABASE"]))
    os.makedirs(db_dir, exist_ok=True)
    init_db(app)
    app.extensions["storage"] = build_storage(app.config)

    app.teardown_appcontext(close_db)
    app.register_blueprint(auth.bp)
    app.register_blueprint(files.bp)

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify({"error": "file exceeds the maximum upload size"}), 413

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "not found"}), 404

    return app
