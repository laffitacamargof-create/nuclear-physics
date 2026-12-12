"""Open-system fermionic dynamics for the Laffita engine (Lindblad master equation)."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

import numpy as np
from scipy.integrate import solve_ivp

from .fermionic_geometry import _index, _occupied, expand_operator_request, one_body_density_matrix
from .laffita_many_body import _density_matrix, analyze_many_body_laffita


def fermionic_ladder_matrix(n_modes: int, mode: int, kind: str) -> np.ndarray:
    if mode < 0 or mode >= n_modes:
        raise ValueError("Jump operator mode index is outside the register.")
    if kind not in {"create", "annihilate"}:
        raise ValueError("Ladder matrix kind must be create or annihilate.")
    dimension = 1 << n_modes
    matrix = np.zeros((dimension, dimension), dtype=np.complex128)
    for source in range(dimension):
        occupied = set(_occupied(source, n_modes))
        if kind == "annihilate" and mode not in occupied:
            continue
        if kind == "create" and mode in occupied:
            continue
        sign = -1 if sum(item < mode for item in occupied) % 2 else 1
        if kind == "annihilate":
            occupied.remove(mode)
        else:
            occupied.add(mode)
        matrix[_index(occupied, n_modes), source] = sign
    return matrix


def _jump_matrix(spec: Mapping[str, Any], n_modes: int) -> tuple[np.ndarray, float, str]:
    rate = float(spec.get("rate", 1.0))
    if not np.isfinite(rate) or rate < 0:
        raise ValueError("Lindblad jump rates must be finite and nonnegative.")
    if "matrix" in spec:
        operator = np.asarray(spec["matrix"], dtype=np.complex128)
    else:
        kind = str(spec.get("type", "")).strip().lower()
        if kind in {"create", "annihilate"}:
            operator = fermionic_ladder_matrix(n_modes, int(spec.get("mode", -1)), kind)
        else:
            operations = expand_operator_request(spec, n_modes)
            dimension = 1 << n_modes
            operator = np.eye(dimension, dtype=np.complex128)
            for operation in operations:
                ladder = fermionic_ladder_matrix(
                    n_modes, int(operation["mode"]), str(operation["type"])
                )
                operator = ladder @ operator
    dimension = 1 << n_modes
    if operator.shape != (dimension, dimension):
        raise ValueError("Each Lindblad jump matrix must act on the complete Fock register.")
    if not np.all(np.isfinite(operator.real)) or not np.all(np.isfinite(operator.imag)):
        raise ValueError("Lindblad jump operator entries must be finite.")
    return operator, rate, str(spec.get("label", spec.get("type", "jump")))


def _serialize_complex_matrix(matrix: np.ndarray) -> list[list[dict[str, float]]]:
    return [
        [{"real": float(value.real), "imag": float(value.imag)} for value in row]
        for row in np.asarray(matrix, dtype=np.complex128)
    ]


def evolve_laffita_lindblad(
    initial_state: Sequence[complex] | Sequence[Sequence[complex]],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    times: Sequence[float],
    jump_operators: Sequence[Mapping[str, Any]],
    *,
    hbar: float = 1.0,
    hamiltonian_samples: Sequence[Sequence[Sequence[complex]]] | None = None,
    x_observable: str | None = None,
    y_observable: str | None = None,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    mode_labels: Sequence[Any] | None = None,
    units: Mapping[str, str] | None = None,
    structural_edges: Sequence[Mapping[str, Any]] | None = None,
    method: str = "DOP853",
    rtol: float = 1e-9,
    atol: float = 1e-11,
) -> list[dict[str, Any]]:
    """Integrate dρ/dt=-i[H,ρ]/hbar + Σγ(LρL†-{L†L,ρ}/2)."""
    dimension = 1 << int(n_modes)
    raw = np.asarray(initial_state, dtype=np.complex128)
    if raw.ndim == 1:
        if raw.size != dimension:
            raise ValueError("Initial statevector dimension does not match n_modes.")
        norm = float(np.vdot(raw, raw).real)
        if abs(norm - 1.0) > 1e-7:
            raise ValueError("Initial pure state must be normalized.")
        rho0 = np.outer(raw, np.conjugate(raw))
    elif raw.ndim == 2:
        rho0 = _density_matrix(raw, n_modes)
    else:
        raise ValueError("Initial state must be a statevector or density matrix.")

    H0 = np.asarray(hamiltonian, dtype=np.complex128)
    if H0.shape != (dimension, dimension) or not np.allclose(H0, H0.conj().T, atol=1e-9):
        raise ValueError("Hamiltonian must be a Hermitian matrix on the complete Fock register.")
    if not np.isfinite(hbar) or hbar <= 0:
        raise ValueError("hbar must be finite and positive.")
    sample_times = [float(value) for value in times]
    if len(sample_times) < 1 or not np.all(np.isfinite(sample_times)):
        raise ValueError("Provide at least one finite sample time.")
    if any(right <= left for left, right in zip(sample_times, sample_times[1:])):
        raise ValueError("Lindblad sample times must be strictly increasing.")
    if not np.isfinite(rtol) or not np.isfinite(atol) or rtol <= 0 or atol <= 0:
        raise ValueError("ODE tolerances must be finite and positive.")

    if hamiltonian_samples is not None:
        sampled = np.asarray(hamiltonian_samples, dtype=np.complex128)
        if sampled.shape != (len(sample_times), dimension, dimension):
            raise ValueError("hamiltonian_samples must contain one full Hamiltonian per sample time.")
        if any(not np.allclose(item, item.conj().T, atol=1e-9) for item in sampled):
            raise ValueError("Every time-dependent Hamiltonian sample must be Hermitian.")
    else:
        sampled = np.repeat(H0[None, :, :], len(sample_times), axis=0)

    jumps = [_jump_matrix(spec, n_modes) for spec in jump_operators]
    jump_data = []
    for operator, rate, label in jumps:
        jump_data.append((operator, operator.conj().T @ operator, rate, label))

    def hamiltonian_at(time: float) -> np.ndarray:
        if len(sample_times) == 1:
            return sampled[0]
        right = int(np.searchsorted(sample_times, time, side="right"))
        if right <= 0:
            return sampled[0]
        if right >= len(sample_times):
            return sampled[-1]
        left = right - 1
        fraction = (time - sample_times[left]) / (sample_times[right] - sample_times[left])
        return (1.0 - fraction) * sampled[left] + fraction * sampled[right]

    def rhs(time: float, flat: np.ndarray) -> np.ndarray:
        rho = flat.reshape(dimension, dimension)
        H = hamiltonian_at(time)
        derivative = (-1j / hbar) * (H @ rho - rho @ H)
        for operator, product, rate, _label in jump_data:
            if rate == 0:
                continue
            derivative += rate * (
                operator @ rho @ operator.conj().T
                - 0.5 * (product @ rho + rho @ product)
            )
        return derivative.reshape(-1)

    if len(sample_times) == 1:
        states = [rho0]
    else:
        solution = solve_ivp(
            rhs,
            (sample_times[0], sample_times[-1]),
            rho0.reshape(-1),
            t_eval=np.asarray(sample_times, dtype=float),
            method=method,
            rtol=rtol,
            atol=atol,
        )
        if not solution.success:
            raise ValueError(f"Lindblad integration failed: {solution.message}")
        states = []
        for column in range(solution.y.shape[1]):
            rho = solution.y[:, column].reshape(dimension, dimension)
            rho = 0.5 * (rho + rho.conj().T)
            trace = np.trace(rho)
            if abs(trace.imag) > 1e-7 or abs(trace.real - 1.0) > 1e-6:
                raise ValueError("Lindblad integration failed to preserve unit trace.")
            if np.min(np.linalg.eigvalsh(rho)) < -1e-6:
                raise ValueError("Lindblad integration produced a non-positive density matrix.")
            states.append(rho)

    snapshots = []
    spaces = []
    for time, rho in zip(sample_times, states):
        physical = {
            "state_norm": float(np.trace(rho).real),
            "state_kind": "mixed",
            "purity": float(np.trace(rho @ rho).real),
            "energy_expectation": float(np.trace(rho @ hamiltonian_at(time)).real),
            "fermion_parity_expectation": float(sum(
                ((-1) ** index.bit_count()) * float(np.real(rho[index, index]))
                for index in range(dimension)
            )),
        }
        one_body = one_body_density_matrix(rho, n_modes)
        physical["particle_number_expectation"] = float(np.trace(one_body).real)
        physical["natural_occupation_spectrum"] = [
            float(value) for value in np.linalg.eigvalsh(one_body)
        ]
        analysis = analyze_many_body_laffita(rho, n_modes, correlation_max_order=min(2, n_modes))
        frame: dict[str, Any] = {
            "time": float(time),
            "state_kind": "mixed",
            "density_matrix": _serialize_complex_matrix(rho),
            "physical_invariants": physical,
            "one_body_correlation_matrix": analysis["one_body_correlation_matrix"],
            "coherence_magnitude_matrix": analysis["coherence_magnitude_matrix"],
            "correlation_hierarchy": analysis["correlation_hierarchy"],
            "collective_overlaps": [],
            "semantics": {
                "mixed_state_entanglement_requires_separability_criterion": True,
                "dissipative_dynamics": "Lindblad completely-positive trace-preserving generator",
            },
        }
        if x_observable and y_observable:
            from .laffita_dynamics import build_laffita_mode_snapshot
            space, diagnostics = build_laffita_mode_snapshot(
                rho, hamiltonian_at(time), n_modes,
                x_observable=x_observable,
                y_observable=y_observable,
                observable_matrices=observable_matrices,
                mode_momenta=mode_momenta,
                mode_labels=mode_labels,
                units=units,
                structural_edges=structural_edges,
                name=f"Espacio de Laffita · abierto · t={time:g}",
                basis_id="independent_fermionic_modes",
            )
            payload = space.to_dict()
            spaces.append(space)
            frame.update({
                "nodes": payload["nodes"],
                "couplings": payload["couplings"],
                "polygons": payload["polygons"],
                "hyperedges": payload["hyperedges"],
                "geometric_invariants": diagnostics["geometric_invariants"],
                "coordinate_spaces": diagnostics.get("coordinate_spaces", {}),
                "physical_invariants": {
                    **physical,
                    **diagnostics["physical_invariants"],
                },
                "graph_type": "mode",
                "vertex_semantics": "independent_fermionic_field_modes",
                "x_observable": x_observable,
                "y_observable": y_observable,
            })
        snapshots.append(frame)

    if len(spaces) > 1:
        from .laffita_reconfiguration import reconfigure_space
        for index in range(1, len(snapshots)):
            snapshots[index]["reconfiguration_from_previous"] = reconfigure_space(
                spaces[index - 1], spaces[index]
            ).to_dict()
    return snapshots
