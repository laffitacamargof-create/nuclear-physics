"""Topology construction and invariant diagnostics for the Espacio de Laffita.

Chains respect arrow direction. Connected components and Betti numbers use
the underlying undirected graph. Directed cycles respect every arrow.
"""
from __future__ import annotations

from collections import deque
from typing import Iterable

import numpy as np

from .laffita_space import LaffitaChain, LaffitaPolygon, LaffitaSpace


def _adjacency(space: LaffitaSpace, *, weak: bool = False) -> dict[str, set[str]]:
    graph = {node.id: set() for node in space.nodes}
    for edge in space.couplings:
        if not edge.structural:
            continue
        graph[edge.source].add(edge.target)
        if weak or not edge.directed:
            graph[edge.target].add(edge.source)
    return graph


def connected_components(space: LaffitaSpace) -> list[tuple[str, ...]]:
    """Weakly connected components; arrow orientation does not split a component."""
    graph = _adjacency(space, weak=True)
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
    """First Betti number of the underlying undirected graph: E - V + beta_0."""
    edges = {tuple(sorted((edge.source, edge.target))) for edge in space.couplings if edge.structural}
    return len(edges) - len(space.nodes) + len(connected_components(space))


def enumerate_simple_cycles(
    space: LaffitaSpace, *, max_cycles: int = 1000, max_length: int | None = None
) -> tuple[LaffitaPolygon, ...]:
    """Enumerate simple cycles using declared edge directions.

    Undirected cycles are canonicalized under rotation and reversal. A cycle
    containing directed edges is canonicalized under rotation only, preserving
    its orientation. Enumeration is bounded because all-simple-cycle listing
    can grow exponentially with graph size.
    """
    if max_cycles < 1:
        raise ValueError("max_cycles must be positive.")
    graph = _adjacency(space)
    undirected_pairs = {
        frozenset((edge.source, edge.target))
        for edge in space.couplings if edge.structural and not edge.directed
    }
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
                    if all(
                        frozenset((a, b)) in undirected_pairs
                        for a, b in zip(cycle, cycle[1:] + cycle[:1])
                    ):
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


def cycle_phase_invariants(space: LaffitaSpace) -> list[dict[str, object]]:
    """Wilson-like complex coupling products and phases around declared graph cycles.

    Undirected Hermitian edges are conjugated when traversed opposite to their
    stored orientation. Directed edges must be traversed in their declared
    direction. Zero or ambiguous edges do not define a cycle phase.
    """
    cycles = enumerate_simple_cycles(space)
    results = []
    for cycle in cycles:
        product = 1.0 + 0.0j
        valid = True
        factors = []
        for source, target in zip(cycle.vertices, cycle.vertices[1:] + cycle.vertices[:1]):
            forward = [
                edge for edge in space.couplings
                if edge.structural and edge.source == source and edge.target == target
            ]
            reverse = [
                edge for edge in space.couplings
                if edge.structural and edge.source == target and edge.target == source and not edge.directed
            ]
            candidates = forward + reverse
            if len(candidates) != 1:
                valid = False
                break
            edge = candidates[0]
            if edge.source == source and edge.target == target:
                value = edge.weight
            elif not edge.directed:
                value = edge.weight.conjugate()
            else:
                valid = False
                break
            if abs(value) <= 1e-14:
                valid = False
                break
            product *= value
            factors.append({
                "source": source,
                "target": target,
                "weight": {"real": float(value.real), "imag": float(value.imag)},
            })
        results.append({
            "cycle_id": cycle.id,
            "vertices": list(cycle.vertices),
            "defined": valid,
            "coupling_product": (
                {"real": float(product.real), "imag": float(product.imag)} if valid else None
            ),
            "cycle_phase_radians": float(np.angle(product)) if valid else None,
            "edge_factors": factors if valid else [],
            "interpretation": "gauge-invariant cycle phase under consistent local mode rephasings; not invariant under arbitrary unitary basis changes",
        })
    return results


