"""Hosted mode: the password guards everything except the health check, and the interface is served."""
import base64
import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _restore_open_app(monkeypatch):
    """These tests reload the app with a password; give the next test files the normal, open app back."""
    yield
    monkeypatch.undo()
    from app import main
    importlib.reload(main)


def _app(monkeypatch, tmp_path, password="", dist=None):
    monkeypatch.setenv("STUDIO_PASSWORD", password)
    if dist:
        monkeypatch.setenv("FRONTEND_DIST", str(dist))
    else:
        monkeypatch.delenv("FRONTEND_DIST", raising=False)
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    from app import main
    return TestClient(importlib.reload(main).app)


def _auth(pw):
    return {"Authorization": "Basic " + base64.b64encode(f"me:{pw}".encode()).decode()}


def test_password_required(monkeypatch, tmp_path):
    client = _app(monkeypatch, tmp_path, password="s3cret")
    assert client.get("/api/health").status_code == 200          # platform health check stays open
    denied = client.get("/api/voices")
    assert denied.status_code == 401 and "Basic" in denied.headers["www-authenticate"]
    assert client.get("/api/voices", headers=_auth("wrong")).status_code == 401
    assert client.get("/api/voices", headers=_auth("s3cret")).status_code == 200


def test_no_password_means_open(monkeypatch, tmp_path):
    client = _app(monkeypatch, tmp_path)
    assert client.get("/api/voices").status_code == 200


def test_interface_served_next_to_api(monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>studio</html>", encoding="utf-8")
    client = _app(monkeypatch, tmp_path, dist=dist)
    assert "studio" in client.get("/").text
    assert client.get("/api/health").json()["status"] == "ok"   # API still wins over the static mount


def test_password_tolerates_newline_spaces_and_arabic(monkeypatch, tmp_path):
    client = _app(monkeypatch, tmp_path, password="  كلمة123\n")   # as saved from a multi-line dashboard box
    assert client.get("/api/voices", headers=_auth("كلمة123")).status_code == 200
    assert client.get("/api/voices", headers=_auth("كلمة123 ")).status_code == 200
    latin = {"Authorization": "Basic " + base64.b64encode("me:caf\u00e9".encode("latin-1")).decode()}
    client = _app(monkeypatch, tmp_path, password="caf\u00e9")
    assert client.get("/api/voices", headers=latin).status_code == 200
    assert client.get("/api/voices", headers=_auth("wrong")).status_code == 401
