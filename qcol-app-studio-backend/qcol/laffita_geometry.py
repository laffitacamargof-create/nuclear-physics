"""Euclidean and candidate amplitude-sensitive metrics for Laffita embeddings."""
from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from .laffita_space import LaffitaSpace


def _metric_axiom_report(matrix: np.ndarray, *, tolerance: float = 1e-9) -> dict[str, Any]:
    """Numerically test the defining metric axioms; never assume them."""
    values = np.asarray(matrix, dtype=float)
    if values.ndim != 2 or values.shape[0] != values.shape[1] or not np.all(np.isfinite(values)):
        return {"status": "insufficient_data", "reason": "distance matrix must be finite and square"}
    count = values.shape[0]
    symmetry_residual = float(np.max(np.abs(values - values.T))) if count else 0.0
    diagonal_residual = float(np.max(np.abs(np.diag(values)))) if count else 0.0
    minimum_distance = float(np.min(values)) if values.size else 0.0
    triangle_violation = 0.0
    for i in range(count):
        for j in range(count):
            for k in range(count):
                triangle_violation = max(
                    triangle_violation, float(values[i, j] - values[i, k] - values[k, j])
                )
    separation_violations = sum(
        1 for i in range(count) for j in range(i + 1, count)
        if abs(float(values[i, j])) <= tolerance
    )
    nonnegative = minimum_distance >= -tolerance
    symmetric = symmetry_residual <= tolerance
    zero_diagonal = diagonal_residual <= tolerance
    triangle = triangle_violation <= tolerance
    separated = separation_violations == 0
    metric = nonnegative and symmetric and zero_diagonal and triangle and separated
    pseudometric = nonnegative and symmetric and zero_diagonal and triangle and not separated
    return {
        "status": "metric" if metric else "pseudometric" if pseudometric else "not_metric",
        "axioms": {
            "nonnegative": nonnegative,
            "symmetric": symmetric,
            "zero_diagonal": zero_diagonal,
            "separation_of_distinct_nodes": separated,
            "triangle_inequality": triangle,
        },
        "diagnostics": {
            "minimum_distance": minimum_distance,
            "symmetry_residual": symmetry_residual,
            "diagonal_residual": diagonal_residual,
            "maximum_triangle_violation": max(0.0, triangle_violation),
            "separation_violations": separation_violations,
            "tolerance": tolerance,
        },
    }


