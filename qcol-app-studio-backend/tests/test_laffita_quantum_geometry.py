import unittest
import numpy as np

from qcol.laffita_quantum_geometry import (
    analyze_quantum_path,
    fubini_study_distance,
    fubini_study_line_element,
    hermitian_spectral_invariants,
    natural_occupation_spectrum,
    pancharatnam_berry_phase,
    pure_state_fidelity,
)


class LaffitaQuantumGeometryTests(unittest.TestCase):
    def test_fubini_study_distance_is_projective(self):
        psi = np.asarray([1, 0], dtype=complex)
        same_ray = np.exp(1j * 0.7) * psi
        orthogonal = np.asarray([0, 1], dtype=complex)
        self.assertAlmostEqual(pure_state_fidelity(psi, same_ray), 1.0)
        self.assertAlmostEqual(fubini_study_distance(psi, same_ray), 0.0)
        self.assertAlmostEqual(fubini_study_distance(psi, orthogonal), np.pi / 2)

    def test_fubini_study_metric_removes_global_phase_tangent(self):
        psi = np.asarray([1, 0], dtype=complex)
        self.assertAlmostEqual(fubini_study_line_element(psi, 1j * psi), 0.0)
        tangent = np.asarray([0, 1], dtype=complex)
        self.assertAlmostEqual(fubini_study_line_element(psi, tangent), 1.0)

    def test_natural_occupations_respect_fermionic_bounds(self):
        psi = np.asarray([0, 1, 1, 0], dtype=complex) / np.sqrt(2)
        spectrum = natural_occupation_spectrum(psi, 2)
        self.assertAlmostEqual(sum(spectrum), 1.0)
        self.assertTrue(all(0.0 <= value <= 1.0 for value in spectrum))

    def test_spectral_invariants_are_unitary_basis_invariant(self):
        H = np.asarray([[1, 1j], [-1j, 2]], dtype=complex)
        theta = 0.31
        U = np.asarray([
            [np.cos(theta), -np.sin(theta)],
            [np.sin(theta), np.cos(theta)],
        ], dtype=complex)
        transformed = U.conj().T @ H @ U
        left = hermitian_spectral_invariants(H)
        right = hermitian_spectral_invariants(transformed)
        self.assertTrue(np.allclose(left["eigenvalues"], right["eigenvalues"]))
        self.assertAlmostEqual(left["trace"], right["trace"])
        self.assertAlmostEqual(left["frobenius_norm"], right["frobenius_norm"])

    def test_geometric_phase_and_path_summary(self):
        states = [
            np.asarray([1, 0], dtype=complex),
            np.asarray([1, 1], dtype=complex) / np.sqrt(2),
            np.asarray([1, 1j], dtype=complex) / np.sqrt(2),
        ]
        phase = pancharatnam_berry_phase(states, closed=True)
        self.assertTrue(np.isfinite(phase))
        report = analyze_quantum_path(states, n_modes=1)
        self.assertEqual(report["snapshot_count"], 3)
        self.assertEqual(len(report["fubini_study_segment_distances"]), 2)
        self.assertEqual(len(report["natural_occupation_spectra"]), 3)

    def test_geometric_phase_rejects_orthogonal_neighbors(self):
        with self.assertRaises(ValueError):
            pancharatnam_berry_phase([[1, 0], [0, 1]], closed=False)


if __name__ == "__main__":
    unittest.main()
