"""Browser-owned sessions for the centrally hosted WALL-E."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from .feedback import DEFAULT_FEEDBACK_URL


SESSION_SECONDS = 365 * 24 * 60 * 60
DATABASE = "wall-e-customers.sqlite3"
_PANEL_TOKEN = re.compile(r"p1\.([0-9a-f]{64})\.([0-9]{1,12})\.([0-9a-f]{64})")


def customer_portal_url() -> str:
    address = (os.environ.get("ORBBEC_AGENT_PORTAL_URL") or os.environ.get("ORBBEC_FEEDBACK_URL")
               or DEFAULT_FEEDBACK_URL).strip()
    try:
        url = urlsplit(address)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.port == 0 or url.query or url.fragment or url.path.rstrip("/") not in {"", "/wall-e"}
                or any(ord(ch) <= 32 or ch == "\\" for ch in address)):
            return ""
        return f"{url.scheme}://{url.netloc}/wall-e"
    except ValueError:
        return ""


@lru_cache(maxsize=4)
def _signing_key(config_dir: Path) -> bytes:
    """Store one signing key for all workers; anonymous visitors need no database rows."""
    config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = config_dir / DATABASE
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS browser_signing_key (
                          id INTEGER PRIMARY KEY CHECK (id = 1), secret BLOB NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO browser_signing_key VALUES (1, ?)", (secrets.token_bytes(32),))
        return db.execute("SELECT secret FROM browser_signing_key WHERE id = 1").fetchone()[0]


def _legacy_owner(config_dir: Path, token: str, now: int) -> str | None:
    # Before automatic browser identities, active cookies referenced customer_sessions.
    path = config_dir / DATABASE
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token) or not path.is_file():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='customer_sessions'").fetchone():
            return None
        digest = hashlib.sha256(token.encode("ascii")).digest()
        row = db.execute("SELECT owner_id FROM customer_sessions WHERE token_hash = ? AND expires_at > ?",
                         (digest, now)).fetchone()
        return row[0] if row else None


def browser_owner(config_dir: Path, token: str) -> str | None:
    """Return the existing nanobot workspace identity only for a valid browser cookie."""
    now = int(time.time())
    if token.startswith("v1."):
        match = re.fullmatch(r"v1\.([0-9a-f]{64})\.([0-9]{1,12})\.([0-9a-f]{64})", token)
        if not match or int(match[2]) <= now or not (config_dir / DATABASE).is_file():
            return None
        payload = token.rsplit(".", 1)[0].encode("ascii")
        signature = hmac.digest(_signing_key(config_dir), payload, "sha256").hex()
        return "customer-" + match[1] if hmac.compare_digest(signature, match[3]) else None
    owner = _legacy_owner(config_dir, token, now)
    return "customer-" + owner if owner is not None else None


def open_browser_session(config_dir: Path, token: str) -> str:
    """Open or renew the HttpOnly identity without starting a gateway or a conversation."""
    owner = browser_owner(config_dir, token)
    owner_id = owner.removeprefix("customer-") if owner else secrets.token_hex(32)
    expires = int(time.time()) + SESSION_SECONDS
    payload = f"v1.{owner_id}.{expires}"
    signature = hmac.digest(_signing_key(config_dir), payload.encode("ascii"), "sha256").hex()
    return f"{payload}.{signature}"


def _panel_signature(config_dir: Path, payload: str, origin: str, issuer: str) -> str:
    material = f"wall-e-panel\n{origin}\n{issuer}\n{payload}".encode("utf-8")
    return hmac.digest(_signing_key(config_dir), material, "sha256").hex()


def panel_owner(config_dir: Path, token: str, *, origin: str, issuer: str) -> str | None:
    match = _PANEL_TOKEN.fullmatch(token)
    if not match or int(match[2]) <= int(time.time()) or not (config_dir / DATABASE).is_file():
        return None
    payload = token.rsplit(".", 1)[0]
    return "customer-" + match[1] if hmac.compare_digest(_panel_signature(config_dir, payload, origin, issuer), match[3]) else None


def open_panel_session(config_dir: Path, owner: str | None, *, origin: str, issuer: str) -> str:
    owner_id = owner.removeprefix("customer-") if owner else secrets.token_hex(32)
    payload = f"p1.{owner_id}.{int(time.time()) + SESSION_SECONDS}"
    return f"{payload}.{_panel_signature(config_dir, payload, origin, issuer)}"
