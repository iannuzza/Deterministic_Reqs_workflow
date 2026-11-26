"""Incremental, source-distinguished storage for the project's single RAG index."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def rag_database_path(repo_root: Path) -> Path:
    config = repo_root / "config" / "project_context.json"
    context = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
    database = Path(context.get("rag_db_path") or "artifacts/rag/rag_index.sqlite")
    database = (database if database.is_absolute() else repo_root / database).resolve()
    if database == (repo_root / "data" / "canonical" / "canonical_store.sqlite").resolve():
        raise ValueError("The retrieval database must be separate from canonical workflow authority.")
    return database


def prepare_index(database: Path) -> sqlite3.Connection:
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS chunks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, source_file TEXT NOT NULL, page INTEGER NOT NULL,
            section TEXT NOT NULL, source_type TEXT NOT NULL, chunk_index INTEGER NOT NULL,
            start_char INTEGER NOT NULL, end_char INTEGER NOT NULL, chunk_text TEXT NOT NULL,
            normalized_terms TEXT NOT NULL, text_file TEXT NOT NULL, source_sha256 TEXT NOT NULL DEFAULT '');
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(
            chunk_id UNINDEXED, source_file, page, section, source_type, chunk_text);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_terms_fts USING fts5(
            chunk_id UNINDEXED, source_file, page, section, source_type, normalized_terms);
        CREATE TABLE IF NOT EXISTS rag_indexed_sources(
            source_file TEXT PRIMARY KEY, source_sha256 TEXT NOT NULL, input_fingerprint TEXT NOT NULL,
            source_kind TEXT NOT NULL, authored_revision TEXT NOT NULL, indexed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rag_chunk_history(
            history_id INTEGER PRIMARY KEY AUTOINCREMENT, original_chunk_id INTEGER NOT NULL,
            source_file TEXT NOT NULL, source_sha256 TEXT NOT NULL, input_fingerprint TEXT NOT NULL,
            chunk_json TEXT NOT NULL, archived_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rag_page_transcripts(
            source_file TEXT NOT NULL, source_sha256 TEXT NOT NULL, page INTEGER NOT NULL,
            text_sha256 TEXT NOT NULL, text TEXT NOT NULL, text_file TEXT NOT NULL,
            is_current INTEGER NOT NULL, PRIMARY KEY(source_file,source_sha256,page,text_sha256));
    """)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(chunks)")}
    if "source_sha256" not in columns:
        connection.execute("ALTER TABLE chunks ADD COLUMN source_sha256 TEXT NOT NULL DEFAULT ''")
    connection.commit()
    return connection


def replace_source_chunks(
    connection: sqlite3.Connection, source_file: str, source_sha256: str,
    rows: list[dict], *, source_kind: str = "unknown", authored_revision: str = "",
) -> bool:
    fingerprint = hashlib.sha256(json.dumps(
        [source_sha256, rows], sort_keys=True, ensure_ascii=True,
    ).encode("utf-8")).hexdigest()
    previous = connection.execute(
        "SELECT input_fingerprint FROM rag_indexed_sources WHERE source_file=?", (source_file,),
    ).fetchone()
    if previous and previous[0] == fingerprint:
        connection.execute(
            """UPDATE rag_indexed_sources SET
               source_kind=CASE WHEN ?='unknown' THEN source_kind ELSE ? END,
               authored_revision=CASE WHEN ?='' THEN authored_revision ELSE ? END
               WHERE source_file=?""",
            (source_kind, source_kind, authored_revision, authored_revision, source_file),
        )
        return False
    names = [entry[1] for entry in connection.execute("PRAGMA table_info(chunks)")]
    existing = connection.execute("SELECT * FROM chunks WHERE source_file=? ORDER BY id", (source_file,)).fetchall()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for row in existing:
        values = dict(zip(names, row))
        connection.execute(
            """INSERT INTO rag_chunk_history(
                original_chunk_id,source_file,source_sha256,input_fingerprint,chunk_json,archived_at)
               VALUES (?,?,?,?,?,?)""",
            (values["id"], source_file, values.get("source_sha256", ""),
             previous[0] if previous else "legacy-unbound", json.dumps(values, sort_keys=True), now),
        )
    connection.execute("DELETE FROM chunk_fts WHERE source_file=?", (source_file,))
    connection.execute("DELETE FROM chunk_terms_fts WHERE source_file=?", (source_file,))
    connection.execute("DELETE FROM chunks WHERE source_file=?", (source_file,))
    for row in rows:
        cursor = connection.execute(
            """INSERT INTO chunks(source_file,page,section,source_type,chunk_index,start_char,end_char,
                                  chunk_text,normalized_terms,text_file,source_sha256)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (source_file, row["page"], row["section"], row["source_type"], row["chunk_index"],
             row["start_char"], row["end_char"], row["chunk_text"], row["normalized_terms"],
             row["text_file"], source_sha256),
        )
        connection.execute(
            "INSERT INTO chunk_fts VALUES (?,?,?,?,?,?)",
            (cursor.lastrowid, source_file, str(row["page"]), row["section"], row["source_type"], row["chunk_text"]),
        )
        connection.execute(
            "INSERT INTO chunk_terms_fts VALUES (?,?,?,?,?,?)",
            (cursor.lastrowid, source_file, str(row["page"]), row["section"], row["source_type"], row["normalized_terms"]),
        )
    connection.execute(
        "INSERT OR REPLACE INTO rag_indexed_sources VALUES (?,?,?,?,?,?)",
        (source_file, source_sha256, fingerprint, source_kind, authored_revision, now),
    )
    return True


def chunk_index_fingerprint(database: Path) -> str:
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    digest = hashlib.sha256()
    try:
        for row in connection.execute("SELECT id,source_file,page,chunk_text FROM chunks ORDER BY id"):
            digest.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("utf-8"))
    finally:
        connection.close()
    return digest.hexdigest()
