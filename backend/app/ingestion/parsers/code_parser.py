from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CodeArtefact:
    file_path: str
    language: str
    functions: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    chunks: list[dict] = field(default_factory=list)


def parse_code_file(path: Path, repo_root: Path) -> CodeArtefact:
    """Parse a source code file into functions, classes, imports, and line-indexed chunks.

    TODO (Member 2): Implement Python AST + Tree-sitter parsing for non-Python languages.
    """
    rel_path = path.relative_to(repo_root).as_posix()
    return CodeArtefact(
        file_path=rel_path,
        language=path.suffix.lstrip(".") or "text",
        chunks=[{"file_path": rel_path, "start_line": 1, "end_line": 1, "text": ""}],
    )
