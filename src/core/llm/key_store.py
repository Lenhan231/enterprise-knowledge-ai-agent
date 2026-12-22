"""Groq keys an administrator adds on the web page, used after the server's own keys from .env.

Stored encrypted with a key derived from AUTH_SECRET_KEY, so a copy of the database alone does not reveal them.
A server with another AUTH_SECRET_KEY (or none) cannot read them and keeps to its .env keys.
"""
import base64
import hashlib
import os
import re
import uuid
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken

from core.database import search_settings

MAX_KEYS = 10
LABEL_MAX_CHARS = 60


def server_keys() -> list[str]:
    names = ['GROQ_API_KEY', *(name for name in sorted(os.environ) if re.fullmatch(r'GROQ_API_KEY_\d+', name))]
    return list(dict.fromkeys(os.environ[name] for name in names if os.getenv(name)))


def _cipher() -> Fernet | None:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret) < 32:
        return None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"groq-key-store:" + secret.encode()).digest()))


def _open(entry: dict) -> str | None:
    cipher = _cipher()
    try:
        return cipher.decrypt(entry["token"].encode()).decode() if cipher else None
    except InvalidToken:
        return None


def web_keys() -> list[str]:
    return [key for key in map(_open, search_settings.groq_keys()) if key]


def public_list() -> dict:
    """What the page may show: never a whole key."""
    return {"server": [key[-4:] for key in server_keys()],
            "web": [{"id": entry["id"], "label": entry["label"], "hint": entry["hint"], "added_at": entry["added_at"],
                     "readable": _open(entry) is not None} for entry in search_settings.groq_keys(fresh=True)],
            "max": MAX_KEYS}


def _check(key: str) -> None:
    from openai import APIStatusError, OpenAI, OpenAIError
    try:
        with OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1", timeout=10, max_retries=0) as client:
            client.models.list()
    except APIStatusError as error:
        if error.status_code in (401, 403):
            raise ValueError("Groq does not accept this key") from None
        if error.status_code != 429:  # rate-limited still proves the key is real
            raise ValueError(f"Groq could not check this key (HTTP {error.status_code}); try again") from None
    except OpenAIError:
        raise ValueError("Groq could not be reached to check this key; try again") from None


def _label(label) -> str:
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > LABEL_MAX_CHARS:
        raise ValueError(f"Give the key a name of at most {LABEL_MAX_CHARS} characters")
    return label.strip()


def _sealed(key, others: list[dict]) -> dict:
    """Validate a new key with Groq and return its stored form."""
    key = key.strip() if isinstance(key, str) else ""
    if not re.fullmatch(r"gsk_[A-Za-z0-9]{20,200}", key):
        raise ValueError("A Groq key starts with gsk_")
    cipher = _cipher()
    if cipher is None:
        raise ValueError("AUTH_SECRET_KEY must contain at least 32 characters before keys can be stored")
    if key in server_keys() or key in map(_open, others):
        raise ValueError("This key is already in use")
    _check(key)
    return {"hint": key[-4:], "token": cipher.encrypt(key.encode()).decode(),
            "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


# shortcut: read-then-write below, two administrators saving in the same second can lose one change; lock the row if
# that matters
def add(label, key) -> None:
    entries = search_settings.groq_keys(fresh=True)
    if len(entries) >= MAX_KEYS:
        raise ValueError(f"At most {MAX_KEYS} keys can be stored")
    search_settings.save_groq_keys([*entries, {"id": uuid.uuid4().hex, "label": _label(label), **_sealed(key, entries)}])


def update(key_id: str, label, key="") -> None:
    """Rename a key; a non-empty key also replaces the stored one."""
    entries = search_settings.groq_keys(fresh=True)
    if key_id not in [entry["id"] for entry in entries]:
        raise LookupError("This key no longer exists")
    others = [entry for entry in entries if entry["id"] != key_id]
    change = {"label": _label(label), **(_sealed(key, others) if key else {})}
    search_settings.save_groq_keys([{**entry, **change} if entry["id"] == key_id else entry for entry in entries])


def remove(key_id: str) -> None:
    entries = search_settings.groq_keys(fresh=True)
    kept = [entry for entry in entries if entry["id"] != key_id]
    if len(kept) == len(entries):
        raise LookupError("This key no longer exists")
    search_settings.save_groq_keys(kept)
