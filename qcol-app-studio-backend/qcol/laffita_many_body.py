"""Many-body correlators, fermionic reduced states and collective Laffita geometry.

The module keeps three layers distinct:
- full complex Fock amplitudes and CAR-derived correlators,
- entanglement across explicitly declared mode bipartitions,
- representational coincidences/collective positions attached to mode nodes.
"""
from __future__ import annotations

from itertools import combinations
from math import log
from typing import Any, Mapping, Sequence

import numpy as np

from .fermionic_geometry import _index, _occupied


def _statevector(state: Sequence[complex], n_modes: int) -> np.ndarray:
    psi = np.asarray(state, dtype=np.complex128).reshape(-1)
    if n_modes < 1 or psi.size != 1 << n_modes:
        raise ValueError("Statevector dimension must equal 2**n_modes.")
    if not np.all(np.isfinite(psi.real)) or not np.all(np.isfinite(psi.imag)):
        raise ValueError("Statevector amplitudes must be finite.")
    norm = float(np.vdot(psi, psi).real)
    if abs(norm - 1.0) > 1e-7:
        raise ValueError("The global fermionic state must be normalized.")
    return psi


def _density_matrix(state: Sequence[Sequence[complex]], n_modes: int) -> np.ndarray:
    rho = np.asarray(state, dtype=np.complex128)
    dimension = 1 << n_modes
    if rho.shape != (dimension, dimension):
        raise ValueError("Density matrix dimension must equal 2**n_modes on both axes.")
    if not np.all(np.isfinite(rho.real)) or not np.all(np.isfinite(rho.imag)):
        raise ValueError("Density matrix entries must be finite.")
    if not np.allclose(rho, rho.conj().T, atol=1e-9):
        raise ValueError("Global density matrix must be Hermitian.")
    if not np.isclose(np.trace(rho).real, 1.0, atol=1e-7):
        raise ValueError("Global density matrix must have unit trace.")
    eigenvalues = np.linalg.eigvalsh(rho)
    if np.min(eigenvalues) < -1e-8:
        raise ValueError("Global density matrix must be positive semidefinite.")
    return 0.5 * (rho + rho.conj().T)


def _apply_product(
    psi: np.ndarray, n_modes: int, operations: Sequence[tuple[str, int]]
) -> np.ndarray:
    """Apply ladder operators in execution order, without renormalizing."""
    output = np.zeros_like(psi)
    for source_index, amplitude in enumerate(psi):
        if abs(amplitude) <= 1e-14:
            continue
        occupied = set(_occupied(source_index, n_modes))
        coefficient = complex(amplitude)
        valid = True
        for kind, mode in operations:
            if mode < 0 or mode >= n_modes:
                raise ValueError("A correlator references a mode outside the register.")
            if kind == "annihilate":
                if mode not in occupied:
                    valid = False
                    break
            elif kind == "create":
                if mode in occupied:
                    valid = False
                    break
            else:
                raise ValueError("Unsupported ladder operator.")
            if sum(item < mode for item in occupied) % 2:
                coefficient = -coefficient
            if kind == "annihilate":
                occupied.remove(mode)
            else:
                occupied.add(mode)
        if valid:
            output[_index(occupied, n_modes)] += coefficient
    return output


