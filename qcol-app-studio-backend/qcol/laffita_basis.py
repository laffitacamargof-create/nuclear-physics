"""Fermionic change-of-basis maps for the Espacio de Laffita.

Convention: columns of U are the new one-particle basis vectors expressed in
the old basis. Therefore coefficient vectors transform as c_new = U† c_old,
and operators as O_new = U† O_old U. The induced Fock map is the direct sum
of exterior powers Λ^M(U†), one for each particle-number sector.
"""
from __future__ import annotations

from itertools import combinations
from math import comb
from typing import Sequence

import numpy as np


def _validate_unitary(matrix: Sequence[Sequence[complex]], n_modes: int) -> np.ndarray:
    U = np.asarray(matrix, dtype=np.complex128)
    if U.shape != (n_modes, n_modes):
        raise ValueError("The one-particle basis transform must be an n_modes × n_modes matrix.")
    if not np.all(np.isfinite(U.real)) or not np.all(np.isfinite(U.imag)):
        raise ValueError("Basis-transform entries must be finite.")
    if not np.allclose(U.conj().T @ U, np.eye(n_modes), atol=1e-9):
        raise ValueError("The one-particle basis transformation must be unitary.")
    return U


def sector_basis(n_modes: int, particle_number: int) -> tuple[tuple[int, ...], ...]:
    if n_modes < 0 or particle_number < 0 or particle_number > n_modes:
        raise ValueError("Invalid fermionic sector.")
    return tuple(combinations(range(n_modes), particle_number))


def _occupation_index(occupied_modes: tuple[int, ...], n_modes: int) -> int:
    # The occupation-string convention uses mode 0 as the leftmost/MSB bit.
    return sum(1 << (n_modes - 1 - mode) for mode in occupied_modes)


def exterior_power_matrix(
    matrix: Sequence[Sequence[complex]],
    particle_number: int,
) -> np.ndarray:
    """Return Λ^M(matrix), ordered by lexicographic occupied-mode tuples."""
    source = np.asarray(matrix, dtype=np.complex128)
    if source.ndim != 2 or source.shape[0] != source.shape[1]:
        raise ValueError("Exterior powers require a square matrix.")
    n_modes = source.shape[0]
    basis = sector_basis(n_modes, particle_number)
    dimension = comb(n_modes, particle_number)
    result = np.zeros((dimension, dimension), dtype=np.complex128)
    if particle_number == 0:
        result[0, 0] = 1.0
        return result
    for row, target_modes in enumerate(basis):
        for column, source_modes in enumerate(basis):
            result[row, column] = np.linalg.det(
                source[np.ix_(target_modes, source_modes)]
            )
    return result


def fock_basis_transform(
    one_particle_basis_matrix: Sequence[Sequence[complex]],
) -> np.ndarray:
    """Construct Γ(U)=⊕_M Λ^M(U), in computational occupation-index order."""
    U = np.asarray(one_particle_basis_matrix, dtype=np.complex128)
    if U.ndim != 2 or U.shape[0] != U.shape[1]:
        raise ValueError("The one-particle basis matrix must be square.")
    n_modes = U.shape[0]
    full = np.zeros((1 << n_modes, 1 << n_modes), dtype=np.complex128)
    for particle_number in range(n_modes + 1):
        basis = sector_basis(n_modes, particle_number)
        block = exterior_power_matrix(U, particle_number)
        indices = [_occupation_index(item, n_modes) for item in basis]
        full[np.ix_(indices, indices)] = block
    return full


def fourier_basis_matrix(n_modes: int) -> np.ndarray:
    """Discrete Fourier unitary: momentum basis columns in the position basis."""
    if n_modes < 1:
        raise ValueError("A Fourier basis requires at least one mode.")
    indices = np.arange(n_modes, dtype=float)
    return np.exp(2j * np.pi * np.outer(indices, indices) / n_modes) / np.sqrt(n_modes)


def energy_eigenbasis_matrix(
    one_body_hamiltonian: Sequence[Sequence[complex]],
) -> tuple[np.ndarray, np.ndarray]:
    """Return sorted one-body energies and eigenvectors as columns of U."""
    H = np.asarray(one_body_hamiltonian, dtype=np.complex128)
    if H.ndim != 2 or H.shape[0] != H.shape[1]:
        raise ValueError("One-body Hamiltonian must be square.")
    if not np.allclose(H, H.conj().T, atol=1e-9):
        raise ValueError("Energy eigenbasis requires a Hermitian one-body Hamiltonian.")
    energies, U = np.linalg.eigh(H)
    return energies, U


def transform_fock_state_basis(
    statevector: Sequence[complex],
    one_particle_basis_matrix: Sequence[Sequence[complex]],
    n_modes: int,
) -> np.ndarray:
    """Express a Fock state in the new basis: Γ(U)† |ψ_old>."""
    psi = np.asarray(statevector, dtype=np.complex128).reshape(-1)
    if psi.size != 1 << n_modes:
        raise ValueError("Statevector dimension does not match n_modes.")
    U = _validate_unitary(one_particle_basis_matrix, n_modes)
    fock_U = fock_basis_transform(U)
    transformed = fock_U.conj().T @ psi
    if not np.allclose(np.vdot(transformed, transformed), np.vdot(psi, psi), atol=1e-9):
        raise ArithmeticError("Fock-space basis transformation failed to preserve the norm.")
    return transformed


def transform_fock_operator_basis(
    operator: Sequence[Sequence[complex]],
    one_particle_basis_matrix: Sequence[Sequence[complex]],
    n_modes: int,
) -> np.ndarray:
    """Transform a full Fock-space operator as Γ(U)† O Γ(U)."""
    O = np.asarray(operator, dtype=np.complex128)
    if O.shape != (1 << n_modes, 1 << n_modes):
        raise ValueError("Fock operator dimension does not match n_modes.")
    U = _validate_unitary(one_particle_basis_matrix, n_modes)
    fock_U = fock_basis_transform(U)
    return fock_U.conj().T @ O @ fock_U


def transform_one_body_operator_basis(
    operator: Sequence[Sequence[complex]],
    one_particle_basis_matrix: Sequence[Sequence[complex]],
) -> np.ndarray:
    """Transform a one-body operator matrix as U† O U."""
    O = np.asarray(operator, dtype=np.complex128)
    if O.shape[0] != O.shape[1]:
        raise ValueError("One-body operator must be square.")
    U = _validate_unitary(one_particle_basis_matrix, O.shape[0])
    return U.conj().T @ O @ U
