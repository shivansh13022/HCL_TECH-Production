import json
import shutil
from collections import deque
from pathlib import Path

import networkx as nx

from app.core.config import graph_path, kuzu_path

try:
    import kuzu

    KUZU_AVAILABLE = True
except ImportError:
    KUZU_AVAILABLE = False


class DependencyGraphBuilder:
    """Directed module/import/call graph backed by a file-based Kuzu database."""

    def __init__(
        self,
        repo_id: str | None = None,
        db_path: Path | None = None,
        use_kuzu: bool = True,
    ) -> None:
        self.repo_id = repo_id
        self.graph = nx.DiGraph()
        self.db_path = db_path or (kuzu_path(repo_id) if repo_id else None)
        self.connection = None
        self.kuzu_backend = False
        if self.db_path and use_kuzu and KUZU_AVAILABLE:
            self._open_kuzu(fresh=True)

    def _open_kuzu(self, fresh: bool = False) -> None:
        path = Path(self.db_path)
        try:
            if fresh and path.exists():
                shutil.rmtree(path, ignore_errors=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            database = kuzu.Database(str(path))
            connection = kuzu.Connection(database)
            connection.execute(
                "CREATE NODE TABLE MODULE (path STRING, type STRING, file_path STRING, PRIMARY KEY(path))"
            )
            connection.execute(
                "CREATE REL TABLE EDGE (FROM MODULE TO MODULE, kind STRING, MANY_MANY)"
            )
            self.connection = connection
            self.kuzu_backend = True
        except (OSError, RuntimeError, ValueError):
            self.connection = None
            self.kuzu_backend = False

    def close(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def add_module(
        self,
        module_path: str,
        imports: list[str] | None = None,
        calls: list[str] | None = None,
        symbols: list[str] | None = None,
    ) -> None:
        self.graph.add_node(module_path, type="module", file_path=module_path)
        self._upsert_node(module_path, "module", module_path)
        for name in imports or []:
            self._add_related(module_path, name, "module", "imports")
        for name in calls or []:
            self._add_related(module_path, name, "symbol", "calls")
        for name in symbols or []:
            self._add_related(module_path, name, "symbol", "defines")

    def _add_related(self, source: str, target: str, node_type: str, edge_kind: str) -> None:
        if not target or target == source:
            return
        if target not in self.graph:
            self.graph.add_node(target, type=node_type)
        elif node_type == "module" and self.graph.nodes[target].get("type") == "symbol":
            self.graph.nodes[target]["type"] = node_type
        existing = self.graph.edges.get((source, target), {})
        kinds = set(existing.get("kinds", []))
        kinds.add(edge_kind)
        self.graph.add_edge(source, target, kinds=sorted(kinds))
        self._upsert_node(target, self.graph.nodes[target].get("type", node_type), "")
        self._upsert_edge(source, target, edge_kind)

    def _upsert_node(self, name: str, node_type: str, file_path: str) -> None:
        if not self.kuzu_backend:
            return
        self.connection.execute(
            "MERGE (n:MODULE {path: $p}) ON CREATE SET n.type = $t, n.file_path = $f",
            {"p": name, "t": node_type, "f": file_path},
        )

    def _upsert_edge(self, source: str, target: str, kind: str) -> None:
        if not self.kuzu_backend:
            return
        self.connection.execute(
            "MATCH (a:MODULE {path: $s}), (b:MODULE {path: $t}) "
            "MERGE (a)-[e:EDGE {kind: $k}]->(b)",
            {"s": source, "t": target, "k": kind},
        )

    def add_call(self, caller: str, callee: str) -> None:
        self._add_related(caller, callee, "symbol", "calls")

    def get_neighbors(self, module_path: str) -> list[str]:
        if module_path not in self.graph:
            return []
        if self.kuzu_backend:
            result = self.connection.execute(
                "MATCH (m:MODULE {path: $p})-[e:EDGE]->(n:MODULE) RETURN n.path",
                {"p": module_path},
            )
            return sorted({row[0] for row in result.get_all()})
        return sorted(self.graph.successors(module_path))

    def get_dependents(self, module_path: str) -> list[str]:
        return sorted(self.graph.predecessors(module_path)) if module_path in self.graph else []

    def impact_radius(self, module_path: str, depth: int = 2, modules_only: bool = True) -> list[str]:
        visited: set[str] = set()
        frontier: deque[tuple[str, int]] = deque([(module_path, 0)])
        while frontier:
            node, level = frontier.popleft()
            if level >= depth:
                continue
            for neighbor in self.get_neighbors(node):
                if neighbor == module_path or neighbor in visited:
                    continue
                visited.add(neighbor)
                frontier.append((neighbor, level + 1))
        if modules_only:
            visited = {
                node for node in visited if self.graph.nodes[node].get("type") == "module"
            }
        return sorted(visited)

    def to_dict(self) -> dict:
        data = nx.node_link_data(self.graph)
        return {
            "repo_id": self.repo_id,
            "graph_backend": "kuzu" if self.kuzu_backend else "networkx",
            "graph_db": str(self.db_path) if self.db_path else None,
            **data,
        }

    def save(self, path: Path | None = None) -> Path:
        target = path or graph_path(self.repo_id or "unknown")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(
        cls,
        path: Path,
        repo_id: str | None = None,
        db_path: Path | None = None,
        use_kuzu: bool = True,
    ) -> "DependencyGraphBuilder":
        builder = cls(repo_id, db_path=db_path, use_kuzu=False)
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            data.pop("repo_id", None)
            data.pop("graph_backend", None)
            data.pop("graph_db", None)
            builder.graph = nx.node_link_graph(data, directed=True)
        if use_kuzu and builder.db_path and KUZU_AVAILABLE and Path(builder.db_path).exists():
            builder._open_kuzu(fresh=False)
        return builder


_graph_builders: dict[str, DependencyGraphBuilder] = {}


def get_graph_builder(repo_id: str) -> DependencyGraphBuilder:
    """Return the in-memory graph for a repo, loading its Kuzu/JSON artifacts on first access."""
    if repo_id not in _graph_builders:
        _graph_builders[repo_id] = DependencyGraphBuilder.load(graph_path(repo_id), repo_id)
    return _graph_builders[repo_id]


def register_graph_builder(repo_id: str, builder: DependencyGraphBuilder) -> None:
    previous = _graph_builders.get(repo_id)
    if previous is not None and previous is not builder:
        previous.close()
    _graph_builders[repo_id] = builder


def release_graph_builder(repo_id: str) -> None:
    builder = _graph_builders.pop(repo_id, None)
    if builder is not None:
        builder.close()
