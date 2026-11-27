"""Levenshtein-based search over the persistent page index."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TypedDict

import Levenshtein

import database
from indexer import normalize_text


SIMILARITY_THRESHOLD = 0.62
CONTEXT_CHARACTERS = 180


class SearchResult(TypedDict):
    document_id: int
    title: str
    original_filename: str
    url: str
    page_number: int
    excerpt: str
    score: float
    score_percent: int


def _best_page_match(text: str, normalized_query: str) -> tuple[float, str]:
    """Compare a query to nearby word windows and return its best context."""
    query_words = normalized_query.split()
    if not query_words:
        return 0.0, ""

    tokens = list(re.finditer(r"\w+", text, flags=re.UNICODE))
    normalized_tokens = [normalize_text(token.group()) for token in tokens]
    if not tokens:
        return 0.0, ""

    minimum_size = max(1, len(query_words) - 1)
    maximum_size = min(len(tokens), len(query_words) + 1)
    if len(query_words) > 40:
        return 0.0, ""

    best_score = 0.0
    best_start = best_end = 0
    for window_size in range(minimum_size, maximum_size + 1):
        for start in range(0, len(tokens) - window_size + 1):
            end = start + window_size
            candidate = " ".join(normalized_tokens[start:end])
            score = Levenshtein.ratio(normalized_query, candidate)
            if score > best_score:
                best_score = score
                best_start = tokens[start].start()
                best_end = tokens[end - 1].end()

    if not best_end:
        return 0.0, ""
    excerpt_start = max(0, best_start - CONTEXT_CHARACTERS)
    excerpt_end = min(len(text), best_end + CONTEXT_CHARACTERS)
    excerpt = re.sub(r"\s+", " ", text[excerpt_start:excerpt_end]).strip()
    if excerpt_start:
        excerpt = "..." + excerpt
    if excerpt_end < len(text):
        excerpt += "..."
    return best_score, excerpt


def search_documents(
    query: str,
    database_path: str | Path = database.DATABASE_PATH,
    *,
    threshold: float = SIMILARITY_THRESHOLD,
) -> list[SearchResult]:
    """Return one highest-scoring page per PDF, ordered by similarity."""
    normalized_query = normalize_text(query)
    if not normalized_query:
        return []

    with database.database_session(database_path) as connection:
        rows = connection.execute(
            """SELECT d.id, d.original_url, d.link_text, d.original_filename,
                      p.page_number, p.original_text
               FROM pages AS p
               JOIN documents AS d ON d.id = p.document_id
               WHERE d.extraction_error IS NULL
               ORDER BY d.id, p.page_number"""
        ).fetchall()

    best_by_document: dict[int, SearchResult] = {}
    for row in rows:
        score, excerpt = _best_page_match(row["original_text"], normalized_query)
        if score < threshold:
            continue
        result = SearchResult({
            "document_id": row["id"],
            "title": row["link_text"] or row["original_filename"],
            "original_filename": row["original_filename"],
            "url": row["original_url"],
            "page_number": row["page_number"],
            "excerpt": excerpt,
            "score": score,
            "score_percent": round(score * 100),
        })
        previous = best_by_document.get(row["id"])
        if previous is None or score > previous["score"]:
            best_by_document[row["id"]] = result

    return sorted(
        best_by_document.values(),
        key=lambda result: result["score"],
        reverse=True,
    )
