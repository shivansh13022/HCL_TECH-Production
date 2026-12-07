class DependencyGraphBuilder:
    """Builds and queries module/symbol dependency relationships.

    TODO (Member 2): Back with NetworkX DiGraph populated from parsed imports and calls.
    """

    def __init__(self) -> None:
        self._edges: dict[str, set[str]] = {}

    def add_module(self, module_path: str, imports: list[str]) -> None:
        self._edges.setdefault(module_path, set()).update(imports)

    def get_neighbors(self, module_path: str) -> list[str]:
        return sorted(self._edges.get(module_path, set()))

    def impact_radius(self, module_path: str, depth: int = 2) -> list[str]:
        visited: set[str] = set()
        frontier = {module_path}
        for _ in range(depth):
            next_frontier: set[str] = set()
            for node in frontier:
                for neighbor in self._edges.get(node, set()):
                    if neighbor not in visited and neighbor != module_path:
                        visited.add(neighbor)
                        next_frontier.add(neighbor)
            frontier = next_frontier
        return sorted(visited)
