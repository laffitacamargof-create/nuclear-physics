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
    topology = collect("topology_invariants", topology_keys)

    area_values, perimeter_values = [], []
    for snapshot in snapshots:
        geometry = snapshot.get("geometric_invariants", {})
        polygons = geometry.get("polygons", []) if isinstance(geometry, Mapping) else []
        if not isinstance(polygons, list):
            continue
        areas = [_number(item.get("area")) for item in polygons if isinstance(item, Mapping)]
        perimeters = [_number(item.get("perimeter")) for item in polygons if isinstance(item, Mapping)]
        if any(value is None for value in areas + perimeters):
            continue
        area_values.append(sum(areas))
        perimeter_values.append(sum(perimeters))
    geometric = {}
    for key, values in (
        ("total_polygon_area", area_values),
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
        "topological": topology,
        "geometric": geometric,
        "interpretation": (
            "Numerical comparison only. Invariance is reported for this supplied "
            "trajectory/data set and tolerance; it is not a general theorem."
        ),
    }
