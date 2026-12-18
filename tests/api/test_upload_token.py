import time
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException

from app import security

SECRET = "x" * 40


def _token(**claims):
    return jwt.encode({"sub": "admin", "role": "admin", "exp": int(time.time()) + 60, **claims}, SECRET, algorithm="HS256")


def _request(path, token):
    return SimpleNamespace(url=SimpleNamespace(path=path), cookies={"enterprise_session": token})


def test_upload_scoped_token_only_opens_upload_endpoints(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET_KEY", SECRET)
    token = _token(scope="upload")
    for path in security.UPLOAD_TOKEN_PATHS:
        assert security._current_user(_request(path, token), None)["sub"] == "admin"
    with pytest.raises(HTTPException) as denied:
        security._current_user(_request("/api/admin/knowledge-documents", token), None)
    assert denied.value.status_code == 401


def test_full_session_token_still_works_everywhere(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET_KEY", SECRET)
    assert security._current_user(_request("/api/admin/knowledge-documents", _token()), None)["role"] == "admin"


def test_login_with_non_ascii_password_is_rejected_not_a_server_error(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    monkeypatch.setenv("AUTH_SECRET_KEY", SECRET)
    monkeypatch.setattr(main, "_role_accounts", lambda: {"admin": ("secret-pass", "admin")})
    client = TestClient(main.app)
    assert client.post("/api/auth/login", json={"username": "admin", "password": "mật-khẩu"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "secret-pass"}).status_code == 200
