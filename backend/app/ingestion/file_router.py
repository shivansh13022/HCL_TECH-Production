from pathlib import Path

IGNORED_DIRS: set[str] = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
}

SUPPORTED_EXTENSIONS: dict[str, str] = {
    # Source code
    ".py": "code",
    ".js": "code",
    ".ts": "code",
    ".tsx": "code",
    ".jsx": "code",
    ".java": "code",
    ".go": "code",
    ".cpp": "code",
    ".cs": "code",
    ".php": "code",
    ".rs": "code",
    ".proto": "api_spec",
    # Documentation and configuration
    ".md": "docs",
    ".txt": "docs",
    ".rst": "docs",
    ".yaml": "docs",
    ".yml": "docs",
    ".toml": "docs",
    ".ini": "docs",
    ".json": "docs",
    # PDFs
    ".pdf": "pdf",
    # Images and diagrams
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".svg": "image",
    ".webp": "image",
    # Database schemas
    ".sql": "sql",
    # Logs & test reports
    ".log": "log",
    ".xml": "test_report",
    ".html": "test_report",
}


def classify_file(path: Path) -> str | None:
    """Return the artefact category for supported files, or None if ignored/unsupported."""
    if any(part in IGNORED_DIRS for part in path.parts):
        return None
    return SUPPORTED_EXTENSIONS.get(path.suffix.lower())