def fermionic_correlation_hierarchy(
    state: Sequence[complex] | Sequence[Sequence[complex]],
    n_modes: int,
    *,
    max_order: int | None = None,
) -> dict[str, Any]:
    """Compute Γ^(p) for pure vectors or mixed density matrices."""
    raw = np.asarray(state, dtype=np.complex128)
    pure = raw.ndim == 1
    psi = _statevector(raw, n_modes) if pure else None
    rho = None if pure else _density_matrix(raw, n_modes)
    order = n_modes if max_order is None else int(max_order)
    if order < 1 or order > n_modes:
        raise ValueError("max_order must be between 1 and n_modes.")
    dimension = 1 << n_modes
    hierarchy: dict[str, Any] = {}
    for p in range(1, order + 1):
        subsets = list(combinations(range(n_modes), p))
        tensor = []
        for create_modes in subsets:
            row = []
            for annihilate_modes in subsets:
                operations = [("annihilate", mode) for mode in annihilate_modes]
                operations.extend(("create", mode) for mode in reversed(create_modes))
                if pure:
                    transformed = _apply_product(psi, n_modes, operations)
                    value = np.vdot(psi, transformed)
                else:
                    operator = np.zeros((dimension, dimension), dtype=np.complex128)
                    for basis_index in range(dimension):
                        basis = np.zeros(dimension, dtype=np.complex128)
                        basis[basis_index] = 1.0
                        operator[:, basis_index] = _apply_product(basis, n_modes, operations)
                    value = np.trace(rho @ operator)
                row.append({"real": float(value.real), "imag": float(value.imag)})
            tensor.append(row)
        hierarchy[str(p)] = {
            "order": p,
            "mode_subsets": [list(item) for item in subsets],
            "tensor": tensor,
            "definition": "Gamma^(p)_{I;J}=Tr(rho a†_{i1}...a†_{ip} a_{jp}...a_{j1})",
        }
    return {
        "max_order_computed": order,
        "state_kind": "pure" if pure else "mixed",
        "correlations": hierarchy,
    }


def _fermionic_reordered_coefficient(
    occupied: tuple[int, ...], ordered_modes: Sequence[int], n_modes: int
) -> tuple[int, int]:
    """Return reordered Fock index and fermionic permutation sign."""
    rank = {mode: index for index, mode in enumerate(ordered_modes)}
    ranks = [rank[mode] for mode in occupied]
    inversions = sum(
        1 for i in range(len(ranks)) for j in range(i + 1, len(ranks))
        if ranks[i] > ranks[j]
    )
    new_occupied = {rank[mode] for mode in occupied}
    return _index(new_occupied, n_modes), (-1 if inversions % 2 else 1)


def fermionic_reduced_density_matrix(
    state: Sequence[complex] | Sequence[Sequence[complex]],
    n_modes: int,
    subsystem_modes: Sequence[int],
) -> np.ndarray:
    """Fermionic mode partial trace after a signed reordering of modes."""
    raw = np.asarray(state, dtype=np.complex128)
    pure = raw.ndim == 1
    psi = _statevector(raw, n_modes) if pure else None
    rho_global = None if pure else _density_matrix(raw, n_modes)
    subsystem = tuple(int(mode) for mode in subsystem_modes)
    if not subsystem or len(set(subsystem)) != len(subsystem):
        raise ValueError("A subsystem must contain distinct mode indices.")
    if any(mode < 0 or mode >= n_modes for mode in subsystem):
        raise ValueError("Subsystem mode index is outside the register.")
    complement = tuple(mode for mode in range(n_modes) if mode not in subsystem)
    ordered_modes = subsystem + complement
    d_a, d_b = 1 << len(subsystem), 1 << len(complement)
    dimension = 1 << n_modes
    if pure:
        coefficient_matrix = np.zeros((d_a, d_b), dtype=np.complex128)
        for old_index, amplitude in enumerate(psi):
            occupied = _occupied(old_index, n_modes)
            new_index, sign = _fermionic_reordered_coefficient(
                occupied, ordered_modes, n_modes
            )
            coefficient_matrix[new_index >> len(complement), new_index & (d_b - 1)] = sign * amplitude
        reduced = coefficient_matrix @ coefficient_matrix.conj().T
    else:
        permutation = np.zeros((dimension, dimension), dtype=np.complex128)
        for old_index in range(dimension):
            occupied = _occupied(old_index, n_modes)
            new_index, sign = _fermionic_reordered_coefficient(
                occupied, ordered_modes, n_modes
            )
            permutation[new_index, old_index] = sign
        reordered = permutation @ rho_global @ permutation.conj().T
        tensor = reordered.reshape(d_a, d_b, d_a, d_b)
        reduced = np.trace(tensor, axis1=1, axis2=3)
    reduced = 0.5 * (reduced + reduced.conj().T)
    return reduced


