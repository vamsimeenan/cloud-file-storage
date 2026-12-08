import boto3
import pytest
from moto import mock_aws

from app import create_app
from app.storage import LocalStorage, build_storage
from tests.conftest import register_and_login


def test_local_storage_roundtrip(tmp_path):
    store = LocalStorage(tmp_path)
    store.put("1/abc", b"data", "text/plain")
    assert store.get("1/abc") == b"data"
    store.delete("1/abc")
    store.delete("1/abc")  # deleting twice is harmless
    with pytest.raises(FileNotFoundError):
        store.get("1/abc")


def test_local_storage_blocks_path_traversal(tmp_path):
    with pytest.raises(ValueError):
        LocalStorage(tmp_path).put("../escape", b"x", "text/plain")


def test_unknown_backend_rejected():
    with pytest.raises(ValueError):
        build_storage({"STORAGE_BACKEND": "ftp"})


def test_base_class_is_abstract():
    from app.storage import StorageBackend

    base = StorageBackend()
    for call in (
        lambda: base.put("k", b"", ""),
        lambda: base.get("k"),
        lambda: base.delete("k"),
    ):
        with pytest.raises(NotImplementedError):
            call()


@pytest.fixture
def aws_env(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


def test_app_works_end_to_end_on_s3(tmp_path, aws_env):
    import io

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="test-bucket")
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "k",
                "DATABASE": str(tmp_path / "s3.db"),
                "STORAGE_BACKEND": "s3",
                "S3_BUCKET": "test-bucket",
                "S3_REGION": "us-east-1",
            }
        )
        client = app.test_client()
        headers = register_and_login(client)
        up = client.post(
            "/files",
            data={"file": (io.BytesIO(b"in the cloud"), "cloud.txt")},
            headers=headers,
            content_type="multipart/form-data",
        )
        file_id = up.get_json()["id"]
        stored = boto3.client("s3", region_name="us-east-1").list_objects_v2(Bucket="test-bucket")
        assert stored["KeyCount"] == 1
        assert client.get(f"/files/{file_id}/download", headers=headers).data == b"in the cloud"
        client.delete(f"/files/{file_id}", headers=headers)
        after = boto3.client("s3", region_name="us-east-1").list_objects_v2(Bucket="test-bucket")
        assert after["KeyCount"] == 0
