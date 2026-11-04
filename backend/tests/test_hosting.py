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


def _app(monkeypatch, tmp_path, password="", dist=None, sha256=""):
    monkeypatch.setenv("STUDIO_PASSWORD", password)
    monkeypatch.setenv("STUDIO_PASSWORD_SHA256", sha256)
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
    assert denied.status_code == 401
    assert "www-authenticate" not in denied.headers              # never trigger the browser's own sign-in box
    assert client.get("/api/voices", headers=_auth("wrong")).status_code == 401
    assert client.get("/api/voices", headers=_auth("s3cret")).status_code == 200


def test_login_page_flow(monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>studio</html>", encoding="utf-8")
    client = _app(monkeypatch, tmp_path, password="s3cret", dist=dist)
    first = client.get("/", headers={"accept": "text/html"}, follow_redirects=False)
    assert first.status_code == 303 and first.headers["location"].startswith("/login")
    page = client.get(first.headers["location"])
    assert page.status_code == 200 and 'name="password"' in page.text and 'dir="rtl"' in page.text
    bad = client.post("/login", data={"password": "nope", "next": "/"}, follow_redirects=False)
    assert bad.status_code == 200 and "غير صحيحة" in bad.text
    good = client.post("/login", data={"password": "s3cret\n", "next": "/"}, follow_redirects=False)
    assert good.status_code == 303 and good.headers["location"] == "/"
    assert "studio_session" in good.headers["set-cookie"] and "HttpOnly" in good.headers["set-cookie"]
    assert "studio" in client.get("/").text                       # the cookie now opens the studio
    assert client.get("/api/voices").status_code == 200           # ... and its API calls


def test_login_never_redirects_off_site(monkeypatch, tmp_path):
    client = _app(monkeypatch, tmp_path, password="s3cret")
    for target in ("https://evil.example", "//evil.example"):
        r = client.post("/login", data={"password": "s3cret", "next": target}, follow_redirects=False)
        assert r.headers["location"] == "/"
    page = client.get('/login?next="><script>x</script>')
    assert "<script>x" not in page.text


def test_login_attempts_are_limited(monkeypatch, tmp_path):
    client = _app(monkeypatch, tmp_path, password="s3cret")
    for _ in range(10):
        client.post("/login", data={"password": "wrong"})
    locked = client.post("/login", data={"password": "s3cret"}, follow_redirects=False)
    assert locked.status_code == 429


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


def test_hashed_password_and_arabic_digits(monkeypatch, tmp_path):
    import hashlib
    client = _app(monkeypatch, tmp_path, sha256=hashlib.sha256(b"4827193056").hexdigest())
    assert client.get("/api/voices").status_code == 401                         # protected by the hash alone
    assert client.post("/login", data={"password": "1234567890"}, follow_redirects=False).status_code == 200
    ok = client.post("/login", data={"password": "٤٨٢٧١٩٣٠٥٦"}, follow_redirects=False)  # Arabic keyboard digits
    assert ok.status_code == 303 and "studio_session" in ok.headers["set-cookie"]
    assert client.get("/api/voices").status_code == 200


def test_open_copy_limits_each_visitor(monkeypatch, tmp_path):
    monkeypatch.setenv("RATE_LIMIT", "1")
    monkeypatch.setenv("BEHIND_PROXY", "1")
    monkeypatch.setenv("RATE_TEXT_PER_HOUR", "2")
    client = _app(monkeypatch, tmp_path)
    alice = {"x-forwarded-for": "1.1.1.1"}
    for _ in range(2):
        assert client.post("/api/style", json={"text": "مطر"}, headers=alice).status_code == 200
    assert client.post("/api/style", json={"text": "مطر"}, headers=alice).status_code == 429
    # A visitor cannot dodge the limit by sending a fake address in front of the real one
    spoof = {"x-forwarded-for": "9.9.9.9, 1.1.1.1"}
    assert client.post("/api/style", json={"text": "مطر"}, headers=spoof).status_code == 429
    bob = {"x-forwarded-for": "2.2.2.2"}
    assert client.post("/api/style", json={"text": "مطر"}, headers=bob).status_code == 200
