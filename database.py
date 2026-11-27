"""SQLite persistence for source URLs, downloaded PDFs, and extracted pages."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator


ROOT_DIR = Path(__file__).resolve().parent
DATABASE_PATH = ROOT_DIR / "data" / "actas.db"
PDF_DIRECTORY = ROOT_DIR / "storage" / "pdfs"


def connect_db(database_path: str | Path = DATABASE_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with named rows and foreign keys enabled."""
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_session(
    database_path: str | Path = DATABASE_PATH,
) -> Generator[sqlite3.Connection, None, None]:
    """Commit or roll back a database operation and always close its connection."""
    connection = connect_db(database_path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db(database_path: str | Path = DATABASE_PATH) -> None:
    """Create the tables used by the application when they do not exist."""
    with database_session(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY,
                url TEXT NOT NULL UNIQUE,
                added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY,
                original_url TEXT NOT NULL UNIQUE,
                source_url TEXT NOT NULL,
                link_text TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                local_path TEXT NOT NULL UNIQUE,
                sha256 TEXT NOT NULL,
                downloaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                indexed_at TEXT,
                extraction_error TEXT
            );

            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES documents(id)
                    ON DELETE CASCADE,
                page_number INTEGER NOT NULL,
                original_text TEXT NOT NULL,
                normalized_text TEXT NOT NULL,
                UNIQUE(document_id, page_number)
            );
            """
        )


def add_source(url: str, database_path: str | Path = DATABASE_PATH) -> bool:
    """Persist a URL to scan; return False when it was already registered."""
    with database_session(database_path) as connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO sources (url) VALUES (?)", (url,)
        )
        return cursor.rowcount == 1


def delete_source(source_id: int, database_path: str | Path = DATABASE_PATH) -> bool:
    """Delete a registered source and report whether it existed."""
    with database_session(database_path) as connection:
        cursor = connection.execute(
            "DELETE FROM sources WHERE id = ?", (source_id,)
        )
        return cursor.rowcount == 1


def list_sources(database_path: str | Path = DATABASE_PATH) -> list[sqlite3.Row]:
    with database_session(database_path) as connection:
        return connection.execute(
            "SELECT id, url, added_at FROM sources ORDER BY id"
        ).fetchall()


def list_documents(database_path: str | Path = DATABASE_PATH) -> list[sqlite3.Row]:
    with database_session(database_path) as connection:
        return connection.execute(
            """SELECT id, original_url, source_url, link_text, original_filename,
                      local_path, downloaded_at, indexed_at, extraction_error
               FROM documents ORDER BY id"""
        ).fetchall()


def document_for_url(
    url: str, database_path: str | Path = DATABASE_PATH
) -> sqlite3.Row | None:
    with database_session(database_path) as connection:
        return connection.execute(
            "SELECT * FROM documents WHERE original_url = ?", (url,)
        ).fetchone()


def save_document(
    *,
    original_url: str,
    source_url: str,
    link_text: str,
    original_filename: str,
    local_path: str,
    sha256: str,
    database_path: str | Path = DATABASE_PATH,
) -> int:
    """Insert a downloaded document and return its database ID."""
    with database_session(database_path) as connection:
        cursor = connection.execute(
            """INSERT INTO documents
               (original_url, source_url, link_text, original_filename,
                local_path, sha256)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                original_url,
                source_url,
                link_text,
                original_filename,
                local_path,
                sha256,
            ),
        )
        if cursor.lastrowid is None:
            raise sqlite3.DatabaseError("SQLite no devolvió el ID del documento insertado.")
        return cursor.lastrowid


def update_document(
    document_id: int,
    *,
    source_url: str,
    link_text: str,
    original_filename: str,
    local_path: str,
    sha256: str,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    """Refresh metadata after restoring a previously missing local PDF."""
    with database_session(database_path) as connection:
        connection.execute(
            """UPDATE documents
               SET source_url = ?, link_text = ?, original_filename = ?,
                   local_path = ?, sha256 = ?, downloaded_at = CURRENT_TIMESTAMP,
                   indexed_at = NULL, extraction_error = NULL
               WHERE id = ?""",
            (
                source_url,
                link_text,
                original_filename,
                local_path,
                sha256,
                document_id,
            ),
        )
        connection.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))


def unindexed_documents(
    database_path: str | Path = DATABASE_PATH,
) -> list[sqlite3.Row]:
    with database_session(database_path) as connection:
        return connection.execute(
            """SELECT id, original_url, link_text, original_filename, local_path
               FROM documents WHERE indexed_at IS NULL ORDER BY id"""
        ).fetchall()


def save_pages(
    document_id: int,
    pages: list[tuple[int, str, str]],
    extraction_error: str | None,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    """Replace a document's page index and mark the extraction attempt."""
    with database_session(database_path) as connection:
        connection.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
        connection.executemany(
            """INSERT INTO pages
               (document_id, page_number, original_text, normalized_text)
               VALUES (?, ?, ?, ?)""",
            [
                (document_id, page_number, original_text, normalized_text)
                for page_number, original_text, normalized_text in pages
            ],
        )
        connection.execute(
            """UPDATE documents
               SET indexed_at = CURRENT_TIMESTAMP, extraction_error = ?
               WHERE id = ?""",
            (extraction_error, document_id),
        )
