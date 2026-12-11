import unittest
import numpy as np

from qcol.laffita_dynamics import evolve_laffita_time_dependent_state


class LaffitaTimeDependentDynamicsTests(unittest.TestCase):
    def test_midpoint_propagator_preserves_norm_and_records_snapshots(self):
        psi0 = np.asarray([1.0, 0.0], dtype=complex)
        sigma_x = np.asarray([[0.0, 1.0], [1.0, 0.0]], dtype=complex)

        def hamiltonian_at(time):
            return time * sigma_x

        frames = evolve_laffita_time_dependent_state(
            psi0, hamiltonian_at, 1, [0.0, 0.1, 0.2, 0.3],
            x_observable="basis_index", y_observable="energy",
        )
        self.assertEqual(len(frames), 4)
        self.assertEqual(frames[-1]["propagator"], "midpoint_exponential")
        self.assertTrue(frames[-1]["hamiltonian_time_dependent"])
        for frame in frames:
            self.assertAlmostEqual(frame["physical_invariants"]["state_norm"], 1.0, places=9)
            self.assertAlmostEqual(
                frame["physical_invariants"]["configuration_probability_sum"], 1.0, places=9
            )

    def test_rejects_non_monotonic_time_grid(self):
        with self.assertRaises(ValueError):
            evolve_laffita_time_dependent_state(
                [1, 0], lambda _t: np.zeros((2, 2)), 1, [0.0, 1.0, 0.5],
                x_observable="basis_index", y_observable="energy",
            )

    def test_rejects_non_hermitian_sampled_hamiltonian(self):
        with self.assertRaises(ValueError):
            evolve_laffita_time_dependent_state(
                [1, 0], lambda _t: np.asarray([[0, 1], [0, 0]]), 1, [0.0],
                x_observable="basis_index", y_observable="energy",
            )


if __name__ == "__main__":
    unittest.main()