def density_matrix_entanglement(rho: Sequence[Sequence[complex]]) -> dict[str, float]:
    matrix = np.asarray(rho, dtype=np.complex128)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1]:
        raise ValueError("Reduced density matrix must be square.")
    if not np.allclose(matrix, matrix.conj().T, atol=1e-9):
        raise ValueError("Reduced density matrix must be Hermitian.")
    if not np.isclose(np.trace(matrix).real, 1.0, atol=1e-7):
        raise ValueError("Reduced density matrix must have unit trace.")
    eigenvalues = np.linalg.eigvalsh(matrix)
    if np.min(eigenvalues) < -1e-8:
        raise ValueError("Reduced density matrix must be positive semidefinite.")
    eigenvalues = np.clip(eigenvalues, 0.0, 1.0)
    nonzero = eigenvalues[eigenvalues > 1e-14]
    purity = float(np.sum(eigenvalues ** 2))
    entropy = float(-np.sum(nonzero * np.log(nonzero)))
    linear = float(max(0.0, 1.0 - purity))
    return {
        "purity": purity,
        "linear_entropy": linear,
        "von_neumann_entropy_nats": entropy,
        "entropy_bits": entropy / log(2.0),
        "eigenvalues": [float(value) for value in eigenvalues],
    }


def _global_parity_probabilities(state: np.ndarray, n_modes: int) -> tuple[float, float]:
    raw = np.asarray(state, dtype=np.complex128)
    probabilities = np.abs(raw) ** 2 if raw.ndim == 1 else np.real(np.diag(raw))
    total = float(np.sum(probabilities))
    if total <= 0:
        raise ValueError("The state has zero trace/norm.")
    even = sum(float(probabilities[index]) for index in range(1 << n_modes) if index.bit_count() % 2 == 0) / total
    odd = sum(float(probabilities[index]) for index in range(1 << n_modes) if index.bit_count() % 2 == 1) / total
    return float(even), float(odd)


def _parity_resolved_accessible_entanglement(
    reduced_density: np.ndarray,
    global_parity_probabilities: tuple[float, float],
    *,
    tolerance: float = 1e-10,
) -> dict[str, Any]:
    even_global, odd_global = global_parity_probabilities
    definite = max(even_global, odd_global) >= 1.0 - tolerance
    sectors = []
    accessible_entropy_bits = 0.0
    accessible_linear_entropy = 0.0
    for parity in (0, 1):
        indices = [index for index in range(reduced_density.shape[0]) if index.bit_count() % 2 == parity]
        block = reduced_density[np.ix_(indices, indices)]
        probability = float(np.real(np.trace(block)))
        if probability <= tolerance:
            sectors.append({"local_parity": parity, "probability": max(0.0, probability), "entropy_bits": 0.0})
            continue
        normalized = block / probability
        eigenvalues = np.clip(np.real(np.linalg.eigvalsh(normalized)), 0.0, 1.0)
        eigenvalues = eigenvalues[eigenvalues > tolerance]
        entropy = float(-np.sum(eigenvalues * np.log2(eigenvalues))) if eigenvalues.size else 0.0
        linear = float(max(0.0, 1.0 - np.real(np.trace(normalized @ normalized))))
        accessible_entropy_bits += probability * entropy
        accessible_linear_entropy += probability * linear
        sectors.append({
            "local_parity": parity,
            "probability": probability,
            "entropy_bits": entropy,
            "linear_entropy": linear,
            "sector_dimension": len(indices),
        })
    return {
        "global_parity_sector_probabilities": {
            "even": even_global, "odd": odd_global,
        },
        "global_parity_is_definite": definite,
        "local_parity_sector_probabilities": sectors,
        "accessible_entanglement_entropy_bits": float(accessible_entropy_bits) if definite else None,
        "accessible_entanglement_linear_entropy": float(accessible_linear_entropy) if definite else None,
        "parity_superselection_scope": "local_parity_twirl_for_definite_global_parity_states",
        "unavailable_reason": None if definite else "global_state_has_coherence_or_mixture_across_total_parity_sectors",
    }


