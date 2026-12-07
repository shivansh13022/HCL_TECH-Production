import re
from dataclasses import dataclass
from pathlib import Path

IGNORED_DIRS: set[str] = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "bower_components",
    "vendor",
    "venv",
    ".venv",
    "env",
    "site-packages",
    "dist",
    "build",
    "out",
    "target",
    "bin",
    "obj",
    "coverage",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    ".gradle",
    ".idea",
    ".vscode",
}

SENSITIVE_FILENAMES: set[str] = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "credentials.json",
    "service-account.json",
}

SENSITIVE_SUFFIXES: set[str] = {".pem", ".key", ".p12", ".pfx", ".der", ".keystore"}

SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".py": "code",
    ".js": "code",
    ".jsx": "code",
    ".ts": "code",
    ".tsx": "code",
    ".java": "code",
    ".go": "code",
    ".c": "code",
    ".cpp": "code",
    ".cc": "code",
    ".cxx": "code",
    ".h": "code",
    ".hpp": "code",
    ".cs": "code",
    ".php": "code",
    ".rb": "code",
    ".rs": "code",
    ".swift": "code",
    ".kt": "code",
    ".scala": "code",
    ".sh": "code",
    ".vue": "code",
    ".svelte": "code",
    ".proto": "api_spec",
    ".md": "docs",
    ".txt": "docs",
    ".rst": "docs",
    ".yaml": "docs",
    ".yml": "docs",
    ".toml": "docs",
    ".ini": "docs",
    ".cfg": "docs",
    ".json": "docs",
    ".pdf": "pdf",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".svg": "image",
    ".webp": "image",
    ".sql": "sql",
    ".log": "log",
    ".xml": "test_report",
    ".html": "test_report",
}


@dataclass(frozen=True)
class FileRoute:
    path: Path
    file_path: str
    category: str
    modality: str


def is_ignored_path(path: Path) -> bool:
    parts = set(path.parts)
    if parts & IGNORED_DIRS:
        return True
    name = path.name.lower()
    if name in SENSITIVE_FILENAMES or name.endswith(".env"):
        return True
    if path.suffix.lower() in SENSITIVE_SUFFIXES:
        return True
    return name.startswith(("id_rsa", ".env."))


def classify_file(path: Path) -> str | None:
    """Return the artefact category for supported files, or None if ignored/unsupported."""
    if is_ignored_path(path):
        return None
    return SUPPORTED_EXTENSIONS.get(path.suffix.lower())


def route_file(path: Path, repo_root: Path) -> FileRoute | None:
    """Route a file to its parser category while preserving its repository-relative path."""
    rel_path = path.relative_to(repo_root)
    category = classify_file(rel_path)
    if category is None:
        return None
    file_path = rel_path.as_posix()
    if category in {"docs", "log", "test_report"}:
        category = _detect_special_category(path, category)
    return FileRoute(path=path, file_path=file_path, category=category, modality=category)


def _sample(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.read(65536)
    except OSError:
        return ""


def _looks_like_api_spec(path: Path) -> bool:
    name = path.name.lower()
    if "openapi" in name or "swagger" in name:
        return True
    if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
        return False
    if name in {"api.yaml", "api.yml", "api.json", "spec.yaml", "spec.yml", "spec.json"}:
        return True
    text = _sample(path)
    return '"openapi"' in text or '"swagger"' in text or bool(
        re.search(r"^\s*(?:openapi|swagger)\s*:", text, re.MULTILINE)
    )


def _detect_special_category(path: Path, default: str) -> str:
    suffix = path.suffix.lower()
    name = path.name.lower()
    text = _sample(path)
    if suffix in {".json", ".yaml", ".yml"} and _looks_like_api_spec(path):
        return "openapi"
    if suffix in {".json", ".txt", ".log"} and _looks_like_log(text, name):
        return "log"
    if suffix in {".json", ".txt"} and _looks_like_test_report(text, name):
        return "test_report"
    return default


def _looks_like_log(text: str, name: str) -> bool:
    if name.endswith(".log") or re.search(r"(?:^|[._-])log(?:[._-]|$)", name):
        return True
    level = re.compile(r"\b(INFO|WARN|WARNING|ERROR|DEBUG|TRACE|FATAL)\b")
    return sum(1 for line in text.splitlines() if level.search(line)) >= 2


def _looks_like_test_report(text: str, name: str) -> bool:
    if any(part in name for part in ("junit", "test-result", "test_report", "testreport", "report")):
        return True
    return any(
        key in text
        for key in ('"testResults"', '"numTotalTests"', '"test suites"', '"testsuites"')
    )
