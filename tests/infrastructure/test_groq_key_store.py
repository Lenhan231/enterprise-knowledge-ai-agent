import json
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from openai import AuthenticationError

from core.database import search_settings
from core.llm import key_store
from core.llm.groq_provider import GroqProvider

KEY, OTHER = "gsk_" + "a" * 40, "gsk_" + "b" * 40
ENV = {"GROQ_API_KEY": "server-key", "AUTH_SECRET_KEY": "s" * 32}


@pytest.fixture
def store():
    saved = {}
    with patch.dict(os.environ, ENV, clear=True), patch.object(key_store, "_check") as check, \
            patch.object(search_settings, "groq_keys", side_effect=lambda fresh=False: saved.get("k", [])), \
            patch.object(search_settings, "save_groq_keys", side_effect=lambda entries: saved.update(k=entries)):
        yield SimpleNamespace(saved=saved, check=check)


def test_key_is_encrypted_hidden_and_removable(store):
    key_store.add(" Team ", f" {KEY} ")
    assert KEY not in json.dumps(store.saved) and KEY not in json.dumps(key_store.public_list())
    assert key_store.web_keys() == [KEY]
    entry = key_store.public_list()["web"][0]
    assert (entry["label"], entry["hint"], entry["readable"]) == ("Team", "aaaa", True)
    with patch.dict(os.environ, {"AUTH_SECRET_KEY": "t" * 32}):
        assert key_store.web_keys() == [] and not key_store.public_list()["web"][0]["readable"]
    key_store.remove(entry["id"])
    assert key_store.web_keys() == []
    with pytest.raises(LookupError):
        key_store.remove(entry["id"])


def test_edit_renames_or_replaces_a_key(store):
    key_store.add("one", KEY)
    key_id = store.saved["k"][0]["id"]
    key_store.update(key_id, "renamed", "")
    assert (store.saved["k"][0]["label"], key_store.web_keys()) == ("renamed", [KEY])
    key_store.update(key_id, "renamed", OTHER)
    assert (store.saved["k"][0]["id"], store.saved["k"][0]["hint"], key_store.web_keys()) == (key_id, "bbbb", [OTHER])
    with pytest.raises(ValueError):
        key_store.update(key_id, "renamed", "sk-wrong")
    with pytest.raises(LookupError):
        key_store.update("missing", "x")
    assert key_store.web_keys() == [OTHER]


def test_bad_keys_are_not_stored(store):
    key_store.add("one", KEY)
    for label, key in (("", OTHER), ("x", "sk-wrong"), ("x", None), ("again", KEY)):
        with pytest.raises(ValueError):
            key_store.add(label, key)
    store.check.side_effect = ValueError("Groq does not accept this key")
    with pytest.raises(ValueError):
        key_store.add("two", OTHER)
    with patch.dict(os.environ, {"AUTH_SECRET_KEY": ""}), pytest.raises(ValueError):
        key_store.add("two", OTHER)
    assert len(store.saved["k"]) == 1


def test_running_provider_follows_added_and_removed_keys(store):
    used, refused = [], set()

    def client(api_key, **_):
        def create(**_):
            used.append(api_key)
            if api_key in refused:
                raise AuthenticationError("no", response=httpx.Response(401, request=httpx.Request("POST", "http://x")), body=None)
            return MagicMock(output_text="ok", usage=None)
        fake = MagicMock()
        fake.with_options.return_value.responses.create.side_effect = create
        return fake

    with patch("core.llm.groq_provider.OpenAI", side_effect=client):
        provider = GroqProvider()
        pinned = GroqProvider(api_key="pinned")
        provider.generate("q")
        key_store.add("spare", KEY)
        refused.add("server-key")  # revoked: the web key takes over
        assert provider.generate("q") == "ok"
        assert used == ["server-key", "server-key", KEY]
        key_store.remove(store.saved["k"][0]["id"])
        used.clear()
        with pytest.raises(AuthenticationError):
            provider.generate("q")
        assert used == ["server-key"]
        used.clear()
        pinned.generate("q")
        assert used == ["pinned"]


def test_only_an_administrator_reaches_the_keys():
    from fastapi.testclient import TestClient

    from app.main import _require_admin, app

    client = TestClient(app)
    assert client.get("/api/admin/groq-keys").status_code == 401
    assert client.post("/api/admin/groq-keys", json={"label": "x", "key": KEY}).status_code == 401
    assert client.put("/api/admin/groq-keys/x", json={"label": "x"}).status_code == 401
    assert client.delete("/api/admin/groq-keys/x").status_code == 401
    app.dependency_overrides[_require_admin] = lambda: {"role": "admin"}
    try:
        with patch.object(key_store, "add", side_effect=ValueError("bad")):
            response = client.post("/api/admin/groq-keys", json={"label": "x", "key": KEY})
        assert response.status_code == 422 and KEY not in response.text
        with patch.object(key_store, "remove", side_effect=LookupError("gone")):
            assert client.delete("/api/admin/groq-keys/x").status_code == 404
    finally:
        app.dependency_overrides.clear()
