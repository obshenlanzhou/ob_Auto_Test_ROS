from __future__ import annotations

import fcntl
import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from uuid import uuid4

from .feedback import CHECKOUT_ROOT, FeedbackError


NEW_CONVERSATION_TITLE = "新对话"
CUSTOMER_OWNER_PREFIX = "customer-"
TITLE_LENGTH = 48
SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    owner_hash TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    native_offset INTEGER NOT NULL DEFAULT 0,
    legacy_context_sent INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS conversations_by_owner
    ON conversations (owner_hash, updated_at DESC);
CREATE TABLE IF NOT EXISTS conversation_turns (
    id INTEGER PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    feedback_label TEXT,
    model_input TEXT,
    model_reply TEXT,
    via_gateway INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS turns_by_conversation
    ON conversation_turns (conversation_id, id);
"""
PUBLIC_FIELDS = "id, title, created_at, updated_at"


def agent_data_dir() -> Path:
    configured = os.environ.get("ORBBEC_AGENT_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return CHECKOUT_ROOT / ".wall-e"


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def owner_key(owner: str) -> str:
    digest = hashlib.sha256(owner.encode("utf-8")).hexdigest()
    # Existing browser owners retain their hashes. The portal assigns the
    # customer namespace server-side after authentication.
    return CUSTOMER_OWNER_PREFIX + digest if owner.startswith(CUSTOMER_OWNER_PREFIX) else digest


def _history(
    database: sqlite3.Connection, conversation_id: str, *, for_model: bool = False
) -> list[dict]:
    messages = []
    fields = "question, answer, model_input, model_reply" if for_model else "question, answer, feedback_label"
    rows = database.execute(
        f"SELECT {fields} FROM conversation_turns WHERE conversation_id = ? "
        + ("AND via_gateway = 0 " if for_model else "") + "ORDER BY id",
        (conversation_id,),
    )
    for row in rows:
        question = {"role": "user", "content": row["question"]}
        if for_model and row["model_input"] is not None:
            question["content"] = row["model_input"]
        if not for_model and row["feedback_label"]:
            question["feedback_label"] = row["feedback_label"]
        messages.append(question)
        if for_model and row["model_reply"]:
            messages.extend(json.loads(row["model_reply"]))
        else:
            messages.append({"role": "assistant", "content": row["answer"]})
    return messages


@dataclass
class ConversationTurn:
    store: ConversationStore
    conversation_id: str
    owner_key: str
    _finished: bool = field(default=False, init=False, repr=False)

    @property
    def legacy_history(self) -> list[dict]:
        with closing(self.store._connect()) as database:
            if database.execute(
                "SELECT legacy_context_sent FROM conversations WHERE id = ?",
                (self.conversation_id,),
            ).fetchone()[0]:
                return []

            return _history(database, self.conversation_id, for_model=True)

    def finish(
        self, question: str, answer: str, *, feedback_label: str | None = None,
        sent_legacy_context: bool = False,
    ) -> None:
        if self._finished:
            raise RuntimeError("Conversation turn was already saved")
        title = " ".join(question.split())
        if len(title) > TITLE_LENGTH:
            title = title[:TITLE_LENGTH].rstrip() + "…"
        # Native nanobot owns new transcripts. Cache only a completed, visible exchange for offline viewing.
        with closing(self.store._connect()) as database, database:
            update_title = """
                UPDATE conversations
                SET title = CASE WHEN NOT EXISTS (
                        SELECT 1 FROM conversation_turns WHERE conversation_id = ?
                    ) AND ? != '' THEN ? ELSE title END,
                    updated_at = ?,
                    legacy_context_sent = legacy_context_sent OR ?
                WHERE id = ?
            """
            database.execute(
                update_title,
                (self.conversation_id, title, title, _timestamp(), sent_legacy_context, self.conversation_id),
            )
            database.execute(
                "INSERT INTO conversation_turns "
                "(conversation_id, question, answer, feedback_label, via_gateway) VALUES (?, ?, ?, ?, 1)",
                (self.conversation_id, question, answer, feedback_label),
            )
        self._finished = True


class ConversationStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir.resolve()
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._database = self.data_dir / "conversations.sqlite3"
        self._lock_dir = self.data_dir / "locks"
        self._lock_dir.mkdir(mode=0o700, exist_ok=True)
        with self._lock("schema", nonblocking=False):
            os.close(os.open(self._database, os.O_CREAT | os.O_WRONLY, 0o600))
            with closing(self._connect()) as database:
                database.execute("PRAGMA journal_mode = WAL")
                database.executescript(SCHEMA)
                conversation_columns = {row["name"] for row in database.execute("PRAGMA table_info(conversations)")}
                if "legacy_context_sent" not in conversation_columns:
                    database.execute("ALTER TABLE conversations ADD COLUMN legacy_context_sent INTEGER NOT NULL DEFAULT 0")
                columns = {row["name"] for row in database.execute("PRAGMA table_info(conversation_turns)")}
                if "model_reply" not in columns:
                    database.execute("ALTER TABLE conversation_turns ADD COLUMN model_reply TEXT")
                if "via_gateway" not in columns:
                    database.execute("ALTER TABLE conversation_turns ADD COLUMN via_gateway INTEGER NOT NULL DEFAULT 0")

    def _connect(self) -> sqlite3.Connection:
        database = sqlite3.connect(self._database)
        database.row_factory = sqlite3.Row
        database.execute("PRAGMA foreign_keys = ON")
        return database

    def create(self, owner: str) -> dict:
        now = _timestamp()
        conversation = {
            "id": str(uuid4()), "title": NEW_CONVERSATION_TITLE, "created_at": now, "updated_at": now,
        }
        with closing(self._connect()) as database, database:
            database.execute(
                "INSERT INTO conversations (id, owner_hash, title, created_at, updated_at) "
                "VALUES (:id, :owner_hash, :title, :created_at, :updated_at)",
                {**conversation, "owner_hash": owner_key(owner)},
            )
        return conversation

    def list(self, owner: str) -> list[dict]:
        with closing(self._connect()) as database:
            rows = database.execute(
                f"SELECT {PUBLIC_FIELDS} FROM conversations "
                "WHERE owner_hash = ? ORDER BY updated_at DESC, id",
                (owner_key(owner),),
            )
            return [dict(row) for row in rows]

    def get(self, owner: str, conversation_id: str) -> dict | None:
        with closing(self._connect()) as database:
            row = database.execute(
                f"SELECT {PUBLIC_FIELDS} FROM conversations WHERE owner_hash = ? AND id = ?",
                (owner_key(owner), conversation_id),
            ).fetchone()
            if row is None:
                return None
            with self._lock(row["id"]) as acquired:
                database.execute("BEGIN")
                snapshot = database.execute(
                    f"SELECT {PUBLIC_FIELDS} FROM conversations WHERE id = ?",
                    (row["id"],),
                ).fetchone()
                return {
                    **dict(snapshot),
                    "messages": _history(database, row["id"]),
                    "legacy_count": 2 * database.execute(
                        "SELECT COUNT(*) FROM conversation_turns WHERE conversation_id = ? AND via_gateway = 0",
                        (row["id"],),
                    ).fetchone()[0],
                    "busy": not acquired,
                }

    @contextmanager
    def _lock(self, name: str, *, nonblocking: bool = True) -> Iterator[bool]:
        descriptor = os.open(self._lock_dir / f"{name}.lock", os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
            except BlockingIOError:
                yield False
            else:
                yield True
        finally:
            os.close(descriptor)

    @contextmanager
    def turn(self, owner: str, conversation_id: str) -> Iterator[ConversationTurn]:
        with closing(self._connect()) as database:
            row = database.execute(
                "SELECT id FROM conversations WHERE owner_hash = ? AND id = ?",
                (owner_key(owner), conversation_id),
            ).fetchone()
        if row is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到该对话。")
        with self._lock(row["id"]) as acquired:
            if not acquired:
                raise FeedbackError(HTTPStatus.CONFLICT, "此对话正在处理上一条消息，请稍后重试。")
            yield ConversationTurn(self, row["id"], owner_key(owner))
