"""Topology construction and invariant diagnostics for the Espacio de Laffita.

This layer builds combinatorial chains/cycles from declared couplings only.
It never infers edges from Euclidean distance or from node ordering.
"""
from __future__ import annotations

from collections import deque
from typing import Iterable

from .laffita_space import (
    LaffitaChain, LaffitaCoupling, LaffitaPolygon, LaffitaSpace,
)


def _adjacency(space: LaffitaSpace) -> dict[str, set[str]]:
    graph = {node.id: set() for node in space.nodes}
    for edge in space.couplings:
        graph[edge.source].add(edge.target)
        if not edge.directed:
            graph[edge.target].add(edge.source)
    return graph


def connected_components(space: LaffitaSpace) -> list[tuple[str, ...]]:
    graph = _adjacency(space)
    unseen = set(graph)
    result = []
    while unseen:
        root = min(unseen)
        queue = deque([root])
        unseen.remove(root)
        component = []
        while queue:
            node = queue.popleft()
            component.append(node)
            for neighbor in sorted(graph[node]):
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    queue.append(neighbor)
        result.append(tuple(sorted(component)))
    return result


def cycle_rank(space: LaffitaSpace) -> int:
    """First Betti number of an undirected finite graph: E - V + beta_0."""
    undirected_edges = {
        tuple(sorted((edge.source, edge.target)))
        for edge in space.couplings
        if not edge.directed
    }
    return len(undirected_edges) - len(space.nodes) + len(connected_components(space))


def enumerate_simple_cycles(
    space: LaffitaSpace, *, max_cycles: int = 1000, max_length: int | None = None
) -> tuple[LaffitaPolygon, ...]:
    """Enumerate canonical simple cycles in the undirected coupling graph.

    Directed couplings are not silently symmetrized. Cycles are canonicalized
    under rotation and reversal, and bounded to avoid exponential blow-ups.
    """
    if max_cycles < 1:
        raise ValueError("max_cycles must be positive.")
    graph = _adjacency(space)
    found: set[tuple[str, ...]] = set()
    for start in sorted(graph):
        path = [start]
        used = {start}

        def visit(current: str) -> None:
            if len(found) >= max_cycles:
                return
            for nxt in sorted(graph[current]):
                if nxt == start and len(path) >= 3:
                    cycle = tuple(path)
                    rotations = [cycle[i:] + cycle[:i] for i in range(len(cycle))]
                    reverse = tuple(reversed(cycle))
                    rotations += [reverse[i:] + reverse[:i] for i in range(len(reverse))]
                    found.add(min(rotations))
                elif nxt > start and nxt not in used:
                    if max_length is not None and len(path) >= max_length:
                        continue
                    used.add(nxt)
                    path.append(nxt)
                    visit(nxt)
                    path.pop()
                    used.remove(nxt)

        visit(start)
    ordered = sorted(found)
    return tuple(LaffitaPolygon(f"cycle_{i + 1}", cycle) for i, cycle in enumerate(ordered))


def build_chains_from_paths(
    space: LaffitaSpace, paths: Iterable[Iterable[str]], *, prefix: str = "chain"
) -> tuple[LaffitaChain, ...]:
    """Validate caller-specified ordered paths against explicit graph edges."""
    chains = []
    for index, path in enumerate(paths, start=1):
        chain = LaffitaChain(f"{prefix}_{index}", tuple(path))
        if not space.chain_is_supported_by_graph(chain):
            raise ValueError(f"Path {chain.id!r} contains a step without a coupling.")
        chains.append(chain)
    return tuple(chains)


def with_generated_polygons(
    space: LaffitaSpace, *, max_cycles: int = 1000, max_length: int | None = None
) -> LaffitaSpace:
    """Return a copy of a space with its explicitly graph-supported simple cycles."""
    polygons = enumerate_simple_cycles(
        space, max_cycles=max_cycles, max_length=max_length
    )
    return LaffitaSpace(
        nodes=space.nodes,
        couplings=space.couplings,
        chains=space.chains,
        polygons=polygons,
        name=space.name,
        metadata={**dict(space.metadata), "polygon_generation": "explicit_undirected_coupling_cycles"},
    )


def topology_invariants(space: LaffitaSpace) -> dict[str, int]:
    components = connected_components(space)
    undirected_edges = {
        tuple(sorted((edge.source, edge.target)))
        for edge in space.couplings
        if not edge.directed
    }
    return {
        "vertex_count": len(space.nodes),
        "undirected_edge_count": len(undirected_edges),
        "connected_component_count": len(components),
        "cycle_rank_beta_1": cycle_rank(space),
        "euler_characteristic": len(space.nodes) - len(undirected_edges),
        "directed_edge_count": sum(1 for edge in space.couplings if edge.directed),
    }
