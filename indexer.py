"""Extract PDF pages and persist original and normalized text in SQLite."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata

from PyPDF2 import PdfReader

import database


def normalize_text(text: str) -> str:
    """Lowercase, remove accents, and retain only searchable word characters."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def index_documents(
    database_path: str | Path = database.DATABASE_PATH,
) -> tuple[int, list[str]]:
    """Index each not-yet-indexed PDF and return success count and errors."""
    indexed = 0
    errors: list[str] = []

    for document in database.unindexed_documents(database_path):
        pdf_path = database.ROOT_DIR / document["local_path"]
        extracted_pages: list[tuple[int, str, str]] = []
        extraction_error: str | None = None

        try:
            reader = PdfReader(str(pdf_path), strict=False)
            for page_number, page in enumerate(reader.pages, start=1):
                original_text = page.extract_text() or ""
                extracted_pages.append(
                    (page_number, original_text, normalize_text(original_text))
                )
            if not any(page[1].strip() for page in extracted_pages):
                extraction_error = "El PDF no contiene texto extraíble."
        except Exception as error:
            extraction_error = f"No se pudo extraer el texto: {error}"

        try:
            database.save_pages(
                document["id"],
                extracted_pages,
                extraction_error,
                database_path,
            )
        except Exception as error:
            errors.append(f"{document['original_filename']}: error al guardar índice: {error}")
            continue

        if extraction_error:
            errors.append(f"{document['original_filename']}: {extraction_error}")
        else:
            indexed += 1

    return indexed, errors
