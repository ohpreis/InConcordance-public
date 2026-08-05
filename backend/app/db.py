from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DB_PATH = Path(os.getenv("RESEARCH_TOOL_DB", Path.cwd() / "data" / "research_tool.sqlite"))


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) for row in rows if row is not None]


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def json_loads(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS llm_connections (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                name TEXT NOT NULL,
                base_url TEXT NOT NULL,
                model TEXT NOT NULL,
                api_key TEXT,
                connected INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                folder TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS libraries (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                prompt TEXT NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL,
                mode TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                search_plan_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS articles (
                id TEXT PRIMARY KEY,
                library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                newspaper TEXT NOT NULL,
                published_date TEXT NOT NULL,
                page_label TEXT NOT NULL,
                source_url TEXT NOT NULL,
                image_url TEXT,
                ocr_text TEXT NOT NULL,
                snippet TEXT NOT NULL,
                relevance_score REAL NOT NULL DEFAULT 0,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quote_candidates (
                id TEXT PRIMARY KEY,
                library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
                article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
                quote TEXT NOT NULL,
                speaker TEXT NOT NULL,
                confidence REAL NOT NULL,
                context TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                library_id TEXT REFERENCES libraries(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                step TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS api_requests (
                id TEXT PRIMARY KEY,
                library_id TEXT REFERENCES libraries(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                url TEXT NOT NULL,
                status_code INTEGER,
                request_json TEXT NOT NULL DEFAULT '{}',
                response_path TEXT,
                error TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        migrate_schema(conn)


def migrate_schema(conn: sqlite3.Connection) -> None:
    quote_columns = {row[1] for row in conn.execute("PRAGMA table_info(quote_candidates)").fetchall()}
    if "verification_status" not in quote_columns:
        conn.execute(
            "ALTER TABLE quote_candidates ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'suggested'"
        )
    if "original_quote" not in quote_columns:
        conn.execute("ALTER TABLE quote_candidates ADD COLUMN original_quote TEXT")
    if "verified_at" not in quote_columns:
        conn.execute("ALTER TABLE quote_candidates ADD COLUMN verified_at TEXT")
    conn.execute(
        """
        UPDATE quote_candidates
        SET original_quote = quote
        WHERE original_quote IS NULL OR TRIM(original_quote) = ''
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quote_pins (
            id TEXT PRIMARY KEY,
            library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
            quote_id TEXT NOT NULL REFERENCES quote_candidates(id) ON DELETE CASCADE,
            note TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(library_id, quote_id)
        )
        """
    )
    llm_columns = {row[1] for row in conn.execute("PRAGMA table_info(llm_connections)").fetchall()}
    if "context_window" not in llm_columns:
        conn.execute(
            "ALTER TABLE llm_connections ADD COLUMN context_window INTEGER NOT NULL DEFAULT 4096"
        )
    if "is_active" not in llm_columns:
        conn.execute("ALTER TABLE llm_connections ADD COLUMN is_active INTEGER NOT NULL DEFAULT 0")
    _dedupe_llm_connections_by_provider(conn)
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_llm_connections_provider ON llm_connections(provider)"
    )
    active_count = conn.execute(
        "SELECT COUNT(*) FROM llm_connections WHERE is_active = 1"
    ).fetchone()[0]
    if active_count == 0:
        conn.execute(
            """
            UPDATE llm_connections
            SET is_active = 1
            WHERE id = (
                SELECT id FROM llm_connections ORDER BY updated_at DESC LIMIT 1
            )
            """
        )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS library_saved_answers (
            id TEXT PRIMARY KEY,
            library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
            question TEXT NOT NULL,
            answer_text TEXT NOT NULL,
            copy_text TEXT NOT NULL,
            sources_json TEXT NOT NULL DEFAULT '[]',
            mode TEXT NOT NULL,
            citation_notice TEXT,
            note TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    project_columns = {row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if "archived_at" not in project_columns:
        conn.execute("ALTER TABLE projects ADD COLUMN archived_at TEXT")


def _dedupe_llm_connections_by_provider(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, provider FROM llm_connections ORDER BY updated_at DESC, created_at DESC"
    ).fetchall()
    seen_providers: set[str] = set()
    for row in rows:
        provider = row["provider"]
        if provider in seen_providers:
            conn.execute("DELETE FROM llm_connections WHERE id = ?", (row["id"],))
        else:
            seen_providers.add(provider)