def analyze_laffita_geometry(
    space: LaffitaSpace,
    *,
    metric_scales: Mapping[str, float] | None = None,
    correlation_metric_scales: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Return Euclidean embedding invariants and optional candidate complex metric.

    The candidate metric is evaluated on (O1,O2,A) with the full complex A:
      d² = ell0²[(ΔO1/s1)² + (ΔO2/s2)² + |ΔA/sA|²].
    It is a declared representation metric, not a universal physical invariant.
    """
    nodes = list(space.nodes)
    points = np.asarray([node.position3d for node in nodes], dtype=float)
    count = len(nodes)
    if count:
        delta = points[:, None, :] - points[None, :, :]
        distances = np.linalg.norm(delta, axis=2)
        gram = points @ points.T
        centroid = np.mean(points, axis=0)
        centered = points - centroid
        covariance = centered.T @ centered / count
        rank = int(np.linalg.matrix_rank(centered, tol=1e-10))
        inertia = np.trace(covariance) * np.eye(3) - covariance
    else:
        distances = np.zeros((0, 0), dtype=float)
        gram = np.zeros((0, 0), dtype=float)
        centroid = np.zeros(3, dtype=float)
        covariance = np.zeros((3, 3), dtype=float)
        inertia = np.zeros((3, 3), dtype=float)
        rank = 0

    pairwise_amplitudes = []
    candidate_distances = None
    phase_complete = all(
        node.metadata.get("amplitude_phase_known", True)
        or abs(node.amplitude) <= 1e-14
        for node in nodes
    )
    if metric_scales is not None and phase_complete:
        sx = float(metric_scales["s_o1"])
        sy = float(metric_scales["s_o2"])
        sa = float(metric_scales["s_amplitude"])
        ell = float(metric_scales.get("length_scale", 1.0))
        if min(sx, sy, sa, ell) <= 0 or not np.all(np.isfinite([sx, sy, sa, ell])):
            raise ValueError("All candidate metric scales must be finite and positive.")
        candidate_distances = np.zeros((count, count), dtype=float)
    for i, left in enumerate(nodes):
        for j in range(i + 1, count):
            right = nodes[j]
            delta_a = right.amplitude - left.amplitude
            phase_difference = (
                float(np.angle(right.amplitude * np.conjugate(left.amplitude)))
                if abs(left.amplitude) > 1e-14 and abs(right.amplitude) > 1e-14
                else None
            )
            pair_phase_known = (
                left.metadata.get("amplitude_phase_known", True)
                and right.metadata.get("amplitude_phase_known", True)
            ) or abs(left.amplitude) <= 1e-14 or abs(right.amplitude) <= 1e-14
            plus_probability = (
                float(abs(left.amplitude + right.amplitude) ** 2)
                if pair_phase_known else None
            )
            minus_probability = (
                float(abs(left.amplitude - right.amplitude) ** 2)
                if pair_phase_known else None
            )
            pairwise_amplitudes.append({
                "source": left.id,
                "target": right.id,
                "delta_amplitude": (
                    {"real": float(delta_a.real), "imag": float(delta_a.imag)}
                    if pair_phase_known else None
                ),
                "delta_amplitude_modulus": float(abs(right.amplitude) - abs(left.amplitude)),
                "delta_probability": float(right.probability - left.probability),
                "relative_phase_difference": phase_difference if pair_phase_known else None,
                "complex_amplitude_relation_available": pair_phase_known,
                "constructive_interference_probability": plus_probability,
                "destructive_interference_probability": minus_probability,
            })
            if candidate_distances is not None:
                value = ell * np.sqrt(
                    ((right.o1 - left.o1) / sx) ** 2
                    + ((right.o2 - left.o2) / sy) ** 2
                    + (abs(delta_a) / sa) ** 2
                )
                candidate_distances[i, j] = candidate_distances[j, i] = float(value)

    result: dict[str, Any] = {
        "embedding": "R_i=(O1_i,O2_i,|A_i|), with complex A_i retained separately",
        "node_ids": [node.id for node in nodes],
        "euclidean": {
            "pairwise_distance_matrix": distances.tolist(),
            "gram_matrix": gram.tolist(),
            "centroid": centroid.tolist(),
            "covariance_tensor": covariance.tolist(),
            "inertia_tensor": inertia.tolist(),
            "affine_rank": rank,
            "node_count": count,
        },
        "pairwise_amplitude_relations": pairwise_amplitudes,
        "polygon_geometry": space.to_dict()["polygons"],
        "interpretation": {
            "euclidean_embedding_metric": "distances in the displayed (O1,O2,|A|) embedding",
            "complex_amplitude_metric": "candidate metric on (O1,O2,Re(A),Im(A)); phase convention is basis-dependent",
            "probability": "P_i=|A_i|^2",
            "interference": "computed from the full complex amplitudes",
            "automatic_invariance_claim": False,
        },
    }
    if correlation_metric_scales is not None:
        sx = float(correlation_metric_scales["s_o1"])
        sy = float(correlation_metric_scales["s_o2"])
        sn = float(correlation_metric_scales["s_occupation"])
        sg = float(correlation_metric_scales["s_coherence"])
        ell = float(correlation_metric_scales.get("length_scale", 1.0))
        if min(sx, sy, sn, sg, ell) <= 0 or not np.all(np.isfinite([sx, sy, sn, sg, ell])):
            raise ValueError("All correlation metric scales must be finite and positive.")
        occupation = [
            node.metadata.get("occupation_probability")
            for node in nodes
        ]
        mode_indices = [node.metadata.get("mode_index") for node in nodes]
        coherence = {}
        coherence_complete = all("coherence_row" in node.metadata for node in nodes)
        for i, node in enumerate(nodes):
            for entry in node.metadata.get("coherence_row", []):
                coherence[(mode_indices[i], int(entry["mode"]))] = complex(
                    float(entry["real"]), float(entry["imag"])
                )
        corr_distances = np.zeros((count, count), dtype=float)
        available = True
        for i, left in enumerate(nodes):
            for j in range(i + 1, count):
                right = nodes[j]
                ni, nj = occupation[i], occupation[j]
                mi, mj = mode_indices[i], mode_indices[j]
                gamma = (
                    coherence.get((mi, mj), 0.0 + 0.0j)
                    if coherence_complete and mi is not None and mj is not None
                    else None
                )
                if ni is None or nj is None or gamma is None:
                    available = False
                    continue
                value = ell * np.sqrt(
                    ((right.o1 - left.o1) / sx) ** 2
                    + ((right.o2 - left.o2) / sy) ** 2
                    + ((np.sqrt(float(ni)) - np.sqrt(float(nj))) / sn) ** 2
                    + (abs(gamma) / sg) ** 2
                )
                corr_distances[i, j] = corr_distances[j, i] = float(value)
        result["candidate_correlation_metric"] = {
            "available": available,
            "distance_matrix": corr_distances.tolist() if available else None,
            "scales": {
                "s_o1": sx, "s_o2": sy, "s_occupation": sn,
                "s_coherence": sg, "length_scale": ell,
            },
            "formula": "ell*sqrt((ΔO1/s_o1)^2+(ΔO2/s_o2)^2+(Δsqrt(N)/s_occupation)^2+|Gamma_ij|^2/s_coherence^2)",
            "status": (
                "candidate_many_body_correlation_metric_not_universal_physical_metric"
                if available else "insufficient_mode_occupation_or_coherence_metadata"
            ),
            "metric_axioms": _metric_axiom_report(corr_distances) if available else None,
        }
    if metric_scales is not None and candidate_distances is None:
        result["candidate_complex_amplitude_metric"] = {
            "available": False,
            "distance_matrix": None,
            "reason": "At least one occupied mode has no phase fixed by available coherence; a complex-amplitude metric would invent phase information.",
            "status": "undetermined_phase_not_a_metric_input",
        }
    if candidate_distances is not None:
        result["candidate_complex_amplitude_metric"] = {
            "available": True,
            "distance_matrix": candidate_distances.tolist(),
            "scales": {
                "s_o1": sx, "s_o2": sy, "s_amplitude": sa, "length_scale": ell,
            },
            "formula": "ell*sqrt((ΔO1/s_o1)^2+(ΔO2/s_o2)^2+|ΔA|^2/s_amplitude^2)",
            "status": "candidate_representation_metric_not_universal_physical_metric",
            "metric_axioms": _metric_axiom_report(candidate_distances),
        }
    return result
