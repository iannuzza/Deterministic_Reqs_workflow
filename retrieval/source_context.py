"""Read exact source context from the configured retrieval index, without PDF I/O."""

from __future__ import annotations

import sqlite3
from pathlib import Path
import json
from retrieval.index_store import rag_database_path


def retrieve_page_evidence(database: Path, source_file: str, source_sha256: str, page: int) -> dict:
    """Fetch text, original visual pixels and layout through the same RAG DB."""
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name='source_evidence_pages'",
        ).fetchone():
            raise ValueError("The unified RAG has no graphical source cache.")
        stored = connection.execute(
            """SELECT text,layout_json,vector_json,page_png,geometry_json FROM source_evidence_pages
                WHERE source_file=? AND sha256=? AND page=?""",
            (source_file, source_sha256, page),
        ).fetchone()
    finally:
        connection.close()
    if stored is None:
        raise ValueError("The requested source/revision/page is not cached in the unified RAG.")
    return {
        "source_file": source_file, "source_sha256": source_sha256, "page": page,
        "text": stored["text"], "layout": json.loads(stored["layout_json"]),
        "vectors": json.loads(stored["vector_json"]), "page_png": stored["page_png"],
        "geometry": json.loads(stored["geometry_json"]),
        "interpretation_status": "Original source evidence; OCR/semantic coverage is separately reviewed.",
    }


def retrieve_cached_page_evidence(repo_root: Path, source_file: str, page: int) -> dict:
    """Resolve the configured cached revision head and return one page without PDF fallback."""
    database = rag_database_path(repo_root)
    if not database.is_absolute():
        database = repo_root / database
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        revision = connection.execute(
            "SELECT sha256 FROM source_evidence_heads WHERE source_file=?",
            (source_file,),
        ).fetchone()
    finally:
        connection.close()
    if revision is None:
        raise ValueError(f"No cached source revision is configured for {source_file}.")
    return retrieve_page_evidence(database, source_file, str(revision[0]), page)


def retrieve_source_context(
    repo_root: Path, source_file: str, *, database_path: Path | None = None, source_sha256: str = "",
) -> dict:
    database = database_path or rag_database_path(repo_root)
    if not database.is_absolute():
        database = repo_root / database
    result = {
        "database": str(database), "source_file": source_file,
        "status": "NOT_INDEXED", "page_texts": [], "chunks": [], "issues": [],
        "source_revision_check": "NOT_CHECKED: the chunk index does not bind source PDF revision hashes.",
    }
    if not database.is_file():
        result.update(status="NOT_CHECKED", issues=["The configured retrieval database does not exist."])
        return result
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_evidence_revisions'",
        ).fetchone():
            revision = connection.execute(
                "SELECT sha256,page_count FROM source_evidence_revisions WHERE source_file=? AND sha256=?",
                (source_file, source_sha256),
            ).fetchone() if source_sha256 else connection.execute(
                """SELECT r.sha256,r.page_count FROM source_evidence_revisions r
                     JOIN source_evidence_heads h ON h.source_file=r.source_file AND h.sha256=r.sha256
                    WHERE r.source_file=?""", (source_file,),
            ).fetchone()
            if revision:
                pages = connection.execute(
                    "SELECT page,text FROM source_evidence_pages WHERE source_file=? AND sha256=? ORDER BY page",
                    (source_file, revision["sha256"]),
                ).fetchall()
                if [row["page"] for row in pages] != list(range(1, revision["page_count"] + 1)):
                    result.update(status="NOT_CHECKED", issues=["The revision cache lacks complete page coverage."])
                    return result
                result.update(
                    status="INDEXED", page_texts=[row["text"] for row in pages],
                    source_sha256=revision["sha256"],
                    chunks=[{"chunk_id": f"{revision['sha256']}:p{row['page']}", "page": row["page"]}
                            for row in pages],
                    source_revision_check="SHA-256 matches the requested immutable cached source revision.",
                )
                return result
            if source_sha256 and connection.execute(
                "SELECT 1 FROM source_evidence_heads WHERE source_file=?", (source_file,),
            ).fetchone():
                result.update(status="NOT_CHECKED", issues=["The requested source revision is not cached; no PDF fallback was used."])
                return result
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(chunks)")}
        required = {"id", "source_file", "page", "chunk_index", "start_char", "end_char", "chunk_text"}
        if not required.issubset(columns):
            result.update(status="NOT_CHECKED", issues=["The retrieval index lacks the source-span chunk schema."])
            return result
        section = "section" if "section" in columns else "''"
        rows = connection.execute(
            f"""SELECT id AS chunk_id, source_file, page, chunk_index, start_char, end_char,
                       chunk_text, {section} AS section
                  FROM chunks WHERE source_file = ?
                 ORDER BY page, start_char, chunk_index, id""",
            (source_file,),
        ).fetchall()
    finally:
        connection.close()
    if not rows:
        result["issues"] = ["This exact source_file is absent from the configured RAG index; no PDF fallback was used."]
        return result
    pages: dict[int, list[str | None]] = {}
    for row in rows:
        first, last, page, text = row["start_char"], row["end_char"], row["page"], row["chunk_text"]
        if (
            type(page) is not int or page < 1 or type(first) is not int or type(last) is not int
            or first < 0 or last < first or not isinstance(text, str) or last - first != len(text)
        ):
            result.update(status="NOT_CHECKED", issues=["The index contains invalid page/character spans."])
            return result
        values = pages.setdefault(page, [])
        if len(values) < last:
            values.extend([None] * (last - len(values)))
        for offset, character in enumerate(text, first):
            if values[offset] is not None and values[offset] != character:
                result.update(status="NOT_CHECKED", issues=["Indexed chunks disagree on overlapping source text."])
                return result
            values[offset] = character
    missing = [page for page, values in pages.items() if any(value is None for value in values)]
    if missing:
        result.update(status="NOT_CHECKED", issues=[
            "Indexed character coverage is incomplete on pages: " + ", ".join(map(str, missing)),
        ])
        return result
    result.update(
        status="INDEXED",
        page_texts=["".join(character for character in pages.get(page, []) if character is not None)
                    for page in range(1, max(pages) + 1)],
        chunks=[dict(row) for row in rows],
    )
    return result