def _car_reordered_ppt_diagnostic(
    state: np.ndarray,
    n_modes: int,
    subsystem_modes: Sequence[int],
    *,
    parity_superselection: bool = True,
    tolerance: float = 1e-10,
) -> dict[str, Any]:
    """PPT witness after CAR-signed mode reordering and optional local parity twirl.

    NPT proves entanglement. PPT proves separability only in 2x2 (or 2x3)
    tensor dimensions; larger PPT cases remain inconclusive.
    """
    raw = np.asarray(state, dtype=np.complex128)
    pure = raw.ndim == 1
    psi = _statevector(raw, n_modes) if pure else None
    rho_global = np.outer(psi, psi.conj()) if pure else _density_matrix(raw, n_modes)
    subsystem = tuple(int(mode) for mode in subsystem_modes)
    complement = tuple(mode for mode in range(n_modes) if mode not in subsystem)
    if not complement:
        return {
            "status": "no_bipartition",
            "negativity": None,
            "normalized_negativity": None,
            "logarithmic_negativity_bits": None,
            "partial_transpose_eigenvalues": [],
            "subsystem_dimensions": [1 << len(subsystem), 1],
            "local_parity_superselection_applied": bool(parity_superselection),
            "criterion": "no_complementary_subsystem",
            "interpretation": "A full-mode set does not define a bipartition.",
        }
    ordered_modes = subsystem + complement
    d_a, d_b = 1 << len(subsystem), 1 << len(complement)
    dimension = 1 << n_modes
    permutation = np.zeros((dimension, dimension), dtype=np.complex128)
    for old_index in range(dimension):
        occupied = _occupied(old_index, n_modes)
        new_index, sign = _fermionic_reordered_coefficient(
            occupied, ordered_modes, n_modes
        )
        permutation[new_index, old_index] = sign
    reordered = permutation @ rho_global @ permutation.conj().T
    tensor = reordered.reshape(d_a, d_b, d_a, d_b)
    if parity_superselection:
        parity_a = [index.bit_count() % 2 for index in range(d_a)]
        parity_b = [index.bit_count() % 2 for index in range(d_b)]
        for a in range(d_a):
            for b in range(d_b):
                for ap in range(d_a):
                    for bp in range(d_b):
                        if parity_a[a] != parity_a[ap] or parity_b[b] != parity_b[bp]:
                            tensor[a, b, ap, bp] = 0.0
    partial_transpose = tensor.transpose(2, 1, 0, 3).reshape(dimension, dimension)
    partial_transpose = 0.5 * (partial_transpose + partial_transpose.conj().T)
    eigenvalues = np.real(np.linalg.eigvalsh(partial_transpose))
    negativity = float(np.sum(np.abs(eigenvalues[eigenvalues < -tolerance])))
    max_negativity = max(0.5, (min(d_a, d_b) - 1.0) / 2.0)
    normalized = float(np.clip(negativity / max_negativity, 0.0, 1.0))
    ppt = negativity <= tolerance
    ppt_sufficient = min(d_a, d_b) == 2 and max(d_a, d_b) <= 3
    status = "npt_entangled" if not ppt else "ppt_separable_2x2" if ppt_sufficient else "ppt_inconclusive"
    return {
        "status": status,
        "negativity": negativity,
        "normalized_negativity": normalized,
        "logarithmic_negativity_bits": float(np.log2(1.0 + 2.0 * negativity)),
        "partial_transpose_eigenvalues": [float(value) for value in eigenvalues],
        "subsystem_dimensions": [d_a, d_b],
        "local_parity_superselection_applied": bool(parity_superselection),
        "criterion": "PPT_after_CAR_signed_mode_reordering_and_local_parity_twirl",
        "interpretation": (
            "NPT is an entanglement witness; PPT is sufficient for 2x2 mode cuts, "
            "but is inconclusive for larger dimensions."
        ),
    }


