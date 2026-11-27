"""Flask interface for collecting, indexing, and searching meeting minutes."""

import os
from urllib.parse import urlsplit

from flask import Flask, flash, redirect, render_template, request, url_for

import database
from indexer import index_documents
from scraper import DEFAULT_SOURCE, scan_sources
from search import search_documents


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "local-development-key")
database.init_db()
database.add_source(DEFAULT_SOURCE)


def _valid_http_url(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return (
            parts.scheme in {"http", "https"}
            and bool(parts.hostname)
            and not parts.username
            and not parts.password
        )
    except ValueError:
        return False


@app.get("/")
def home():
    query = request.args.get("q", "")
    results = search_documents(query) if query.strip() else []
    sources = database.list_sources()
    documents = database.list_documents()
    return render_template(
        "index.html",
        query=query,
        query_submitted="q" in request.args,
        results=results,
        sources=sources,
        document_count=len(documents),
        indexed_count=sum(document["indexed_at"] is not None for document in documents),
        extraction_errors=[
            document for document in documents if document["extraction_error"]
        ],
    )


@app.post("/sources")
def add_source():
    source_url = request.form.get("url", "").strip()
    if not _valid_http_url(source_url):
        flash("Ingresa una URL válida que comience con http:// o https://.", "danger")
    elif database.add_source(source_url):
        flash("La URL quedó guardada para futuras recopilaciones.", "success")
    else:
        flash("Esa URL ya estaba registrada.", "info")
    return redirect(url_for("home"))


@app.post("/sources/<int:source_id>/delete")
def delete_source(source_id: int):
    if database.delete_source(source_id):
        flash("La fuente fue eliminada.", "success")
    else:
        flash("La fuente ya no estaba registrada.", "info")
    return redirect(url_for("home"))


@app.post("/scan")
def scan():
    report = scan_sources()
    flash(
        f"Recorrido finalizado: {report.found} PDFs encontrados, "
        f"{report.downloaded} descargados y {report.skipped} ya disponibles.",
        "success" if not report.errors else "warning",
    )
    for error in report.errors[:5]:
        flash(error, "danger")
    if len(report.errors) > 5:
        flash(f"Hay {len(report.errors) - 5} errores adicionales.", "warning")
    return redirect(url_for("home"))


@app.post("/index")
def index():
    indexed, errors = index_documents()
    flash(
        f"Indexación terminada: {indexed} PDFs con texto indexados.",
        "success" if not errors else "warning",
    )
    for error in errors[:5]:
        flash(error, "warning")
    if len(errors) > 5:
        flash(f"Hay {len(errors) - 5} errores adicionales.", "warning")
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
