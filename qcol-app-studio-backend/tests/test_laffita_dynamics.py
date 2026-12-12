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

    def test_mode_graph_keeps_occupation_height_real_and_coherence_phase_separate(self):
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
        for node in space.nodes:
            self.assertAlmostEqual(node.amplitude.real, 1 / np.sqrt(2))
            self.assertAlmostEqual(node.amplitude.imag, 0.0)
            self.assertAlmostEqual(node.position3d[2] ** 2, node.metadata["occupation_probability"])
            self.assertFalse(node.metadata["amplitude_phase_known"])
            self.assertEqual(
                node.metadata["amplitude_phase_semantics"],
                "the node amplitude coordinate is real and nonnegative; relative phases are stored only in the one-body coherence matrix",
            )
        phases = [node.metadata["relative_phase"] for node in space.nodes]
        self.assertTrue(all(value is not None for value in phases))
        self.assertAlmostEqual(abs(phases[0] - phases[1]), np.pi / 2)

    def test_single_particle_sector_mode_height_matches_basis_amplitude_modulus(self):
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
            self.assertFalse(node.metadata["amplitude_phase_known"])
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
            self.assertEqual(node.metadata["amplitude_phase_gauge"], "not_applicable_to_nonnegative_occupation_coordinate")

    def test_four_mode_full_occupancy_ring_reference_case(self):
        from qcol.laffita_dynamics import build_laffita_mode_snapshot
        from qcol.laffita_topology import topology_invariants
        n_modes = 4
        state = np.zeros(1 << n_modes, dtype=complex)
        state[(1 << n_modes) - 1] = 1.0
        structural_ring = [
            {"source_mode": 0, "target_mode": 1},
            {"source_mode": 1, "target_mode": 2},
            {"source_mode": 2, "target_mode": 3},
            {"source_mode": 3, "target_mode": 0},
        ]
        space, diagnostics = build_laffita_mode_snapshot(
            state, np.zeros((1 << n_modes, 1 << n_modes), dtype=complex),
            n_modes, x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.5, -0.5, 0.5, 1.5),
            structural_edges=structural_ring,
        )
        self.assertEqual(len(space.nodes), 4)
        self.assertTrue(all(abs(node.amplitude) == 1.0 for node in space.nodes))
        self.assertTrue(all(not edge.active for edge in space.couplings))
        self.assertEqual(len(space.polygons), 1)
        topology = topology_invariants(space)
        self.assertEqual(topology["cycle_rank_beta_1"], 1)
        self.assertEqual(topology["active_edge_count"], 0)
        self.assertEqual(topology["inactive_structural_edge_count"], 4)

        broken_space, _ = build_laffita_mode_snapshot(
            state, np.zeros((1 << n_modes, 1 << n_modes), dtype=complex),
            n_modes, x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.5, -0.5, 0.5, 1.5),
            structural_edges=structural_ring[:-1],
        )
        self.assertEqual(topology_invariants(broken_space)["cycle_rank_beta_1"], 0)

    def test_structural_edges_persist_across_mode_evolution_when_inactive(self):
        from qcol.laffita_dynamics import evolve_laffita_mode_state
        psi = np.zeros(4, dtype=complex)
        psi[2] = 1.0
        frames = evolve_laffita_mode_state(
            psi, np.zeros((4, 4), dtype=complex), 2, [0.0, 0.5, 1.0],
            x_observable="momentum", y_observable="energy",
            mode_momenta=(-1.0, 1.0),
            structural_edges=[{
                "source_mode": 0, "target_mode": 1,
                "directed": True, "label": "allowed transfer",
            }],
        )
        self.assertEqual(len(frames), 3)
        for frame in frames:
            self.assertEqual(len(frame["couplings"]), 1)
            self.assertTrue(frame["couplings"][0]["structural"])
            self.assertFalse(frame["couplings"][0]["active"])
            self.assertTrue(frame["couplings"][0]["directed"])

    def test_non_hermitian_hamiltonian_is_rejected(self):
        with self.assertRaises(ValueError):
            evolve_laffita_fermionic_state(
                [1, 0], [[0, 1], [0, 0]], 1, [0, 1],
                x_observable="basis_index", y_observable="energy",
            )


if __name__ == "__main__":
    unittest.main()
