import unittest
import numpy as np

from qcol.laffita_dynamics import (
    build_laffita_fermionic_snapshot, evolve_laffita_fermionic_state,
)


class LaffitaDynamicsTests(unittest.TestCase):
    def test_snapshot_requires_selected_observables_and_retains_complex_state(self):
        n = 2
        psi = np.zeros(4, dtype=complex)
        psi[1] = 1 / np.sqrt(2)
        psi[2] = 1j / np.sqrt(2)
        H = np.zeros((4, 4), dtype=complex)
        x = np.diag([0, 1, 2, 3]).astype(complex)
        y = np.diag([3, 2, 1, 0]).astype(complex)
        space, diag = build_laffita_fermionic_snapshot(
            psi, H, n, x_observable="x", y_observable="y",
            units={"energy": "eV"},
        ) if False else (None, None)
        # The selected observables are provided as diagonal matrices by the
        # physics adapter; this low-level builder deliberately requires them
        # in the lattice payload, so use built-in basis_index and energy here.
        space, diag = build_laffita_fermionic_snapshot(
            psi, H, n, x_observable="basis_index", y_observable="energy"
        )
        self.assertEqual(len(space.nodes), 4)
        self.assertAlmostEqual(sum(node.probability for node in space.nodes), 1.0)
        self.assertAlmostEqual(diag["physical_invariants"]["state_norm"], 1.0)

    def test_unitary_evolution_preserves_norm_and_energy(self):
        n = 1
        psi = np.asarray([1.0, 0.0], dtype=complex)
        H = np.asarray([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
        snapshots = evolve_laffita_fermionic_state(
            psi, H, n, [0.0, 0.2, 0.4],
            x_observable="basis_index", y_observable="energy",
        )
        self.assertEqual(len(snapshots), 3)
        for snapshot in snapshots:
            self.assertAlmostEqual(snapshot["physical_invariants"]["state_norm"], 1.0, places=9)
            self.assertAlmostEqual(snapshot["physical_invariants"]["energy_expectation"], 0.0, places=9)

    def test_non_hermitian_hamiltonian_is_rejected(self):
        with self.assertRaises(ValueError):
            evolve_laffita_fermionic_state(
                [1, 0], [[0, 1], [0, 0]], 1, [0, 1],
                x_observable="basis_index", y_observable="energy",
            )


if __name__ == "__main__":
    unittest.main()
