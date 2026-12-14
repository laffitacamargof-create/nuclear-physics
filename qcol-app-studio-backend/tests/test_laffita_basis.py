import unittest
import numpy as np

from qcol.laffita_quantum_geometry import fubini_study_distance
from qcol.laffita_basis import (
    energy_eigenbasis_matrix,
    fourier_basis_matrix,
    exterior_power_matrix,
    fock_basis_transform,
    transform_fock_operator_basis,
    transform_fock_state_basis,
    transform_one_body_operator_basis,
)


class LaffitaBasisTransformationTests(unittest.TestCase):
    def test_fock_lift_is_unitary(self):
        theta = 0.37
        U = np.asarray([
            [np.cos(theta), -np.sin(theta)],
            [np.sin(theta), np.cos(theta)],
        ], dtype=complex)
        lifted = fock_basis_transform(U)
        self.assertTrue(np.allclose(lifted.conj().T @ lifted, np.eye(4), atol=1e-10))

    def test_vacuum_is_invariant_under_basis_change(self):
        U = np.asarray([[0, 1], [1, 0]], dtype=complex)
        vacuum = np.asarray([1, 0, 0, 0], dtype=complex)
        transformed = transform_fock_state_basis(vacuum, U, 2)
        self.assertTrue(np.allclose(transformed, vacuum))

    def test_one_particle_sector_matches_U_dagger(self):
        U = np.asarray([[0, 1], [1, 0]], dtype=complex)
        psi = np.asarray([0, 1, 0, 0], dtype=complex)
        transformed = transform_fock_state_basis(psi, U, 2)
        self.assertAlmostEqual(np.linalg.norm(transformed), 1.0)
        self.assertTrue(np.allclose(transformed, [0, 0, 1, 0]))

    def test_sector_exterior_power_dimension(self):
        U = np.eye(4, dtype=complex)
        block = exterior_power_matrix(U, 2)
        self.assertEqual(block.shape, (6, 6))
        self.assertTrue(np.allclose(block, np.eye(6)))

    def test_operator_expectation_is_basis_invariant(self):
        U = np.asarray([[0, 1], [1, 0]], dtype=complex)
        psi = np.asarray([0, 1, 0, 0], dtype=complex)
        H = np.diag([0, 1, 2, 3]).astype(complex)
        psi_new = transform_fock_state_basis(psi, U, 2)
        H_new = transform_fock_operator_basis(H, U, 2)
        old_value = np.vdot(psi, H @ psi)
        new_value = np.vdot(psi_new, H_new @ psi_new)
        self.assertAlmostEqual(old_value.real, new_value.real)

    def test_one_body_operator_uses_declared_basis_convention(self):
        U = np.asarray([[0, 1], [1, 0]], dtype=complex)
        O = np.diag([1, 2]).astype(complex)
        transformed = transform_one_body_operator_basis(O, U)
        self.assertTrue(np.allclose(transformed, np.diag([2, 1])))

    def test_fubini_study_distance_is_invariant_under_common_basis_change(self):
        U = np.asarray([[0, 1], [1, 0]], dtype=complex)
        psi = np.asarray([0, 1, 0, 0], dtype=complex)
        phi = np.asarray([0, 0, 1, 0], dtype=complex)
        psi_new = transform_fock_state_basis(psi, U, 2)
        phi_new = transform_fock_state_basis(phi, U, 2)
        self.assertAlmostEqual(
            fubini_study_distance(psi, phi),
            fubini_study_distance(psi_new, phi_new),
        )

    def test_fourier_basis_is_unitary(self):
        U = fourier_basis_matrix(4)
        self.assertTrue(np.allclose(U.conj().T @ U, np.eye(4), atol=1e-10))

    def test_energy_eigenbasis_diagonalizes_one_body_hamiltonian(self):
        H = np.asarray([[1, 1j], [-1j, 2]], dtype=complex)
        energies, U = energy_eigenbasis_matrix(H)
        self.assertTrue(np.allclose(U.conj().T @ H @ U, np.diag(energies), atol=1e-10))
        self.assertTrue(np.allclose(U.conj().T @ U, np.eye(2), atol=1e-10))

    def test_non_unitary_transform_is_rejected(self):
        with self.assertRaises(ValueError):
            transform_fock_state_basis([1, 0, 0, 0], [[1, 1], [0, 1]], 2)


if __name__ == "__main__":
    unittest.main()
