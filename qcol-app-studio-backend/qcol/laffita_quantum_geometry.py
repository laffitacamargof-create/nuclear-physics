"""Projective quantum geometry and basis-invariant fermionic diagnostics."""
from __future__ import annotations

from typing import Sequence

import numpy as np

from .fermionic_geometry import one_body_density_matrix


def _normalized_state(state: Sequence[complex]) -> np.ndarray:
    psi = np.asarray(state, dtype=np.complex128).reshape(-1)
    if not np.all(np.isfinite(psi.real)) or not np.all(np.isfinite(psi.imag)):
        raise ValueError("Quantum states must contain finite amplitudes.")
    norm = float(np.vdot(psi, psi).real)
    if norm <= 0 or not np.isfinite(norm):
        raise ValueError("A quantum state must have positive finite norm.")
    if abs(norm - 1.0) > 1e-7:
        raise ValueError("Projective quantum geometry expects normalized states.")
    return psi


def pure_state_fidelity(
    state_a: Sequence[complex], state_b: Sequence[complex]
) -> float:
    """F=|<ψ|φ>|², invariant under independent global phases."""
    psi, phi = _normalized_state(state_a), _normalized_state(state_b)
    if psi.shape != phi.shape:
        raise ValueError("State dimensions must agree.")
    return float(abs(np.vdot(psi, phi)) ** 2)


def fubini_study_distance(
    state_a: Sequence[complex], state_b: Sequence[complex]
) -> float:
    """Projective distance arccos(|<ψ|φ>|), in [0, π/2]."""
    fidelity = pure_state_fidelity(state_a, state_b)
    return float(np.arccos(np.sqrt(np.clip(fidelity, 0.0, 1.0))))


def fubini_study_line_element(
    state: Sequence[complex], tangent: Sequence[complex]
) -> float:
    """Squared infinitesimal FS speed for a normalized state curve."""
    psi = _normalized_state(state)
    delta = np.asarray(tangent, dtype=np.complex128).reshape(-1)
    if delta.shape != psi.shape:
        raise ValueError("State and tangent dimensions must agree.")
    if not np.all(np.isfinite(delta.real)) or not np.all(np.isfinite(delta.imag)):
        raise ValueError("State tangent must contain finite entries.")
    raw = np.vdot(delta, delta).real - abs(np.vdot(psi, delta)) ** 2
    return float(max(0.0, raw))


def pancharatnam_berry_phase(
    states: Sequence[Sequence[complex]], *, closed: bool = True
) -> float:
    """Discrete geometric phase from the cyclic product of neighboring overlaps."""
    if len(states) < 2:
        raise ValueError("At least two states are required for a geometric phase.")
    vectors = [_normalized_state(state) for state in states]
    if any(vector.shape != vectors[0].shape for vector in vectors):
        raise ValueError("All states in a path must have equal dimensions.")
    pairs = list(zip(vectors, vectors[1:]))
    if closed:
        pairs.append((vectors[-1], vectors[0]))
    product = 1.0 + 0.0j
    for left, right in pairs:
        overlap = np.vdot(left, right)
        if abs(overlap) <= 1e-14:
            raise ValueError("Geometric phase is undefined for orthogonal neighboring states.")
        product *= overlap / abs(overlap)
    return float(np.angle(product))


def one_body_correlation_matrix(
    state: Sequence[complex], n_modes: int
) -> np.ndarray:
    psi = _normalized_state(state)
    if psi.size != 1 << n_modes:
        raise ValueError("State dimension does not match n_modes.")
    # Public manuscript convention: Gamma[i,j] = <a_i^† a_j>.
    # The lower-level density helper stores D[i,j] = <a_j^† a_i>.
    return np.asarray(one_body_density_matrix(psi, n_modes).T, dtype=np.complex128)


def natural_occupation_spectrum(
    state: Sequence[complex], n_modes: int
) -> list[float]:
    """Eigenvalues of the one-body correlation matrix; fermionic occupations lie in [0,1]."""
    gamma = one_body_correlation_matrix(state, n_modes)
    if not np.allclose(gamma, gamma.conj().T, atol=1e-9):
        raise ValueError("One-body correlation matrix must be Hermitian.")
    values = np.linalg.eigvalsh(gamma)
    if np.min(values) < -1e-8 or np.max(values) > 1 + 1e-8:
        raise ArithmeticError("Natural occupation eigenvalues violate fermionic bounds [0,1].")
    return [float(np.clip(value, 0.0, 1.0)) for value in values]


def hermitian_spectral_invariants(matrix: Sequence[Sequence[complex]]) -> dict[str, object]:
    """Trace, determinant, Frobenius norm and spectrum under unitary similarity."""
    operator = np.asarray(matrix, dtype=np.complex128)
    if operator.ndim != 2 or operator.shape[0] != operator.shape[1]:
        raise ValueError("Spectral invariants require a square matrix.")
    if not np.allclose(operator, operator.conj().T, atol=1e-9):
        raise ValueError("Spectral invariants require a Hermitian operator.")
    eigenvalues = np.linalg.eigvalsh(operator)
    return {
        "dimension": int(operator.shape[0]),
        "trace": float(np.trace(operator).real),
        "determinant": float(np.linalg.det(operator).real),
        "frobenius_norm": float(np.linalg.norm(operator, ord="fro")),
        "eigenvalues": [float(value) for value in eigenvalues],
        "spectral_moments": {
            str(power): float(np.sum(eigenvalues ** power))
            for power in (1, 2, 3, 4)
        },
    }


def analyze_quantum_path(
    states: Sequence[Sequence[complex]], n_modes: int
) -> dict[str, object]:
    """Return projective path geometry, geometric phase and fermionic correlators."""
    if len(states) < 2:
        raise ValueError("A quantum path needs at least two state snapshots.")
    vectors = [_normalized_state(state) for state in states]
    if any(vector.size != 1 << n_modes for vector in vectors):
        raise ValueError("A path state dimension does not match n_modes.")
    distances = [
        fubini_study_distance(left, right)
        for left, right in zip(vectors, vectors[1:])
    ]
    return {
        "snapshot_count": len(vectors),
        "fubini_study_segment_distances": distances,
        "fubini_study_path_length": float(sum(distances)),
        "closed_path_berry_phase": pancharatnam_berry_phase(vectors, closed=True),
        "natural_occupation_spectra": [
            natural_occupation_spectrum(state, n_modes) for state in vectors
        ],
        "state_norms": [float(np.vdot(state, state).real) for state in vectors],
    }
