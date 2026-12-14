import unittest
import numpy as np

from qcol.laffita_open_systems import evolve_laffita_lindblad, fermionic_ladder_matrix


class LaffitaOpenSystemTests(unittest.TestCase):
    def test_fermionic_annihilation_jump_generates_exponential_decay(self):
        rho0 = np.array([[0, 0], [0, 1]], dtype=complex)
        frames = evolve_laffita_lindblad(
            rho0,
            np.zeros((2, 2), dtype=complex),
            1,
            [0.0, 1.0, 2.0],
            [{"type": "annihilate", "mode": 0, "rate": 0.7}],
        )
        for time, frame in zip([0.0, 1.0, 2.0], frames):
            expected = np.exp(-0.7 * time)
            self.assertAlmostEqual(frame["physical_invariants"]["particle_number_expectation"], expected, places=7)
            self.assertAlmostEqual(frame["physical_invariants"]["state_norm"], 1.0, places=9)
            self.assertGreaterEqual(frame["physical_invariants"]["purity"], 0.0)
            self.assertEqual(frame["state_kind"], "mixed")

    def test_open_evolution_builds_mode_geometry_when_observables_are_declared(self):
        rho0 = np.array([[0, 0], [0, 1]], dtype=complex)
        frames = evolve_laffita_lindblad(
            rho0,
            np.zeros((2, 2), dtype=complex),
            1,
            [0.0, 0.5],
            [{"type": "annihilate", "mode": 0, "rate": 1.0}],
            x_observable="momentum",
            y_observable="energy",
            mode_momenta=[-1.0],
        )
        self.assertEqual(len(frames[0]["nodes"]), 1)
        self.assertEqual(frames[0]["graph_type"], "mode")
        self.assertEqual(frames[1]["nodes"][0]["metadata"]["amplitude_kind"], "sqrt_mode_occupation")

    def test_lindblad_creation_and_annihilation_operators_obey_fermionic_matrix_rules(self):
        create = fermionic_ladder_matrix(1, 0, "create")
        annihilate = fermionic_ladder_matrix(1, 0, "annihilate")
        np.testing.assert_allclose(annihilate @ create + create @ annihilate, np.eye(2))
        np.testing.assert_allclose(create @ create, np.zeros((2, 2)))

    def test_negative_jump_rate_is_rejected(self):
        rho0 = np.array([[1, 0], [0, 0]], dtype=complex)
        with self.assertRaises(ValueError):
            evolve_laffita_lindblad(
                rho0, np.zeros((2, 2)), 1, [0.0, 1.0],
                [{"type": "annihilate", "mode": 0, "rate": -0.1}],
            )


if __name__ == "__main__":
    unittest.main()
