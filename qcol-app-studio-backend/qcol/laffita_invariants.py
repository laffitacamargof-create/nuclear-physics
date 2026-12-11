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
