import pytest

from app import create_app
from tests.conftest import register_and_login


def test_register_and_login(client):
    res = client.post("/auth/register", json={"email": "Me@Example.com", "password": "password123"})
    assert res.status_code == 201
    assert res.get_json()["email"] == "me@example.com"
    login = client.post("/auth/login", json={"email": "me@example.com", "password": "password123"})
    assert login.status_code == 200
    assert "token" in login.get_json()


@pytest.mark.parametrize(
    "payload",
    [{}, {"email": "bad", "password": "password123"}, {"email": "a@b.co", "password": "short"}],
)
def test_register_validation(client, payload):
    assert client.post("/auth/register", json=payload).status_code == 400


def test_duplicate_email(client):
    body = {"email": "a@b.co", "password": "password123"}
    client.post("/auth/register", json=body)
    assert client.post("/auth/register", json=body).status_code == 409


def test_login_wrong_password_and_unknown_user(client):
    client.post("/auth/register", json={"email": "a@b.co", "password": "password123"})
    assert (
        client.post("/auth/login", json={"email": "a@b.co", "password": "nope"}).status_code == 401
    )
    assert client.post("/auth/login", json={"email": "x@b.co", "password": "x"}).status_code == 401


def test_protected_routes_require_token(client):
    assert client.get("/files").status_code == 401
    assert client.get("/files", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_expired_token_rejected(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "k",
            "DATABASE": str(tmp_path / "t.db"),
            "LOCAL_STORAGE_DIR": str(tmp_path / "f"),
            "TOKEN_MAX_AGE": -1,
        }
    )
    client = app.test_client()
    headers = register_and_login(client)
    assert client.get("/files", headers=headers).status_code == 401


def test_token_for_deleted_user_rejected(app, client, auth):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("DELETE FROM users")
    conn.commit()
    conn.close()
    assert client.get("/files", headers=auth).status_code == 401
