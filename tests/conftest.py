import io

import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(tmp_path / "test.db"),
            "LOCAL_STORAGE_DIR": str(tmp_path / "files"),
            "USER_QUOTA_BYTES": 1000,
            "MAX_CONTENT_LENGTH": 5000,
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def register_and_login(client, email="a@example.com", password="password123"):
    client.post("/auth/register", json={"email": email, "password": password})
    token = client.post("/auth/login", json={"email": email, "password": password}).get_json()[
        "token"
    ]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth(client):
    return register_and_login(client)


@pytest.fixture
def upload(client, auth):
    def _upload(content=b"hello world", name="hello.txt", headers=None):
        return client.post(
            "/files",
            data={"file": (io.BytesIO(content), name)},
            headers=headers or auth,
            content_type="multipart/form-data",
        )

    return _upload