def build_chains_from_paths(
    space: LaffitaSpace, paths: Iterable[Iterable[str]], *, prefix: str = "chain"
) -> tuple[LaffitaChain, ...]:
    """Validate ordered paths; directed edges must point along the path."""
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
    """Return a copy with simple cycles supported by the coupling graph."""
    polygons = enumerate_simple_cycles(space, max_cycles=max_cycles, max_length=max_length)
    return LaffitaSpace(
        nodes=space.nodes, couplings=space.couplings, chains=space.chains,
        polygons=polygons, name=space.name,
        metadata={**dict(space.metadata), "polygon_generation": "declared_coupling_cycles"},
        hyperedges=space.hyperedges,
    )


def hypergraph_invariants(space: LaffitaSpace) -> dict[str, int]:
    """Betti/Euler diagnostics of the bipartite vertex-hyperedge incidence graph."""
    hyperedges = [edge for edge in space.hyperedges if edge.structural]
    total_vertices = len(space.nodes) + len(hyperedges)
    incidence_count = sum(len(edge.vertices) for edge in hyperedges)
    adjacency = {f"v:{node.id}": set() for node in space.nodes}
    adjacency.update({f"e:{edge.id}": set() for edge in hyperedges})
    for edge in hyperedges:
        edge_key = f"e:{edge.id}"
        for vertex in edge.vertices:
            vertex_key = f"v:{vertex}"
            adjacency[edge_key].add(vertex_key)
            adjacency[vertex_key].add(edge_key)
    unseen = set(adjacency)
    components = 0
    while unseen:
        components += 1
        stack = [unseen.pop()]
        while stack:
            current = stack.pop()
            for neighbor in adjacency[current] & unseen:
                unseen.remove(neighbor)
                stack.append(neighbor)
    beta_1 = incidence_count - total_vertices + components
    return {
        "hyperedge_count": len(hyperedges),
        "active_hyperedge_count": sum(1 for edge in hyperedges if edge.active),
        "inactive_structural_hyperedge_count": sum(1 for edge in hyperedges if not edge.active),
        "hyperedge_incidence_count": incidence_count,
        "hypergraph_component_count": components,
        "hypergraph_cycle_rank_beta_1": beta_1,
        "hypergraph_euler_characteristic": total_vertices - incidence_count,
        "input_port_count": sum(len(edge.inputs) for edge in hyperedges),
        "output_port_count": sum(len(edge.outputs) for edge in hyperedges),
        "bidirectional_hyperedge_count": sum(edge.port_semantics == "bidirectional" for edge in hyperedges),
        "input_only_hyperedge_count": sum(edge.port_semantics == "input_only" for edge in hyperedges),
        "output_only_hyperedge_count": sum(edge.port_semantics == "output_only" for edge in hyperedges),
        "directed_hyperedge_count": sum(edge.port_semantics == "directed" for edge in hyperedges),
        "overlapping_port_vertex_count": sum(bool(edge.overlapping_ports) for edge in hyperedges),
    }


def topology_invariants(space: LaffitaSpace) -> dict[str, int]:
    components = connected_components(space)
    edges = {tuple(sorted((edge.source, edge.target))) for edge in space.couplings}
    return {
        "vertex_count": len(space.nodes),
        "underlying_edge_count": len(edges),
        "connected_component_count": len(components),
        "cycle_rank_beta_1": cycle_rank(space),
        "cycle_rank": cycle_rank(space),  # Backward-compatible alias.
        "euler_characteristic": len(space.nodes) - len(edges),
        "directed_edge_count": sum(1 for edge in space.couplings if edge.structural and edge.directed),
        "undirected_edge_count": sum(1 for edge in space.couplings if edge.structural and not edge.directed),
        "active_edge_count": sum(1 for edge in space.couplings if edge.structural and edge.active),
        "inactive_structural_edge_count": sum(1 for edge in space.couplings if edge.structural and not edge.active),
        **hypergraph_invariants(space),
    }
