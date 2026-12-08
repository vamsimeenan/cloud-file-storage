import pytest

from app import files


def test_share_link_downloads_without_login(client, auth, upload):
    file_id = upload(b"shared content", "doc.txt").get_json()["id"]
    res = client.post(f"/files/{file_id}/share", json={"expires_in": 60}, headers=auth)
    assert res.status_code == 201
    link = client.get(res.get_json()["url"])
    assert link.status_code == 200
    assert link.data == b"shared content"


def test_share_link_default_expiry(client, auth, upload):
    file_id = upload().get_json()["id"]
    assert client.post(f"/files/{file_id}/share", headers=auth).get_json()["expires_in"] == 3600


def test_share_link_expires(client, auth, upload, monkeypatch):
    file_id = upload().get_json()["id"]
    url = client.post(f"/files/{file_id}/share", json={"expires_in": 60}, headers=auth).get_json()[
        "url"
    ]
    real_now = files._now()
    monkeypatch.setattr(files, "_now", lambda: real_now + 120)
    assert client.get(url).status_code == 410


def test_tampered_link_rejected(client):
    assert client.get("/s/not-a-real-token").status_code == 404


def test_link_dies_when_file_deleted(client, auth, upload):
    file_id = upload().get_json()["id"]
    url = client.post(f"/files/{file_id}/share", headers=auth).get_json()["url"]
    client.delete(f"/files/{file_id}", headers=auth)
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("value", [0, -5, 999999999, "10", True, 1.5])
def test_invalid_expiry_rejected(client, auth, upload, value):
    file_id = upload().get_json()["id"]
    res = client.post(f"/files/{file_id}/share", json={"expires_in": value}, headers=auth)
    assert res.status_code == 400
