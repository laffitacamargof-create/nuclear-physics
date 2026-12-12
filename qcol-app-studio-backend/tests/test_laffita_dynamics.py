import unittest
import numpy as np

from qcol.laffita_dynamics import (
    build_laffita_fermionic_snapshot, evolve_laffita_fermionic_state,
)


class LaffitaDynamicsTests(unittest.TestCase):
    def test_snapshot_uses_selected_observables_and_retains_complex_state(self):
        n = 2
        psi = np.zeros(4, dtype=complex)
        psi[1] = 1 / np.sqrt(2)
        psi[2] = 1j / np.sqrt(2)
        H = np.zeros((4, 4), dtype=complex)
        x = np.diag([0, 1, 2, 3]).astype(complex)
        y = np.diag([3, 2, 1, 0]).astype(complex)
        observables = {
            "x": {"matrix": x, "label": "Observable X", "unit": "u"},
            "y": {"matrix": y, "label": "Observable Y", "unit": "v"},
        }
        space, diagnostics = build_laffita_fermionic_snapshot(
            psi, H, n, x_observable="x", y_observable="y",
            observable_matrices=observables,
        )
        self.assertEqual(len(space.nodes), 4)
        self.assertAlmostEqual(sum(node.probability for node in space.nodes), 1.0)
        # In this bit convention, |10> occupies mode 0 and has basis index 2.
        self.assertEqual(space.node_index["10"].o1, 2.0)
        self.assertEqual(space.node_index["10"].o2, 1.0)
        self.assertAlmostEqual(space.node_index["10"].phase, np.pi / 2)
        self.assertAlmostEqual(diagnostics["physical_invariants"]["state_norm"], 1.0)

    def test_unitary_evolution_preserves_norm_and_energy(self):
        n = 1
        psi = np.asarray([1.0, 0.0], dtype=complex)
        H = np.asarray([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
        snapshots = evolve_laffita_fermionic_state(
            psi, H, n, [0.0, 0.2, 0.4],
            x_observable="basis_index", y_observable="energy",
        )
        self.assertEqual(len(snapshots), 3)
        self.assertNotIn("reconfiguration_from_previous", snapshots[0])
        self.assertIn("reconfiguration_from_previous", snapshots[1])
        self.assertIn("quantum_invariants", snapshots[0])
        self.assertIn("fubini_study_segment_distance", snapshots[1]["quantum_invariants"])
        for snapshot in snapshots:
            self.assertAlmostEqual(snapshot["physical_invariants"]["state_norm"], 1.0, places=9)
            self.assertAlmostEqual(snapshot["physical_invariants"]["energy_expectation"], 0.0, places=9)

    def test_mode_graph_keeps_vacuum_modes_at_origin_and_separate_semantics(self):
        from qcol.laffita_dynamics import build_laffita_mode_snapshot

        n = 3
        vacuum = np.zeros(1 << n, dtype=complex)
        vacuum[0] = 1.0
        H = np.zeros((1 << n, 1 << n), dtype=complex)
        space, diagnostics = build_laffita_mode_snapshot(
            vacuum, H, n,
            x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.0, 0.0, 1.0),
        )
        self.assertEqual(len(space.nodes), n)
        for node in space.nodes:
            self.assertEqual(node.position3d, (0.0, 0.0, 0.0))
            self.assertEqual(node.metadata["vertex_semantics"], "independent_fermionic_field_mode")
        self.assertAlmostEqual(diagnostics["physical_invariants"]["state_norm"], 1.0)

    def test_mode_graph_embeds_relative_coherence_phase_in_complex_amplitude(self):
        from qcol.laffita_dynamics import build_laffita_mode_snapshot
        psi = np.zeros(4, dtype=complex)
        psi[1] = 1 / np.sqrt(2)
        psi[2] = 1j / np.sqrt(2)
        H = np.zeros((4, 4), dtype=complex)
        space, _ = build_laffita_mode_snapshot(
            psi, H, 2,
            x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.0, 1.0),
        )
        phased = [
            node for node in space.nodes
            if node.metadata.get("relative_phase") is not None
            and abs(node.amplitude) > 1e-10
        ]
        self.assertTrue(phased)
        for node in phased:
            self.assertAlmostEqual(node.phase, node.metadata["relative_phase"])
            self.assertAlmostEqual(node.probability, node.metadata["occupation_probability"])

    def test_single_particle_basis_amplitudes_define_mode_height_and_relative_phase(self):
        from qcol.laffita_dynamics import build_laffita_mode_snapshot

        psi = np.zeros(4, dtype=complex)
        psi[1] = 1 / np.sqrt(2)
        psi[2] = 1j / np.sqrt(2)
        H = np.zeros((4, 4), dtype=complex)
        space, _ = build_laffita_mode_snapshot(
            psi, H, 2,
            x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.0, 1.0),
        )
        self.assertEqual(len(space.nodes), 2)
        serialized_nodes = space.to_dict()["nodes"]
        self.assertTrue(all("o1" in node and "o2" in node for node in serialized_nodes))
        for node in space.nodes:
            self.assertAlmostEqual(node.position3d[2], 1 / np.sqrt(2))
            self.assertAlmostEqual(node.probability, 0.5)
            self.assertTrue(node.metadata["amplitude_phase_known"])
        relative = sorted(node.metadata["relative_phase"] for node in space.nodes)
        self.assertAlmostEqual(abs(relative[0] - relative[1]), np.pi / 2)

    def test_incoherent_mixed_mode_does_not_claim_a_complex_amplitude_phase(self):
        from qcol.laffita_dynamics import build_laffita_mode_snapshot

        rho = np.diag([0.0, 0.5, 0.5, 0.0]).astype(complex)
        H = np.zeros((4, 4), dtype=complex)
        space, _ = build_laffita_mode_snapshot(
            rho, H, 2,
            x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.0, 1.0),
        )
        unknown = [node for node in space.nodes if not node.metadata["amplitude_phase_known"]]
        self.assertTrue(unknown)
        for node in unknown:
            self.assertEqual(node.metadata["amplitude_phase_gauge"], "undetermined_from_available_coherence")

    def test_non_hermitian_hamiltonian_is_rejected(self):
        with self.assertRaises(ValueError):
            evolve_laffita_fermionic_state(
                [1, 0], [[0, 1], [0, 0]], 1, [0, 1],
                x_observable="basis_index", y_observable="energy",
            )


if __name__ == "__main__":
    unittest.main()
