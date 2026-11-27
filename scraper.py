"""Bounded web crawler and persistent PDF downloader."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import re
import time
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

import database


DEFAULT_SOURCE = "https://fi-ing.unison.mx/actas/"
MAX_PAGES_PER_SOURCE = 60
MAX_DEPTH = 4
MAX_PDF_BYTES = 50 * 1024 * 1024
REQUEST_DELAY_SECONDS = 0.8
REQUEST_TIMEOUT_SECONDS = 15
USER_AGENT = "ActasFinder/1.0 (educational project)"
RELEVANT_TERMS = re.compile(
    r"\b(actas?|acuerdos?|sesiones?|consejo|colegio)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PdfLink:
    url: str
    label: str


@dataclass
class ScanReport:
    found: int = 0
    downloaded: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


def _normalized_url(url: str) -> str:
    return urldefrag(url.strip())[0]


def _is_pdf_path(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(".pdf")


def _is_relevant_page(url: str, label: str) -> bool:
    if RELEVANT_TERMS.search(f"{label} {urlsplit(url).path}"):
        return True
    return bool(re.fullmatch(r"\s*20\d{2}\s*", label))


def _is_relevant_pdf(url: str, label: str) -> bool:
    return bool(RELEVANT_TERMS.search(f"{label} {urlsplit(url).path}"))


def _label_for_link(anchor, absolute_url: str) -> str:
    label = anchor.get_text(" ", strip=True)
    if label:
        return label
    title = anchor.get("title", "").strip()
    if title:
        return title
    filename = unquote(Path(urlsplit(absolute_url).path).name)
    return filename or absolute_url


def discover_pdfs(
    source_url: str,
    *,
    max_pages: int = MAX_PAGES_PER_SOURCE,
    max_depth: int = MAX_DEPTH,
    delay: float = REQUEST_DELAY_SECONDS,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
    session: requests.Session | None = None,
) -> tuple[list[PdfLink], list[str]]:
    """Follow relevant same-site pages and return PDF links plus page errors."""
    owns_session = session is None
    http = session or requests.Session()
    http.headers.update({"User-Agent": USER_AGENT})
    source_host = (urlsplit(source_url).hostname or "").lower()
    pending = deque([(source_url, 0)])
    visited: set[str] = set()
    queued = {_normalized_url(source_url)}
    pdfs: dict[str, PdfLink] = {}
    errors: list[str] = []
    requests_made = 0

    try:
        while pending and len(visited) < max_pages:
            page_url, depth = pending.popleft()
            page_url = _normalized_url(page_url)
            if page_url in visited:
                continue
            visited.add(page_url)
            if requests_made and delay:
                time.sleep(delay)
            requests_made += 1

            try:
                response = http.get(page_url, timeout=timeout)
                response.raise_for_status()
            except requests.RequestException as error:
                errors.append(f"{page_url}: {error}")
                continue

            content_type = response.headers.get("Content-Type", "").lower()
            if "application/pdf" in content_type or _is_pdf_path(response.url):
                pdfs.setdefault(
                    _normalized_url(response.url),
                    PdfLink(response.url, unquote(Path(urlsplit(response.url).path).name)),
                )
                continue

            soup = BeautifulSoup(response.content, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = anchor.get("href")
                if not isinstance(href, str):
                    continue
                absolute_url = _normalized_url(urljoin(response.url, href))
                parts = urlsplit(absolute_url)
                if parts.scheme not in {"http", "https"}:
                    continue
                label = _label_for_link(anchor, absolute_url)

                if _is_pdf_path(absolute_url):
                    if _is_relevant_pdf(absolute_url, label):
                        pdfs.setdefault(absolute_url, PdfLink(absolute_url, label))
                    continue

                same_host = (parts.hostname or "").lower() == source_host
                if (
                    same_host
                    and depth < max_depth
                    and _is_relevant_page(absolute_url, label)
                    and absolute_url not in queued
                ):
                    pending.append((absolute_url, depth + 1))
                    queued.add(absolute_url)
    finally:
        if owns_session:
            http.close()

    return list(pdfs.values()), errors


def _safe_filename(url: str) -> tuple[str, str]:
    original = unquote(Path(urlsplit(url).path).name) or "documento.pdf"
    original = Path(original).name
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", original).strip("._")
    if not safe:
        safe = "documento.pdf"
    if not safe.lower().endswith(".pdf"):
        safe += ".pdf"
    return original, safe


def _write_without_overwriting(content: bytes, filename: str, url: str) -> Path:
    database.PDF_DIRECTORY.mkdir(parents=True, exist_ok=True)
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    url_tag = sha256(url.encode("utf-8")).hexdigest()[:10]
    candidates = [filename, f"{stem}-{url_tag}{suffix}"]
    candidates.extend(f"{stem}-{url_tag}-{number}{suffix}" for number in range(2, 1000))

    for candidate in candidates:
        target = database.PDF_DIRECTORY / candidate
        try:
            descriptor = target.open("xb")
        except FileExistsError:
            continue
        try:
            with descriptor:
                descriptor.write(content)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target

    raise OSError(f"No se encontró un nombre libre para {filename}")


def _download_pdf(
    link: PdfLink,
    source_url: str,
    *,
    session: requests.Session,
    database_path: str | Path = database.DATABASE_PATH,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> None:
    response = session.get(link.url, timeout=timeout, stream=True)
    try:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        if "application/pdf" not in content_type and not _is_pdf_path(link.url):
            raise ValueError("El enlace no respondió como un PDF")

        content = bytearray()
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            content.extend(chunk)
            if len(content) > MAX_PDF_BYTES:
                raise ValueError("El PDF excede el límite de 50 MB")
    finally:
        response.close()

    if b"%PDF" not in content[:1024]:
        raise ValueError("La respuesta no contiene una cabecera PDF válida")

    original_filename, safe_filename = _safe_filename(link.url)
    local_file = _write_without_overwriting(bytes(content), safe_filename, link.url)
    try:
        existing = database.document_for_url(link.url, database_path)
        document_values = {
            "source_url": source_url,
            "link_text": link.label,
            "original_filename": original_filename,
            "local_path": str(local_file.relative_to(database.ROOT_DIR)),
            "sha256": sha256(content).hexdigest(),
            "database_path": database_path,
        }
        if existing:
            database.update_document(existing["id"], **document_values)
        else:
            database.save_document(original_url=link.url, **document_values)
    except Exception:
        local_file.unlink(missing_ok=True)
        raise


def scan_sources(
    database_path: str | Path = database.DATABASE_PATH,
    *,
    delay: float = REQUEST_DELAY_SECONDS,
) -> ScanReport:
    """Scan all registered sources; failures are reported without stopping."""
    report = ScanReport()
    sources = database.list_sources(database_path)

    for source in sources:
        source_url = source["url"]
        pdf_links, errors = discover_pdfs(source_url, delay=delay)
        report.errors.extend(errors)
        report.found += len(pdf_links)
        with requests.Session() as session:
            session.headers.update({"User-Agent": USER_AGENT})
            for link in pdf_links:
                existing = database.document_for_url(link.url, database_path)
                if existing and (database.ROOT_DIR / existing["local_path"]).is_file():
                    report.skipped += 1
                    continue
                if report.downloaded and delay:
                    time.sleep(delay)
                try:
                    _download_pdf(
                        link,
                        source_url,
                        session=session,
                        database_path=database_path,
                    )
                    report.downloaded += 1
                except (OSError, ValueError, requests.RequestException) as error:
                    report.errors.append(f"{link.url}: {error}")

    return report
