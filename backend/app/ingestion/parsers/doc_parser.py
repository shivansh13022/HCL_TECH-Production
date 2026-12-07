from pathlib import Path


def parse_doc_file(path: Path, repo_root: Path) -> list[dict]:
    """Extract text chunks with file path and line/page metadata from docs, PDFs, logs, and SQL.

    TODO (Member 2): Add PyMuPDF (.pdf) page extraction and OpenAPI/SQL structured chunking.
    """
    rel_path = path.relative_to(repo_root).as_posix()
    return [
        {
            "file_path": rel_path,
            "start_line": 1,
            "end_line": 1,
            "modality": "docs",
            "text": "",
        }
    ]
