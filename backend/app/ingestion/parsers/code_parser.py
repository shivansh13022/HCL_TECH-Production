import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

try:
    from tree_sitter import Language, Parser
    from tree_sitter_language_pack import get_language

    TREE_SITTER_AVAILABLE = True
except ImportError:
    TREE_SITTER_AVAILABLE = False


@dataclass
class CodeArtefact:
    file_path: str
    language: str
    functions: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    chunks: list[dict] = field(default_factory=list)


_LANGUAGE_ALIASES: dict[str, str] = {
    "py": "python",
    "js": "javascript",
    "jsx": "javascript",
    "ts": "typescript",
    "tsx": "tsx",
    "java": "java",
    "go": "go",
    "c": "c",
    "cpp": "cpp",
    "cc": "cpp",
    "cxx": "cpp",
    "h": "c",
    "hpp": "cpp",
    "cs": "c_sharp",
    "php": "php",
    "rb": "ruby",
    "rs": "rust",
    "swift": "swift",
    "kt": "kotlin",
    "scala": "scala",
    "sh": "bash",
    "vue": "html",
    "svelte": "html",
}

_DEFINITION_TYPES: set[str] = {
    "function_definition",
    "function_declaration",
    "generator_function_declaration",
    "method_definition",
    "class_definition",
    "class_declaration",
    "interface_declaration",
    "struct_item",
    "enum_item",
    "trait_item",
    "impl_item",
    "type_alias_declaration",
}

_IMPORT_TYPES: set[str] = {
    "import_statement",
    "import_from_statement",
    "use_declaration",
    "require_statement",
    "include_statement",
}

_CALL_TYPES: set[str] = {"call", "call_expression", "invocation", "method_invocation"}


def parse_code_file(path: Path, repo_root: Path) -> CodeArtefact:
    """Chunk a source file by function/class with exact line metadata and import/call data."""
    rel_path = path.relative_to(repo_root).as_posix()
    suffix = path.suffix.lstrip(".").lower()
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    artefact = CodeArtefact(file_path=rel_path, language=_LANGUAGE_ALIASES.get(suffix, suffix or "text"))
    parsed_by_tree_sitter = _parse_tree_sitter(lines, artefact) if TREE_SITTER_AVAILABLE else False
    if not parsed_by_tree_sitter:
        if suffix == "py":
            _parse_python(lines, artefact)
        else:
            _parse_generic(lines, artefact)
    return artefact


def _make_chunk(
    lines: list[str],
    artefact: CodeArtefact,
    start_line: int,
    end_line: int,
    kind: str,
    symbol: str | None = None,
) -> dict:
    end_line = min(end_line, len(lines))
    chunk: dict = {
        "file_path": artefact.file_path,
        "start_line": start_line,
        "end_line": end_line,
        "modality": "code",
        "language": artefact.language,
        "kind": kind,
        "text": "\n".join(lines[start_line - 1 : end_line]),
    }
    if symbol:
        chunk["symbol"] = symbol
    return chunk


