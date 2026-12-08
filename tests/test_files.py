import hashlib
import io

from tests.conftest import register_and_login


def test_upload_returns_metadata_and_checksum(upload):
    res = upload(b"hello world", "hello.txt")
    assert res.status_code == 201
    body = res.get_json()
    assert body["name"] == "hello.txt"
    assert body["size"] == 11
    assert body["sha256"] == hashlib.sha256(b"hello world").hexdigest()
    assert "storage_key" not in body


def test_upload_download_roundtrip(client, auth, upload):
    file_id = upload(b"\x00\x01binary\xff").get_json()["id"]
    res = client.get(f"/files/{file_id}/download", headers=auth)
    assert res.status_code == 200
    assert res.data == b"\x00\x01binary\xff"
    assert "attachment" in res.headers["Content-Disposition"]


def test_filename_is_sanitised(upload):
    assert upload(b"x", "../../etc/passwd").get_json()["name"] == "etc_passwd"


def test_upload_validation(client, auth, upload):
    assert client.post("/files", headers=auth).status_code == 400
    assert upload(b"", "empty.txt").status_code == 400
    assert upload(b"x", "///").status_code == 400
    no_name = client.post(
        "/files",
        data={"file": (io.BytesIO(b"x"), "")},
        headers=auth,
        content_type="multipart/form-data",
    )
    assert no_name.status_code == 400


def test_max_upload_size(upload):
    assert upload(b"x" * 6000).status_code == 413


def test_quota_enforced_and_reported(client, auth, upload):
    assert upload(b"x" * 600, "a.bin").status_code == 201
    assert upload(b"x" * 600, "b.bin").status_code == 413
    usage = client.get("/usage", headers=auth).get_json()
    assert usage == {"used_bytes": 600, "quota_bytes": 1000, "file_count": 1}


def test_delete_frees_quota(client, auth, upload):
    file_id = upload(b"x" * 600).get_json()["id"]
    assert client.delete(f"/files/{file_id}", headers=auth).status_code == 204
    assert client.get(f"/files/{file_id}/download", headers=auth).status_code == 404
    assert client.delete(f"/files/{file_id}", headers=auth).status_code == 404
    assert client.get("/usage", headers=auth).get_json()["used_bytes"] == 0


def test_list_files_newest_first(client, auth, upload):
    upload(b"1", "one.txt")
    upload(b"2", "two.txt")
    names = [f["name"] for f in client.get("/files", headers=auth).get_json()]
    assert names == ["two.txt", "one.txt"]


def test_users_are_isolated(client, auth, upload):
    file_id = upload().get_json()["id"]
    other = register_and_login(client, "b@example.com")
    assert client.get("/files", headers=other).get_json() == []
    assert client.get(f"/files/{file_id}/download", headers=other).status_code == 404
    assert client.delete(f"/files/{file_id}", headers=other).status_code == 404
    assert client.post(f"/files/{file_id}/share", headers=other).status_code == 404


def test_health_index_and_unknown_route(client):
    assert client.get("/health").get_json() == {"status": "ok"}
    page = client.get("/")
    assert page.status_code == 200 and b"Cloud File Storage" in page.data
    assert client.get("/nope").status_code == 404
