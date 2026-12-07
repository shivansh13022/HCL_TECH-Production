import re
from pathlib import Path

from app.ingestion.file_router import _looks_like_api_spec

CHUNK_LINES = 60
CHUNK_OVERLAP = 10


def parse_doc_file(path: Path, repo_root: Path, modality: str | None = None) -> list[dict]:
    """Produce line-aware chunks for docs, PDFs, logs, SQL, OpenAPI specs and test reports."""
    rel_path = path.relative_to(repo_root).as_posix()
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _parse_pdf(path, rel_path)
    if _looks_like_api_spec(path):
        return _parse_openapi(path, rel_path)
    if suffix == ".sql":
        return _parse_sql(path, rel_path)
    if modality == "log" or suffix == ".log":
        return _parse_lines(path, rel_path, "log")
    if modality == "test_report" or suffix in {".xml", ".html"}:
        return _parse_test_report(path, rel_path)
    return _parse_lines(path, rel_path, "docs")


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _chunk(
    rel_path: str,
    modality: str,
    start_line: int,
    end_line: int,
    lines: list[str],
    **metadata,
) -> dict:
    end_line = min(end_line, len(lines))
    chunk: dict = {
        "file_path": rel_path,
        "start_line": start_line,
        "end_line": end_line,
        "modality": modality,
        "kind": "document",
        "text": "\n".join(lines[start_line - 1 : end_line]),
    }
    chunk.update(metadata)
    return chunk


def _window_chunks(rel_path: str, modality: str, lines: list[str], size: int = CHUNK_LINES) -> list[dict]:
    if not lines:
        return [_chunk(rel_path, modality, 1, 1, [""])]
    chunks: list[dict] = []
    start = 1
    step = max(1, size - CHUNK_OVERLAP)
    while start <= len(lines):
        end = min(start + size - 1, len(lines))
        chunk = _chunk(rel_path, modality, start, end, lines)
        if chunk["text"].strip():
            chunks.append(chunk)
        if end == len(lines):
            break
        start += step
    return chunks


def _parse_lines(path: Path, rel_path: str, modality: str) -> list[dict]:
    lines = _read_lines(path)
    if modality == "docs" and path.suffix.lower() in {".md", ".rst"}:
        headings = [
            index
            for index, line in enumerate(lines, start=1)
            if re.match(r"^#{1,6}\s|^\S.*\n?[=-]{3,}$", line)
        ]
        if headings:
            chunks: list[dict] = []
            for position, start in enumerate(headings):
                end = headings[position + 1] - 1 if position + 1 < len(headings) else len(lines)
                chunk = _chunk(rel_path, modality, start, end, lines, section=lines[start - 1].strip())
                if chunk["text"].strip():
                    chunks.append(chunk)
            return chunks
    return _window_chunks(rel_path, modality, lines)


def _parse_pdf(path: Path, rel_path: str) -> list[dict]:
    fitz = None
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            pass
    if fitz is None:
        return [
            _chunk(
                rel_path,
                "pdf",
                1,
                1,
                [""],
                page=1,
                parse_error="PyMuPDF is not installed",
            )
        ]

    chunks: list[dict] = []
    with fitz.open(path) as document:
        for page_number, page in enumerate(document, start=1):
            lines = page.get_text("text").splitlines()
            for chunk in _window_chunks(rel_path, "pdf", lines):
                chunk["page"] = page_number
                chunks.append(chunk)
    return chunks


def _parse_sql(path: Path, rel_path: str) -> list[dict]:
    lines = _read_lines(path)
    boundaries = [index for index, line in enumerate(lines, start=1) if ";" in line]
    if not boundaries:
        return _window_chunks(rel_path, "sql", lines)

    chunks: list[dict] = []
    start = 1
    for end in boundaries:
        chunk = _chunk(rel_path, "sql", start, end, lines)
        if chunk["text"].strip():
            chunks.append(chunk)
        start = end + 1
    if start <= len(lines):
        chunk = _chunk(rel_path, "sql", start, len(lines), lines)
        if chunk["text"].strip():
            chunks.append(chunk)
    return chunks


def _parse_openapi(path: Path, rel_path: str) -> list[dict]:
    lines = _read_lines(path)
    path_pattern = re.compile(r'^\s{0,8}["\']?/[\w{}/.\-]+["\']?\s*:')
    method_pattern = re.compile(
        r'^\s{2,8}["\']?(get|post|put|patch|delete|head|options)["\']?\s*:', re.IGNORECASE
    )
    boundaries = [
        index
        for index, line in enumerate(lines, start=1)
        if path_pattern.match(line) or method_pattern.match(line)
    ]
    if not boundaries:
        return _window_chunks(rel_path, "openapi", lines)

    chunks: list[dict] = []
    for position, start in enumerate(boundaries):
        end = boundaries[position + 1] - 1 if position + 1 < len(boundaries) else len(lines)
        end = min(end, start + CHUNK_LINES - 1)
        chunk = _chunk(rel_path, "openapi", start, end, lines, section=lines[start - 1].strip())
        if chunk["text"].strip():
            chunks.append(chunk)
    return chunks


def _parse_test_report(path: Path, rel_path: str) -> list[dict]:
    lines = _read_lines(path)
    case_pattern = re.compile(r"<(?:testcase|test-case|testsuite)\b", re.IGNORECASE)
    boundaries = [index for index, line in enumerate(lines, start=1) if case_pattern.search(line)]
    if not boundaries:
        return _window_chunks(rel_path, "test_report", lines)

    chunks: list[dict] = []
    for position, start in enumerate(boundaries):
        end = boundaries[position + 1] - 1 if position + 1 < len(boundaries) else len(lines)
        chunk = _chunk(rel_path, "test_report", start, end, lines)
        if chunk["text"].strip():
            chunks.append(chunk)
    return chunks