def _partition_metrics(
    state: np.ndarray, n_modes: int, modes: Sequence[int], *,
    parity_superselection: bool = True,
) -> dict[str, Any]:
    subsystem = tuple(sorted(int(mode) for mode in modes))
    complement = tuple(mode for mode in range(n_modes) if mode not in subsystem)
    rho = fermionic_reduced_density_matrix(state, n_modes, subsystem)
    metrics = density_matrix_entanglement(rho)
    parity_report = _parity_resolved_accessible_entanglement(
        rho, _global_parity_probabilities(state, n_modes)
    )
    ppt_report = _car_reordered_ppt_diagnostic(
        state, n_modes, subsystem, parity_superselection=parity_superselection
    )
    if complement:
        max_linear = 1.0 - 1.0 / min(1 << len(subsystem), 1 << len(complement))
        normalized = metrics["linear_entropy"] / max_linear if max_linear > 0 else 0.0
        cut_defined = True
    else:
        normalized = 0.0
        cut_defined = False
    return {
        "subsystem_modes": list(subsystem),
        "complement_modes": list(complement),
        "cut_defined": cut_defined,
        "normalized_cut_entanglement_intensity": float(np.clip(normalized, 0.0, 1.0)),
        "normalized_accessible_cut_entanglement_intensity": (
            float(np.clip(
                parity_report["accessible_entanglement_linear_entropy"] / max_linear, 0.0, 1.0
            ))
            if complement and parity_report["accessible_entanglement_linear_entropy"] is not None and max_linear > 0
            else None
        ),
        **parity_report,
        "mixed_state_separability_diagnostic": ppt_report,
        **metrics,
        "reduced_density_matrix": [
            [{"real": float(value.real), "imag": float(value.imag)} for value in row]
            for row in rho
        ],
    }


def partial_configuration_groups(
    mode_labels: Sequence[Any] | None,
    n_modes: int,
    partial_keys: Sequence[str] | None,
) -> list[dict[str, Any]]:
    """Group distinct complete modes by an explicitly selected partial label."""
    if mode_labels is None:
        if partial_keys:
            raise ValueError("partial_keys requires complete mode_labels.")
        return []
    if len(mode_labels) != n_modes:
        raise ValueError("mode_labels must contain exactly one label per complete mode.")
    keys = tuple(str(key) for key in (partial_keys or ()))
    if not keys:
        raise ValueError("partial_keys must explicitly select the partial configuration.")
    groups: dict[tuple[str, ...], list[int]] = {}
    for index, label in enumerate(mode_labels):
        if not isinstance(label, Mapping):
            raise ValueError("Partial configuration grouping requires object-valued mode_labels.")
        missing = [key for key in keys if key not in label]
        if missing:
            raise ValueError(f"Mode {index} lacks partial label fields: {missing}.")
        key = tuple(str(label[field]) for field in keys)
        groups.setdefault(key, []).append(index)
    return [
        {
            "id": "partial:" + "|".join(key),
            "partial_keys": list(keys),
            "partial_values": list(key),
            "mode_indices": members,
            "complete_mode_labels": [dict(mode_labels[index]) for index in members],
            "distinct_complete_modes": len(members),
        }
        for key, members in groups.items()
    ]


def _node_amplitude_modulus(node: Mapping[str, Any]) -> float:
    amplitude = node.get("amplitude", {})
    if "modulus" in amplitude:
        return float(amplitude["modulus"])
    return float(abs(complex(
        float(amplitude.get("real", 0.0)),
        float(amplitude.get("imag", 0.0)),
    )))


