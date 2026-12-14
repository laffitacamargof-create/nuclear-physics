"""Cross-snapshot comparison of geometric and physical invariants.

This module reports empirical/numerical invariance across supplied snapshots.
It does not promote a numerically constant quantity to a theorem.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence
import math


def _close(values: Sequence[float], atol: float, rtol: float) -> bool:
    if not values:
        return False
    reference = values[0]
    return all(math.isclose(value, reference, abs_tol=atol, rel_tol=rtol) for value in values[1:])


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None



def collect_from_sources(
    snapshots: Sequence[Mapping[str, Any]], section: str,
    keys: Sequence[str], atol: float, rtol: float
) -> dict[str, Any]:
    report = {}
    for key in keys:
        values = [
            _number(snapshot.get(section, {}).get(key))
            if isinstance(snapshot.get(section, {}), Mapping) else None
            for snapshot in snapshots
        ]
        complete_values = [value for value in values if value is not None]
        complete = len(complete_values) == len(snapshots)
        report[key] = {
            "values": complete_values,
            "status": (
                "invariant" if complete and _close(complete_values, atol, rtol)
                else "variant" if complete
                else "insufficient_data"
            ),
            "max_abs_deviation": (
                max(abs(value - complete_values[0]) for value in complete_values)
                if complete and complete_values else None
            ),
        }
    return report

def compare_laffita_snapshots(
    snapshots: Sequence[Mapping[str, Any]], *, atol: float = 1e-9, rtol: float = 1e-7
) -> dict[str, Any]:
    """Classify common physical/topological/geometric quantities across snapshots."""
    if not snapshots:
        raise ValueError("At least one snapshot is required.")

    physical_keys = (
        "state_norm", "particle_number_expectation", "fermion_parity_expectation",
        "energy_expectation", "configuration_probability_sum",
    )
    topology_keys = (
        "vertex_count", "underlying_edge_count", "connected_component_count",
        "cycle_rank_beta_1", "euler_characteristic",
        "hyperedge_count", "hyperedge_incidence_count",
        "hypergraph_component_count", "hypergraph_cycle_rank_beta_1",
        "hypergraph_euler_characteristic", "input_port_count",
        "output_port_count", "bidirectional_hyperedge_count",
        "input_only_hyperedge_count", "output_only_hyperedge_count",
        "directed_hyperedge_count", "overlapping_port_vertex_count",
        "active_edge_count", "inactive_structural_edge_count",
        "active_hyperedge_count", "inactive_structural_hyperedge_count",
    )
    geometric_keys = ("total_polygon_area", "total_polygon_perimeter")

    def collect(section: str, keys: Sequence[str]) -> dict[str, Any]:
        values_by_key: dict[str, list[float]] = {key: [] for key in keys}
        for snapshot in snapshots:
            source = snapshot.get(section, {})
            for key in keys:
                value = _number(source.get(key)) if isinstance(source, Mapping) else None
                if value is not None:
                    values_by_key[key].append(value)
        report = {}
        for key, values in values_by_key.items():
            complete = len(values) == len(snapshots)
            report[key] = {
                "values": values,
                "status": (
                    "invariant" if complete and _close(values, atol, rtol)
                    else "variant" if complete
                    else "insufficient_data"
                ),
                "max_abs_deviation": (
                    max(abs(value - values[0]) for value in values)
                    if complete and values else None
                ),
            }
        return report

    physical = collect("physical_invariants", physical_keys)
    quantum = collect("quantum_invariants", ("natural_occupation_purity",))
    spectra = []
    for snapshot in snapshots:
        raw = snapshot.get("quantum_invariants", {})
        spectrum = raw.get("natural_occupation_spectrum") if isinstance(raw, Mapping) else None
        if not isinstance(spectrum, (list, tuple)) or any(_number(value) is None for value in spectrum):
            spectra.append(None)
        else:
            spectra.append([float(value) for value in spectrum])
    complete_spectra = all(value is not None for value in spectra)
    same_spectrum = complete_spectra and all(
        len(value) == len(spectra[0]) and all(
            math.isclose(a, b, abs_tol=atol, rel_tol=rtol)
            for a, b in zip(value, spectra[0])
        )
        for value in spectra[1:]
    )
    quantum["natural_occupation_spectrum"] = {
        "values": spectra,
        "status": "invariant" if same_spectrum else "variant" if complete_spectra else "insufficient_data",
    }
    segment_distances = [
        _number(snapshot.get("quantum_invariants", {}).get("fubini_study_segment_distance"))
        if isinstance(snapshot.get("quantum_invariants", {}), Mapping) else None
        for snapshot in snapshots
    ]
    quantum["fubini_study_segment_distances"] = {
        "values": [value for value in segment_distances if value is not None],
        "status": "available" if any(value is not None for value in segment_distances) else "insufficient_data",
        "interpretation": "Projective distance between adjacent states; a dynamical metric, not a conserved scalar.",
    }
    topology_snapshots = []
    for snapshot in snapshots:
        top = snapshot.get("topology_invariants")
        if not isinstance(top, Mapping):
            geometry = snapshot.get("geometric_invariants", {})
            top = geometry.get("topology", {}) if isinstance(geometry, Mapping) else {}
        topology_snapshots.append({"topology_invariants": top})
    topology = collect_from_sources(topology_snapshots, "topology_invariants", topology_keys, atol, rtol)

    area_values, planar_area_values, nonplanar_area_values = [], [], []
    perimeter_values, planarity_residual_values = [], []
    for snapshot in snapshots:
        geometry = snapshot.get("geometric_invariants", {})
        polygons = geometry.get("polygons", []) if isinstance(geometry, Mapping) else []
        if not isinstance(polygons, list):
            continue
        records = [item for item in polygons if isinstance(item, Mapping)]
        areas = [_number(item.get("area")) for item in records]
        perimeters = [_number(item.get("perimeter")) for item in records]
        residuals = [_number(item.get("planarity_residual", 0.0)) for item in records]
        if any(value is None for value in areas + perimeters + residuals):
            continue
        planar = [
            _number(item.get("area")) for item in records
            if item.get("area_kind", "planar_polygon_area") == "planar_polygon_area"
        ]
        nonplanar = [
            _number(item.get("area")) for item in records
            if item.get("area_kind") == "oriented_vector_area_norm_for_nonplanar_cycle"
        ]
        area_values.append(sum(areas))
        planar_area_values.append(sum(value for value in planar if value is not None))
        nonplanar_area_values.append(sum(value for value in nonplanar if value is not None))
        perimeter_values.append(sum(perimeters))
        planarity_residual_values.append(max(residuals, default=0.0))
    geometric = {}
    for key, values in (
        ("total_polygon_area", area_values),
        ("total_polygon_vector_area_norm", area_values),
        ("total_planar_polygon_area", planar_area_values),
        ("total_nonplanar_vector_area_norm", nonplanar_area_values),
        ("maximum_polygon_planarity_residual", planarity_residual_values),
        ("total_polygon_perimeter", perimeter_values),
    ):
        complete = len(values) == len(snapshots)
        geometric[key] = {
            "values": values,
            "status": (
                "invariant" if complete and _close(values, atol, rtol)
                else "variant" if complete
                else "insufficient_data"
            ),
            "max_abs_deviation": (
                max(abs(value - values[0]) for value in values)
                if complete and values else None
            ),
        }
    return {
        "snapshot_count": len(snapshots),
        "tolerances": {"absolute": atol, "relative": rtol},
        "physical": physical,
        "quantum": quantum,
        "topological": topology,
        "geometric": geometric,
        "interpretation": (
            "Numerical comparison only. Invariance is reported for this supplied "
            "trajectory/data set and tolerance; it is not a general theorem."
        ),
    }


def _space_nodes(space: Any) -> list[dict[str, Any]]:
    raw = space.to_dict() if hasattr(space, "to_dict") else dict(space)
    nodes = raw.get("nodes", [])
    return [dict(node) for node in nodes]


def _space_edges(space: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw = space.to_dict() if hasattr(space, "to_dict") else dict(space)
    binary = [dict(edge) for edge in raw.get("couplings", []) if edge.get("structural", True)]
    hyper = [dict(edge) for edge in raw.get("hyperedges", []) if edge.get("structural", True)]
    return binary, hyper


def _adjacency(nodes: Sequence[Mapping[str, Any]], edges: Sequence[Mapping[str, Any]]):
    index = {str(node["id"]): i for i, node in enumerate(nodes)}
    # Bit 1 marks a directed arc; bit 2 marks an undirected relation.
    # Keeping both bits prevents a bidirected pair from collapsing into one
    # undirected edge during the isomorphism test.
    matrix = [[0 for _ in nodes] for _ in nodes]
    for edge in edges:
        source, target = str(edge["source"]), str(edge["target"])
        if source not in index or target not in index:
            raise ValueError("A structural edge references an unknown node.")
        i, j = index[source], index[target]
        if edge.get("directed", False):
            matrix[i][j] |= 1
        else:
            matrix[i][j] |= 2
            matrix[j][i] |= 2
    return matrix


def _hyperedge_signature(edges, mapping):
    signatures = []
    for edge in edges:
        vertices = tuple(sorted(mapping[item] for item in edge["vertices"]))
        inputs = tuple(sorted(mapping[item] for item in edge.get("inputs", [])))
        outputs = tuple(sorted(mapping[item] for item in edge.get("outputs", [])))
        signatures.append((vertices, inputs, outputs, edge.get("port_semantics", "bidirectional")))
    return sorted(signatures)


def compare_laffita_equivalence(
    source: Any,
    target: Any,
    *,
    source_physical: Mapping[str, Any] | None = None,
    target_physical: Mapping[str, Any] | None = None,
    atol: float = 1e-9,
    rtol: float = 1e-7,
    max_search_nodes: int = 200000,
) -> dict[str, Any]:
    """Classify topological, geometric and physical equivalence independently.

    Structural relations define topology; dynamic edge weights do not erase
    them. Geometry is compared through pairwise Euclidean distances under a
    topology-preserving node bijection. Physical equivalence compares supplied
    invariant signatures and is not inferred from graph shape.
    """
    source_nodes, target_nodes = _space_nodes(source), _space_nodes(target)
    source_edges, source_hyper = _space_edges(source)
    target_edges, target_hyper = _space_edges(target)
    n = len(source_nodes)
    if n != len(target_nodes):
        topological = False
        mapping = None
        search_status = "different_vertex_count"
    elif n > 12:
        topological = None
        mapping = None
        search_status = "vertex_limit_exceeded"
    else:
        source_adj = _adjacency(source_nodes, source_edges)
        target_adj = _adjacency(target_nodes, target_edges)
        source_ids = [str(node["id"]) for node in source_nodes]
        target_ids = [str(node["id"]) for node in target_nodes]
        source_index = {value: i for i, value in enumerate(source_ids)}
        target_index = {value: i for i, value in enumerate(target_ids)}

        def node_signature(i, adj, hyper, ids):
            directed_out = sum(1 for value in adj[i] if value & 1)
            directed_in = sum(1 for j in range(len(adj)) if adj[j][i] & 1)
            undirected_degree = sum(1 for value in adj[i] if value & 2)
            outgoing = directed_out + undirected_degree
            incoming = directed_in + undirected_degree
            incidence = []
            roles = []
            for edge in hyper:
                if ids[i] in edge.get("vertices", []):
                    incidence.append(len(edge.get("vertices", [])))
                if ids[i] in edge.get("inputs", []):
                    roles.append("in")
                if ids[i] in edge.get("outputs", []):
                    roles.append("out")
            return (outgoing, incoming, directed_out, directed_in, undirected_degree,
                    tuple(sorted(incidence)), tuple(sorted(roles)))

        source_signatures = [node_signature(i, source_adj, source_hyper, source_ids) for i in range(n)]
        target_signatures = [node_signature(i, target_adj, target_hyper, target_ids) for i in range(n)]
        candidates = {
            i: [j for j in range(n) if source_signatures[i] == target_signatures[j]]
            for i in range(n)
        }
        order = sorted(range(n), key=lambda i: (len(candidates[i]), -sum(source_adj[i]) - sum(source_adj[j][i] for j in range(n))))
        mapping_indices: dict[int, int] = {}
        used: set[int] = set()
        attempts = 0
        solution = None

        def search(depth: int):
            nonlocal attempts, solution
            if attempts >= max_search_nodes:
                return False
            if depth == n:
                id_map = {source_ids[i]: target_ids[j] for i, j in mapping_indices.items()}
                if _hyperedge_signature(source_hyper, id_map) != _hyperedge_signature(
                    target_hyper, {value: value for value in target_ids}
                ):
                    return False
                solution = dict(mapping_indices)
                return True
            i = order[depth]
            for j in candidates[i]:
                attempts += 1
                if j in used:
                    continue
                valid = True
                for old_i, old_j in mapping_indices.items():
                    if source_adj[i][old_i] != target_adj[j][old_j] or source_adj[old_i][i] != target_adj[old_j][j]:
                        valid = False
                        break
                if not valid:
                    continue
                mapping_indices[i] = j
                used.add(j)
                if search(depth + 1):
                    return True
                used.remove(j)
                del mapping_indices[i]
            return False

        found = search(0)
        if found:
            topological = True
            mapping = {source_ids[i]: target_ids[j] for i, j in solution.items()}
            search_status = "isomorphic"
        elif attempts >= max_search_nodes:
            topological = None
            mapping = None
            search_status = "search_limit_reached"
        else:
            topological = False
            mapping = None
            search_status = "not_isomorphic"

    geometry = {"status": "insufficient_data", "max_pairwise_distance_residual": None}
    if topological is True and mapping is not None:
        src = {str(node["id"]): node for node in source_nodes}
        tgt = {str(node["id"]): node for node in target_nodes}

        def position(node):
            value = node.get("position3d")
            if value is None:
                return None
            if not isinstance(value, (list, tuple)) or len(value) != 3:
                return None
            result = tuple(float(x) for x in value)
            return result if all(math.isfinite(x) for x in result) else None

        positions_src = {key: position(node) for key, node in src.items()}
        positions_tgt = {key: position(node) for key, node in tgt.items()}
        if all(value is not None for value in positions_src.values()) and all(
            value is not None for value in positions_tgt.values()
        ):
            residuals = []
            keys = list(src)
            for a in range(len(keys)):
                for b in range(a + 1, len(keys)):
                    left, right = keys[a], keys[b]
                    mapped_left, mapped_right = mapping[left], mapping[right]
                    d_source = math.dist(positions_src[left], positions_src[right])
                    d_target = math.dist(positions_tgt[mapped_left], positions_tgt[mapped_right])
                    residuals.append(abs(d_source - d_target))
            maximum = max(residuals, default=0.0)
            scale = max(
                [1.0] + [math.dist((0, 0, 0), value) for value in positions_src.values()]
                + [math.dist((0, 0, 0), value) for value in positions_tgt.values()]
            )
            equivalent = maximum <= atol + rtol * scale
            geometry = {
                "status": "equivalent" if equivalent else "not_equivalent",
                "max_pairwise_distance_residual": maximum,
                "distance_count": len(residuals),
                "criterion": "isometry_of_pairwise_Euclidean_distances",
            }

    physical = {"status": "insufficient_data", "compared_invariants": {}, "criterion": "supplied_physical_invariant_signature"}
    if isinstance(source_physical, Mapping) and isinstance(target_physical, Mapping):
        compared = {}
        all_equal = True
        for key in sorted(set(source_physical) & set(target_physical)):
            left, right = source_physical[key], target_physical[key]
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                equal = math.isclose(float(left), float(right), abs_tol=atol, rel_tol=rtol)
                residual = abs(float(left) - float(right))
            elif isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)) and len(left) == len(right):
                pairs = [(_number(a), _number(b)) for a, b in zip(left, right)]
                equal = all(a is not None and b is not None and math.isclose(a, b, abs_tol=atol, rel_tol=rtol) for a, b in pairs)
                residual = max((abs(a-b) for a, b in pairs if a is not None and b is not None), default=None)
            else:
                continue
            compared[key] = {"equivalent": equal, "max_abs_residual": residual}
            all_equal = all_equal and equal
        if compared:
            physical = {
                "status": "equivalent_on_supplied_signature" if all_equal else "not_equivalent",
                "compared_invariants": compared,
                "criterion": "supplied_physical_invariant_signature_only",
            }

    topology_status = "equivalent" if topological is True else "not_equivalent" if topological is False else "inconclusive"
    geometry_status = geometry["status"]
    physical_status = physical["status"]
    complete = (
        "equivalent_on_supplied_signature"
        if topology_status == geometry_status == "equivalent"
        and physical_status == "equivalent_on_supplied_signature"
        else "not_equivalent"
        if "not_equivalent" in (topology_status, geometry_status, physical_status)
        else "insufficient_data"
    )
    return {
        "schema_version": "laffita-equivalence/1.0",
        "topological_equivalence": {"status": topology_status, "search": search_status, "node_mapping": mapping},
        "geometric_equivalence": geometry,
        "physical_equivalence": physical,
        "complete_equivalence": complete,
        "tolerances": {"absolute": atol, "relative": rtol},
        "interpretation": (
            "Topological isomorphism, geometric isometry and physical-invariant equivalence "
            "are evaluated separately. Complete equivalence requires all three; numerical "
            "invariant signatures are not a proof of equality of every physical prediction."
        ),
    }
