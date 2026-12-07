import hashlib
import secrets
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from orbbec_camera_auto_test_ui import customer_access
from orbbec_camera_auto_test_ui.customer_access import (
    DATABASE, SESSION_SECONDS, browser_owner, customer_portal_url, open_browser_session,
)


def test_browser_cookie_is_isolated_durable_and_cheap_to_renew(tmp_path, monkeypatch):
    now = int(time.time())
    monkeypatch.setattr(time, "time", lambda: now)
    first = open_browser_session(tmp_path, "")
    owner = browser_owner(tmp_path, first)
    assert owner.startswith("customer-") and len(owner) == 73
    second = open_browser_session(tmp_path, "")
    assert browser_owner(tmp_path, second) != owner
    assert browser_owner(tmp_path, second.replace(second.split(".")[1], first.split(".")[1])) is None
    assert browser_owner(tmp_path, first[:-1]) is None
    assert (tmp_path / DATABASE).stat().st_mode & 0o077 == 0

    now += SESSION_SECONDS - 10
    renewed = open_browser_session(tmp_path, first)
    assert browser_owner(tmp_path, renewed) == owner
    now += 15
    assert browser_owner(tmp_path, first) is None
    assert browser_owner(tmp_path, second) is None
    assert browser_owner(tmp_path, renewed) == owner
    with closing(sqlite3.connect(tmp_path / DATABASE)) as db:
        assert db.execute("SELECT count(*) FROM browser_signing_key").fetchone() == (1,)
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='customer_sessions'").fetchone()


def test_existing_sessions_keep_their_original_customer_but_old_invites_are_ignored(tmp_path):
    invite = secrets.token_urlsafe(32)
    legacy = secrets.token_urlsafe(32)
    expired = secrets.token_urlsafe(32)
    owner = secrets.token_hex(32)
    now = int(time.time())

    def digest(value):
        return hashlib.sha256(value.encode("ascii")).digest()

    with closing(sqlite3.connect(tmp_path / DATABASE)) as db, db:
        db.execute("CREATE TABLE customers (name TEXT PRIMARY KEY, owner_id TEXT, invite_hash BLOB UNIQUE)")
        db.execute("CREATE TABLE customer_sessions (token_hash BLOB PRIMARY KEY, owner_id TEXT, expires_at INTEGER)")
        db.execute("INSERT INTO customers VALUES (?, ?, ?)", ("first", owner, digest(invite)))
        db.executemany("INSERT INTO customer_sessions VALUES (?, ?, ?)",
                       [(digest(legacy), owner, now + 3600), (digest(expired), owner, now - 3600)])
    assert browser_owner(tmp_path, invite) is None
    assert browser_owner(tmp_path, expired) is None
    assert browser_owner(tmp_path, legacy) == "customer-" + owner
    converted = open_browser_session(tmp_path, legacy)
    assert converted != legacy
    assert browser_owner(tmp_path, converted) == "customer-" + owner
    assert browser_owner(tmp_path, open_browser_session(tmp_path, expired)) != "customer-" + owner


def test_concurrent_bootstrap_shares_signing_key_across_workers_and_restarts(tmp_path):
    with ThreadPoolExecutor(max_workers=6) as pool:
        cookies = list(pool.map(lambda _: open_browser_session(tmp_path, ""), range(6)))
    assert len(set(cookies)) == 6
    customer_access._signing_key.cache_clear()
    owners = [browser_owner(tmp_path, cookie) for cookie in cookies]
    assert None not in owners and len(set(owners)) == 6
    with ThreadPoolExecutor(max_workers=6) as pool:
        renewals = list(pool.map(lambda _: open_browser_session(tmp_path, cookies[0]), range(6)))
    assert {browser_owner(tmp_path, cookie) for cookie in renewals} == {owners[0]}


def test_customer_portal_address_follows_feedback_host_or_explicit_override(monkeypatch):
    monkeypatch.delenv("ORBBEC_AGENT_PORTAL_URL", raising=False)
    monkeypatch.setenv("ORBBEC_FEEDBACK_URL", "http://192.0.2.10:8765/")
    assert customer_portal_url() == "http://192.0.2.10:8765/wall-e"
    monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", "https://camera.example/wall-e")
    assert customer_portal_url() == "https://camera.example/wall-e"
    for invalid in ("file:///wall-e", "https://user:secret@camera.example", "http://bad:port", "http://a/#key=no"):
        monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", invalid)
        assert not customer_portal_url()
