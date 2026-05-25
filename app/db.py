from __future__ import annotations

import json

import secrets

import sqlite3

from datetime import datetime, timedelta, timezone

from pathlib import Path

from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = BASE_DIR / "data"

DB_PATH = DATA_DIR / "db" / "app.sqlite3"

def get_conn() -> sqlite3.Connection:

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row

    return conn

def _has_col(conn: sqlite3.Connection, table: str, col: str) -> bool:

    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()

    return any(r["name"] == col for r in rows)

def _add_col(conn: sqlite3.Connection, table: str, col: str, sql_type: str) -> None:

    if not _has_col(conn, table, col):

        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {sql_type}")

def init_db() -> None:

    with get_conn() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'operador',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS learned_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                rule_json TEXT NOT NULL,
                table_code TEXT NOT NULL,
                table_id TEXT,
                table_description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                hits INTEGER DEFAULT 0
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS process_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                xml_name TEXT,
                erp_name TEXT,
                tables_name TEXT,
                summary_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        _add_col(conn, "process_history", "user_id", "INTEGER")

        _add_col(conn, "process_history", "user_name", "TEXT")

        _add_col(conn, "process_history", "result_json", "TEXT")

        _add_col(conn, "process_history", "divergences_count", "INTEGER DEFAULT 0")

        conn.commit()

def get_user_count() -> int:

    with get_conn() as conn:

        row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()

        return int(row["total"])

def create_user(name: str, username: str, password_hash: str, role: str = "operador") -> int:

    with get_conn() as conn:

        cur = conn.execute(

            "INSERT INTO users(name, username, password_hash, role) VALUES (?, ?, ?, ?)",

            (name.strip(), username.strip().lower(), password_hash, role),

        )

        return int(cur.lastrowid)

def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:

    with get_conn() as conn:

        row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()

        return dict(row) if row else None

def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:

    with get_conn() as conn:

        row = conn.execute("SELECT id, name, username, role, active, created_at FROM users WHERE id = ?", (user_id,)).fetchone()

        return dict(row) if row else None

def create_session(user_id: int, days: int = 7) -> str:

    token = secrets.token_urlsafe(32)

    expires = datetime.now(timezone.utc) + timedelta(days=days)

    with get_conn() as conn:

        conn.execute(

            "INSERT INTO sessions(token, user_id, expires_at) VALUES (?, ?, ?)",

            (token, user_id, expires.isoformat()),

        )

    return token

def get_session_user(token: str) -> Optional[Dict[str, Any]]:

    if not token:

        return None

    now = datetime.now(timezone.utc).isoformat()

    with get_conn() as conn:

        row = conn.execute(

            """
            SELECT u.id, u.name, u.username, u.role, u.active, u.created_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ? AND s.expires_at > ? AND u.active = 1
            """,

            (token, now),

        ).fetchone()

        return dict(row) if row else None

def delete_session(token: str) -> None:

    with get_conn() as conn:

        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))

def set_setting(key: str, value: Any) -> None:

    with get_conn() as conn:

        conn.execute(

            "INSERT INTO app_settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",

            (key, json.dumps(value, ensure_ascii=False)),

        )

def get_setting(key: str, default: Any = None) -> Any:

    with get_conn() as conn:

        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()

    if not row:

        return default

    try:

        return json.loads(row["value"])

    except json.JSONDecodeError:

        return default

def save_history(xml_name: str, erp_name: str, tables_name: str, summary: Dict[str, Any], result: Dict[str, Any], user: Dict[str, Any]) -> int:

    with get_conn() as conn:

        cur = conn.execute(

            """
            INSERT INTO process_history(
                xml_name, erp_name, tables_name, summary_json, result_json, user_id, user_name, divergences_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,

            (

                xml_name,

                erp_name,

                tables_name,

                json.dumps(summary, ensure_ascii=False),

                json.dumps(result, ensure_ascii=False),

                user.get("id"),

                user.get("name") or user.get("username"),

                int(summary.get("total_divergencias") or len(result.get("divergences", [])) or 0),

            ),

        )

        return int(cur.lastrowid)

def list_history(limit: int = 50) -> List[Dict[str, Any]]:

    with get_conn() as conn:

        rows = conn.execute("SELECT * FROM process_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    out = []

    for r in rows:

        d = dict(r)

        try:

            d["summary"] = json.loads(d.pop("summary_json") or "{}")

        except json.JSONDecodeError:

            d["summary"] = {}

        d.pop("result_json", None)

        out.append(d)

    return out

def get_history(history_id: int) -> Optional[Dict[str, Any]]:

    with get_conn() as conn:

        row = conn.execute("SELECT * FROM process_history WHERE id = ?", (history_id,)).fetchone()

    if not row:

        return None

    d = dict(row)

    try:

        d["summary"] = json.loads(d.pop("summary_json") or "{}")

    except json.JSONDecodeError:

        d["summary"] = {}

    try:

        d["result"] = json.loads(d.pop("result_json") or "{}")

    except json.JSONDecodeError:

        d["result"] = {}

    return d

def create_rule(rule: Dict[str, Any], table_code: str, table_id: str = "", table_description: str = "", name: str = "") -> int:

    with get_conn() as conn:

        cur = conn.execute(

            "INSERT INTO learned_rules(name, rule_json, table_code, table_id, table_description) VALUES (?, ?, ?, ?, ?)",

            (name, json.dumps(rule, ensure_ascii=False), table_code, table_id, table_description),

        )

        return int(cur.lastrowid)

def list_rules() -> List[Dict[str, Any]]:

    with get_conn() as conn:

        rows = conn.execute("SELECT * FROM learned_rules ORDER BY id DESC").fetchall()

    out = []

    for r in rows:

        d = dict(r)

        try:

            d["rule"] = json.loads(d.pop("rule_json") or "{}")

        except json.JSONDecodeError:

            d["rule"] = {}

        out.append(d)

    return out

def delete_rule(rule_id: int) -> None:

    with get_conn() as conn:

        conn.execute("DELETE FROM learned_rules WHERE id = ?", (rule_id,))