def analyze_many_body_laffita(
    state: Sequence[complex] | Sequence[Sequence[complex]],
    n_modes: int,
    *,
    mode_labels: Sequence[Any] | None = None,
    partial_keys: Sequence[str] | None = None,
    collective_sets: Sequence[Mapping[str, Any]] | None = None,
    mode_nodes: Sequence[Mapping[str, Any]] | None = None,
    entanglement_tolerance: float = 1e-10,
    collective_scale: float = 1.0,
    correlation_max_order: int | None = None,
    parity_superselection: bool = True,
) -> dict[str, Any]:
    """Analyze pure or mixed fermionic states without conflating mixedness and entanglement."""
    raw = np.asarray(state, dtype=np.complex128)
    pure = raw.ndim == 1
    psi = _statevector(raw, n_modes) if pure else None
    rho = None if pure else _density_matrix(raw, n_modes)
    state_data = psi if pure else rho
    if not np.isfinite(collective_scale) or collective_scale <= 0:
        raise ValueError("collective_scale must be finite and positive.")

    hierarchy = fermionic_correlation_hierarchy(
        state_data, n_modes, max_order=correlation_max_order
    )
    one_body = hierarchy["correlations"]["1"]
    one_body_complex = np.asarray([
        [complex(item["real"], item["imag"]) for item in row]
        for row in one_body["tensor"]
    ], dtype=np.complex128)
    occupations = np.clip(np.real(np.diag(one_body_complex)), 0.0, 1.0)

    groups = partial_configuration_groups(mode_labels, n_modes, partial_keys)
    node_by_index = {
        int(node.get("mode_index")): node
        for node in (mode_nodes or [])
        if node.get("mode_index") is not None
    }
    partial_positions = []
    for group in groups:
        members = group["mode_indices"]
        coords = [node_by_index[index] for index in members if index in node_by_index]
        partial_occupation = float(sum(float(occupations[mode]) for mode in members))
        group["partial_occupation_expectation"] = partial_occupation
        if coords and len(coords) == len(members):
            x = float(np.mean([float(item["o1"]) for item in coords]))
            y = float(np.mean([float(item["o2"]) for item in coords]))
            z = float(np.sqrt(partial_occupation))
            group["coincident_position"] = {"x": x, "y": y, "z": z}
            group["coincidence_rule"] = "arithmetic_mean_for_O1_O2_and_sqrt_of_summed_mode_occupations_for_Z"
        else:
            group["coincident_position"] = None
            group["coincidence_rule"] = "partial_occupation_computed_but_geometric_coordinates_not_supplied"
        partial_positions.append(group)

    collective_results = []
    memberships: dict[int, list[str]] = {index: [] for index in range(n_modes)}
    used_ids: set[str] = set()
    for index, item in enumerate(collective_sets or []):
        members = tuple(int(mode) for mode in item.get("modes", []))
        if not members or len(set(members)) != len(members):
            raise ValueError("Each collective set needs distinct mode indices.")
        if any(mode < 0 or mode >= n_modes for mode in members):
            raise ValueError("A collective set references a mode outside the register.")
        group_id = str(item.get("id", f"collective_{index+1}"))
        if group_id in used_ids:
            raise ValueError("Collective set identifiers must be unique.")
        used_ids.add(group_id)

        if pure:
            if set(members) == set(range(n_modes)) and n_modes >= 2:
                partitions = []
                anchor = min(members)
                remaining = [mode for mode in members if mode != anchor]
                for size in range(0, len(remaining) + 1):
                    for tail in combinations(remaining, size):
                        left = tuple(sorted((anchor, *tail)))
                        if len(left) == n_modes:
                            continue
                        partitions.append(_partition_metrics(state_data, n_modes, left, parity_superselection=parity_superselection))
                intensity_key = (
                    "normalized_accessible_cut_entanglement_intensity"
                    if parity_superselection else "normalized_cut_entanglement_intensity"
                )
                partitions = [part for part in partitions if part.get(intensity_key) is not None]
                metrics = min(partitions, key=lambda part: part[intensity_key]) if partitions else None
                intensity = metrics[intensity_key] if metrics is not None else None
                criterion = (
                    "minimum_local_parity_accessible_linear_entropy_over_all_bipartitions"
                    if parity_superselection else "minimum_normalized_linear_entropy_over_all_bipartitions"
                )
                entangled = (
                    None if intensity is None else bool(intensity > entanglement_tolerance)
                )
                genuine_multipartite_candidate = entangled
            else:
                metrics = _partition_metrics(state_data, n_modes, members, parity_superselection=parity_superselection)
                intensity_key = (
                    "normalized_accessible_cut_entanglement_intensity"
                    if parity_superselection else "normalized_cut_entanglement_intensity"
                )
                intensity = metrics.get(intensity_key)
                entangled = (
                    None if intensity is None
                    else bool(metrics["cut_defined"] and intensity > entanglement_tolerance)
                )
                criterion = (
                    "local_parity_accessible_mode_cut_linear_entropy"
                    if parity_superselection else "pure_state_mode_cut_linear_entropy"
                )
                genuine_multipartite_candidate = False
        else:
            metrics = _partition_metrics(
                state_data, n_modes, members,
                parity_superselection=parity_superselection,
            )
            ppt = metrics["mixed_state_separability_diagnostic"]
            intensity = (
                ppt["normalized_negativity"] if ppt["status"] == "npt_entangled"
                else 0.0 if ppt["status"] == "ppt_separable_2x2"
                else None
            )
            entangled = (
                True if ppt["status"] == "npt_entangled"
                else False if ppt["status"] == "ppt_separable_2x2"
                else None
            )
            criterion = ppt["criterion"] + ":" + ppt["status"]
            genuine_multipartite_candidate = None
            metrics["interpretation"] = (
                "NPT witness establishes entanglement" if entangled is True
                else "PPT establishes separability for this 2x2 cut" if entangled is False
                else "PPT is inconclusive for this mixed-state subsystem dimension"
            )

        coords = [node_by_index[mode] for mode in members if mode in node_by_index]
        if len(coords) == len(members):
            x = float(item["x"]) if "x" in item else float(np.mean([float(node["o1"]) for node in coords]))
            y = float(item["y"]) if "y" in item else float(np.mean([float(node["o2"]) for node in coords]))
            xy_rule = "explicit_collective_observables" if "x" in item and "y" in item else "arithmetic_mean_of_member_observables"
        elif "x" in item and "y" in item:
            x, y = float(item["x"]), float(item["y"])
            xy_rule = "explicit_collective_observables"
        else:
            x = y = None
            xy_rule = "coordinates_not_supplied"
        z = (
            collective_scale * float(np.sqrt(intensity))
            if entangled is True and intensity is not None else None
        )
        collective_position = (
            {"x": x, "y": y, "z": z}
            if entangled is True and x is not None and y is not None and z is not None else None
        )
        result = {
            "id": group_id,
            "label": str(item.get("label", group_id)),
            "state_kind": "pure" if pure else "mixed",
            "mode_indices": list(members),
            "members": [f"mode:{mode}" for mode in members],
            "entanglement_criterion": criterion,
            "genuine_multipartite_entanglement_candidate": genuine_multipartite_candidate,
            "entangled_across_declared_cut": entangled,
            "chi_S": 1 if entangled is True else 0 if entangled is False else None,
            "collective_intensity": intensity,
            "collective_position": collective_position,
            "collective_coordinate_rule": {
                "xy": xy_rule,
                "z": ("collective_scale*sqrt(normalized_linear_entropy)" if pure else "collective_scale*sqrt(normalized_negativity)" if entangled is True else None),
                "scale": collective_scale if entangled is True else None,
            },
            "overlap_semantics": (
                "representational_shared_collective_position; individual node identities and positions are retained"
            ),
            "entanglement_diagnostic_scope": (
                "fermionic mode bipartition with CAR reordering and local parity-resolved accessible entropy"
                if parity_superselection else
                "fermionic mode bipartition with CAR reordering; local parity superselection explicitly disabled"
            ),
            "entanglement": metrics,
        }
        collective_results.append(result)
        if entangled is True:
            for mode in members:
                memberships[mode].append(group_id)

    for result in collective_results:
        result["overlapping_collective_sets"] = [
            other["id"] for other in collective_results
            if other["id"] != result["id"]
            and result["entangled_across_declared_cut"] is True
            and other["entangled_across_declared_cut"] is True
            and set(result["mode_indices"]) & set(other["mode_indices"])
        ]
        result["candidate_set_intersections"] = [
            other["id"] for other in collective_results
            if other["id"] != result["id"]
            and set(result["mode_indices"]) & set(other["mode_indices"])
        ]

    # Relational entanglement is recorded only when a declared cut passes its
    # applicable pure-state accessible-entropy or mixed-state PPT criterion.
    # It is not inferred from geometric coincidence or from a Hamiltonian edge.
    entanglement_hyperedges = []
    for group in collective_results:
        if group["entangled_across_declared_cut"] is not True:
            continue
        metrics = group["entanglement"]
        entanglement_hyperedges.append({
            "id": "entanglement:" + group["id"],
            "vertices": list(group["members"]),
            "inputs": [],
            "outputs": [],
            "port_semantics": "bidirectional",
            "weight": {"real": float(group["collective_intensity"]), "imag": 0.0},
            "label": "Candidato de entrelazamiento · " + group["label"],
            "structural": True,
            "active": True,
            "metadata": {
                "relationship_type": "entanglement_candidate",
                "state_kind": group["state_kind"],
                "partition": {
                    "subsystem_modes": metrics.get("subsystem_modes", []),
                    "complement_modes": metrics.get("complement_modes", []),
                },
                "criterion": group["entanglement_criterion"],
                "mixed_state_ppt_diagnostic": metrics.get("mixed_state_separability_diagnostic"),
                "entangled_across_declared_cut": True,
                "genuine_multipartite_entanglement_candidate": group[
                    "genuine_multipartite_entanglement_candidate"
                ],
                "normalized_cut_entanglement_intensity": group["collective_intensity"],
                "entropy_bits": metrics.get("entropy_bits"),
                "fermionic_parity_superselection_enforced": bool(parity_superselection),
                "interpretation": (
                    "state-dependent relation from the declared fermionic mode cut; "
                    "pure states use parity-resolved accessible entropy and mixed states use a "
                    "CAR-reordered PPT witness with dimension-dependent sufficiency"
                ),
            },
        })

    global_state: dict[str, Any]
    if pure:
        global_state = {
            "state_kind": "pure",
            "basis_amplitudes": [
                {"real": float(value.real), "imag": float(value.imag),
                 "probability": float(abs(value) ** 2)}
                for value in psi
            ],
            "norm": float(np.vdot(psi, psi).real),
        }
    else:
        eigenvalues = np.clip(np.linalg.eigvalsh(rho), 0.0, 1.0)
        nonzero = eigenvalues[eigenvalues > 1e-14]
        global_state = {
            "state_kind": "mixed",
            "density_matrix": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in rho
            ],
            "trace": float(np.trace(rho).real),
            "purity": float(np.sum(eigenvalues ** 2)),
            "von_neumann_entropy_nats": float(-np.sum(nonzero * np.log(nonzero))),
        }

    return {
        "schema_version": "laffita-many-body/1.0",
        "global_state": global_state,
        "partial_configuration_groups": partial_positions,
        "collective_overlaps": collective_results,
        "entanglement_hyperedges": entanglement_hyperedges,
        "node_collective_memberships": {
            str(mode): groups for mode, groups in memberships.items()
        },
        "correlation_hierarchy": hierarchy,
        "one_body_correlation_matrix": [
            [{"real": float(value.real), "imag": float(value.imag)} for value in row]
            for row in one_body_complex
        ],
        "one_body_correlation_convention": "Gamma[i,j]=<a_i^dagger a_j>",
        "coherence_magnitude_matrix": np.abs(one_body_complex).tolist(),
        "semantics": {
            "partial_coincidence_is_not_mode_identity": True,
            "collective_overlap_is_not_a_physical_space_coincidence": True,
            "correlation_is_not_entanglement": True,
            "hyperedges_are_not_entanglement_certificates": True,
            "entanglement_hyperedges_are_criterion_backed_candidates": True,
            "fermionic_parity_superselection_enforced": bool(parity_superselection),
            "entanglement_diagnostic_scope": (
                "local parity-resolved accessible entanglement for definite global parity"
                if parity_superselection else "ordinary mode-bipartition entanglement with parity superselection disabled"
            ),
            "mixed_state_entanglement_requires_separability_criterion": not pure,
            "mixed_state_ppt_scope": (
                "NPT proves entanglement; PPT proves separability only for 2x2 cuts and is inconclusive for larger cuts"
            ),
            "collective_cut": (
                "S versus complement for proper subsets; minimum over bipartitions for the full pure mode set"
                if pure else "mixed-state reduced entropy is subsystem mixedness, not an entanglement certificate"
            ),
        },
    }