def _parse_python(lines: list[str], artefact: CodeArtefact) -> None:
    text = "\n".join(lines)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        _parse_generic(lines, artefact)
        return

    definitions: list[tuple[int, int, str, str]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            definitions.append((node.lineno, node.end_lineno or node.lineno, "function", node.name))
            artefact.functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            definitions.append((node.lineno, node.end_lineno or node.lineno, "class", node.name))
            artefact.classes.append(node.name)

    first_def_line = min((item[0] for item in definitions), default=len(lines) + 1)
    if first_def_line > 1:
        artefact.chunks.append(_make_chunk(lines, artefact, 1, first_def_line - 1, "module"))
    for start, end, kind, name in definitions:
        artefact.chunks.append(_make_chunk(lines, artefact, start, end, kind, name))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            artefact.imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                artefact.imports.append(node.module)
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name:
                artefact.calls.append(name)

    artefact.imports = sorted(set(artefact.imports))
    artefact.calls = sorted(set(artefact.calls))


def _call_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        owner = _call_name(func.value)
        return f"{owner}.{func.attr}" if owner else func.attr
    return None


def _parse_tree_sitter(lines: list[str], artefact: CodeArtefact) -> bool:
    grammar = _LANGUAGE_ALIASES.get(artefact.language, artefact.language)
    try:
        language: Language = get_language(grammar)
    except (LookupError, OSError, ValueError, TypeError):
        return False

    parser = Parser(language)
    tree = parser.parse("\n".join(lines).encode("utf-8"))
    root = tree.root_node
    source = "\n".join(lines).encode("utf-8")
    ranges: list[tuple[int, int, str, str]] = []

    def visit(node, depth: int, inside_definition: bool = False) -> None:
        node_type = node.type
        start_line = node.start_point.row + 1
        end_line = node.end_point.row + 1
        if node_type in _DEFINITION_TYPES:
            if not inside_definition:
                name = _node_name(node, source)
                kind = (
                    "class"
                    if "class" in node_type or node_type in {"struct_item", "impl_item"}
                    else "function"
                )
                if name:
                    (artefact.classes if kind == "class" else artefact.functions).append(name)
                ranges.append((start_line, end_line, kind, name or node_type))
            for child in node.children:
                visit(child, depth + 1, True)
            return
        if node_type in _IMPORT_TYPES:
            text = source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
            module = _import_name(text)
            if module:
                artefact.imports.append(module)
            return
        if node_type in _CALL_TYPES:
            text = source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
            name = _call_text_name(text)
            if name:
                artefact.calls.append(name)
        for child in node.children:
            visit(child, depth + 1, inside_definition)

    visit(root, 0)
    ranges.sort(key=lambda item: item[0])
    first_def_line = min((item[0] for item in ranges), default=len(lines) + 1)
    if first_def_line > 1:
        artefact.chunks.append(_make_chunk(lines, artefact, 1, first_def_line - 1, "module"))
    for start, end, kind, name in ranges:
        artefact.chunks.append(_make_chunk(lines, artefact, start, end, kind, name))

    artefact.imports = sorted(set(artefact.imports))
    artefact.calls = sorted(set(artefact.calls))
    return True


def _node_name(node, source: bytes) -> str | None:
    for child in node.children:
        if child.type in {"identifier", "name", "type_identifier", "field_identifier", "property_identifier"}:
            return source[child.start_byte : child.end_byte].decode("utf-8", errors="replace")
    text = source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
    match = re.search(r"\b([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*\(", text)
    return match.group(1) if match else None


def _import_name(text: str) -> str | None:
    match = re.search(
        r"\b(?:import|from|use|require|include)\s+([A-Za-z_][\w./:\\-]*)",
        text,
    )
    return match.group(1).replace("::", ".").replace("/", ".") if match else None


def _call_text_name(text: str) -> str | None:
    match = re.match(r"\s*([A-Za-z_][\w.]*)", text)
    return match.group(1) if match else None


def _parse_generic(lines: list[str], artefact: CodeArtefact) -> None:
    pattern = re.compile(
        r"^\s*(?:(?:public|private|protected|static|async|export|default|final)\s+)*"
        r"(?:def|class|function|func|interface|struct|enum|type)\s+([A-Za-z_]\w*)"
    )
    ranges: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines, start=1):
        match = pattern.match(line)
        if match:
            kind = "class" if re.search(r"\b(class|interface|struct|enum|type)\b", line) else "function"
            ranges.append((index, kind, match.group(1)))
            (artefact.classes if kind == "class" else artefact.functions).append(match.group(1))
        for name in re.findall(r"\b(?:import|from|include|require)\s+([A-Za-z_][\w./:-]*)", line):
            artefact.imports.append(name.replace("/", "."))
        for name in re.findall(r"\b([A-Za-z_]\w*)\s*\(", line):
            artefact.calls.append(name)

    for position, (start, kind, name) in enumerate(ranges):
        end = ranges[position + 1][0] - 1 if position + 1 < len(ranges) else len(lines)
        artefact.chunks.append(_make_chunk(lines, artefact, start, end, kind, name))
    if not ranges:
        for start in range(1, len(lines) + 1, 80):
            artefact.chunks.append(_make_chunk(lines, artefact, start, start + 79, "module"))

    artefact.imports = sorted(set(artefact.imports))
    artefact.calls = sorted(set(artefact.calls))
