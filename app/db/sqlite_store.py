import sqlite3
import json
import hashlib
import threading
import os
import logging

logger = logging.getLogger("prantoledger.db")

DB_PATH = os.getenv("AUDIT_DB_PATH", "./data/auditor.db")
_LOCK = threading.Lock()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT    NOT NULL DEFAULT (datetime('now')),
    ticket_id       TEXT    NOT NULL,
    request_hash    TEXT    NOT NULL,            -- sha256 of canonical complaint+history
    verdict         TEXT    NOT NULL,
    case_type       TEXT    NOT NULL,
    severity        TEXT    NOT NULL,
    department      TEXT    NOT NULL,
    human_review    INTEGER NOT NULL,
    safety_flags    TEXT    NOT NULL DEFAULT '', -- comma-separated
    latency_ms      INTEGER NOT NULL,
    used_llm        INTEGER NOT NULL DEFAULT 0,
    groq_attempts   INTEGER NOT NULL DEFAULT 0, -- number of pool keys tried (0 = LLM skipped)
    groq_last_alias TEXT    NOT NULL DEFAULT '' -- e.g. 'key#3' (alias only, never the key value)
);
CREATE INDEX IF NOT EXISTS idx_audit_ticket ON audit_log(ticket_id);

CREATE TABLE IF NOT EXISTS decision_cache (
    request_hash    TEXT PRIMARY KEY,
    response_json   TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS safety_flags (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT NOT NULL DEFAULT (datetime('now')),
    ticket_id       TEXT NOT NULL,
    flag_kind       TEXT NOT NULL,   -- prompt_injection | phishing | suspicious_url
    snippet         TEXT NOT NULL    -- first 200 chars only
);
"""

def _connect():
    # Ensure directory exists and file has chmod 600 if newly created
    db_dir = os.path.dirname(DB_PATH)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)
    
    file_existed = os.path.exists(DB_PATH)
    c = sqlite3.connect(DB_PATH, timeout=5, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")
    c.row_factory = sqlite3.Row
    
    if not file_existed:
        try:
            os.chmod(DB_PATH, 0o600)
        except Exception as e:
            logger.warning(f"Could not set chmod 600 on {DB_PATH}: {e}")
            
    return c

def init_db():
    try:
        with _LOCK, _connect() as c:
            c.executescript(SCHEMA_SQL)
    except Exception as e:
        logger.error(f"Failed to initialize SQLite DB: {e}")

def cache_key(complaint: str, history: list) -> str:
    canon = json.dumps({"c": complaint, "h": history}, sort_keys=True, default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()

def get_cached(key: str):
    try:
        with _LOCK, _connect() as c:
            row = c.execute("SELECT response_json FROM decision_cache WHERE request_hash=?", (key,)).fetchone()
            return json.loads(row["response_json"]) if row else None
    except Exception as e:
        logger.warning(f"Cache get failed: {e}")
        return None

def put_cached(key: str, response: dict):
    try:
        with _LOCK, _connect() as c:
            c.execute(
                "INSERT OR REPLACE INTO decision_cache(request_hash, response_json) VALUES(?,?)",
                (key, json.dumps(response)),
            )
    except Exception as e:
        logger.warning(f"Cache put failed: {e}")

def log_audit(row: dict):
    try:
        with _LOCK, _connect() as c:
            c.execute(
                "INSERT INTO audit_log(ticket_id, request_hash, verdict, case_type, severity, "
                "department, human_review, safety_flags, latency_ms, used_llm, groq_attempts, groq_last_alias) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["ticket_id"],
                    row.get("request_hash", ""),
                    row["verdict"],
                    row["case_type"],
                    row["severity"],
                    row["department"],
                    int(row["human_review"]),
                    row.get("safety_flags", ""),
                    row["latency_ms"],
                    int(row.get("used_llm", False)),
                    row.get("groq_attempts", 0),
                    row.get("groq_last_alias", "")
                ),
            )
    except Exception as e:
        logger.warning(f"Audit log failed: {e}")

def flag_safety(ticket_id: str, kind: str, snippet: str):
    try:
        with _LOCK, _connect() as c:
            c.execute(
                "INSERT INTO safety_flags(ticket_id, flag_kind, snippet) VALUES(?,?,?)",
                (ticket_id, kind, snippet[:200]),
            )
    except Exception as e:
        logger.warning(f"Safety flag log failed: {e}")

def get_audit_logs(limit: int = 15) -> list:
    try:
        with _LOCK, _connect() as c:
            rows = c.execute(
                "SELECT ts, ticket_id, verdict, case_type, severity, department, human_review, used_llm, groq_attempts, groq_last_alias, latency_ms "
                "FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        logger.warning(f"Failed to fetch audit logs: {e}")
        return []

def get_audit_logs_paginated(limit: int = 10, offset: int = 0) -> list:
    try:
        with _LOCK, _connect() as c:
            rows = c.execute(
                "SELECT ts, ticket_id, verdict, case_type, severity, department, human_review, used_llm, groq_attempts, groq_last_alias, latency_ms "
                "FROM audit_log ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset)
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        logger.warning(f"Failed to fetch paginated audit logs: {e}")
        return []

def get_audit_count() -> int:
    try:
        with _LOCK, _connect() as c:
            row = c.execute("SELECT COUNT(*) as cnt FROM audit_log").fetchone()
            return row["cnt"] if row else 0
    except Exception as e:
        logger.warning(f"Failed to count audit logs: {e}")
        return 0


