import unittest
import numpy as np

from qcol.fermionic_geometry import one_body_density_matrix
from qcol.laffita_many_body import (
    analyze_many_body_laffita,
    density_matrix_entanglement,
    fermionic_correlation_hierarchy,
    fermionic_reduced_density_matrix,
    partial_configuration_groups,
)


class LaffitaManyBodyTests(unittest.TestCase):
    def test_public_one_body_matrix_uses_gamma_ij_creation_then_annihilation_convention(self):
        state = np.zeros(4, dtype=complex)
        state[2] = 1 / np.sqrt(2)
        state[1] = 1j / np.sqrt(2)
        result = analyze_many_body_laffita(state, 2, correlation_max_order=1)
        gamma = np.asarray([
            [complex(value["real"], value["imag"]) for value in row]
            for row in result["one_body_correlation_matrix"]
        ])
        self.assertAlmostEqual(gamma[0, 1].real, 0.0)
        self.assertAlmostEqual(gamma[0, 1].imag, 0.5)
        self.assertAlmostEqual(gamma[1, 0].imag, -0.5)
        self.assertEqual(result["one_body_correlation_convention"], "Gamma[i,j]=<a_i^dagger a_j>")

    def test_first_order_hierarchy_matches_fermionic_one_body_density_convention(self):
        state = np.array([0, 0, 1, 0], dtype=complex)
        result = fermionic_correlation_hierarchy(state, 2, max_order=1)
        gamma = np.array([
            [complex(item["real"], item["imag"]) for item in row]
            for row in result["correlations"]["1"]["tensor"]
        ])
        # The legacy helper stores D[i,j]=<a_j^† a_i>; Γ[i,j]=<a_i^† a_j>.
        density = one_body_density_matrix(state, 2)
        np.testing.assert_allclose(gamma, density.T)

    def test_second_order_correlator_respects_fermionic_occupations(self):
        state = np.array([1, 0, 0, 1], dtype=complex) / np.sqrt(2)
        result = fermionic_correlation_hierarchy(state, 2, max_order=2)
        pair = result["correlations"]["2"]["tensor"][0][0]
        self.assertAlmostEqual(pair["real"], 0.5)
        self.assertAlmostEqual(pair["imag"], 0.0)

    def test_fermionic_reduced_density_matrix_and_entropy(self):
        state = np.array([1, 0, 0, 1], dtype=complex) / np.sqrt(2)
        rho = fermionic_reduced_density_matrix(state, 2, [0])
        np.testing.assert_allclose(rho, np.eye(2) / 2, atol=1e-10)
        metrics = density_matrix_entanglement(rho)
        self.assertAlmostEqual(metrics["purity"], 0.5)
        self.assertAlmostEqual(metrics["linear_entropy"], 0.5)
        self.assertAlmostEqual(metrics["entropy_bits"], 1.0)

    def test_product_state_has_zero_mode_cut_entanglement(self):
        state = np.array([0, 1, 0, 0], dtype=complex)
        rho = fermionic_reduced_density_matrix(state, 2, [0])
        metrics = density_matrix_entanglement(rho)
        self.assertAlmostEqual(metrics["linear_entropy"], 0.0)

    def test_mixed_density_matrix_supports_correlators_and_fermionic_partial_trace(self):
        rho = np.eye(4, dtype=complex) / 4
        hierarchy = fermionic_correlation_hierarchy(rho, 2, max_order=2)
        self.assertEqual(hierarchy["state_kind"], "mixed")
        gamma = np.array([
            [complex(item["real"], item["imag"]) for item in row]
            for row in hierarchy["correlations"]["1"]["tensor"]
        ])
        np.testing.assert_allclose(gamma, np.eye(2) * 0.5, atol=1e-10)
        reduced = fermionic_reduced_density_matrix(rho, 2, [0])
        np.testing.assert_allclose(reduced, np.eye(2) / 2, atol=1e-10)

    def test_mixed_state_entropy_is_not_mislabeled_as_entanglement(self):
        rho = np.eye(4, dtype=complex) / 4
        result = analyze_many_body_laffita(
            rho, 2, collective_sets=[{"id": "mode-zero", "modes": [0]}]
        )
        collective = result["collective_overlaps"][0]
        self.assertFalse(collective["entangled_across_declared_cut"])
        self.assertEqual(collective["chi_S"], 0)
        self.assertIsNone(collective["collective_position"])
        self.assertEqual(
            collective["entanglement"]["mixed_state_separability_diagnostic"]["status"],
            "ppt_separable_2x2",
        )
        self.assertEqual(
            collective["entanglement_criterion"],
            "PPT_after_CAR_signed_mode_reordering_and_local_parity_twirl:ppt_separable_2x2",
        )
        self.assertTrue(result["semantics"]["mixed_state_entanglement_requires_separability_criterion"])
        self.assertTrue(result["semantics"]["fermionic_parity_superselection_enforced"])
        self.assertEqual(result["global_state"]["state_kind"], "mixed")

    def test_mixed_npt_state_generates_a_criterion_backed_entanglement_relation(self):
        psi = np.zeros(16, dtype=complex)
        psi[0] = 1 / np.sqrt(2)
        psi[15] = 1 / np.sqrt(2)
        pure = np.outer(psi, psi.conj())
        rho = 0.8 * pure + 0.2 * np.eye(16, dtype=complex) / 16
        result = analyze_many_body_laffita(
            rho, 4, collective_sets=[{"id": "mixed-encoded-bell", "modes": [0, 1]}],
            parity_superselection=True,
        )
        group = result["collective_overlaps"][0]
        self.assertTrue(group["entangled_across_declared_cut"])
        self.assertEqual(
            group["entanglement"]["mixed_state_separability_diagnostic"]["status"],
            "npt_entangled",
        )
        self.assertEqual(len(result["entanglement_hyperedges"]), 1)
        self.assertEqual(result["entanglement_hyperedges"][0]["metadata"]["state_kind"], "mixed")

    def test_partial_configuration_groups_keep_complete_modes_distinct(self):
        labels = [
            {"n": 2, "l": 1, "ml": 0, "ms": "+1/2"},
            {"n": 2, "l": 1, "ml": 0, "ms": "-1/2"},
            {"n": 2, "l": 1, "ml": 1, "ms": "+1/2"},
        ]
        groups = partial_configuration_groups(labels, 3, ["n", "l", "ml"])
        shared = next(group for group in groups if group["partial_values"] == ["2", "1", "0"])
        self.assertEqual(shared["mode_indices"], [0, 1])
        self.assertEqual(shared["distinct_complete_modes"], 2)

    def test_overlapping_collective_sets_preserve_multiple_memberships(self):
        state = np.zeros(8, dtype=complex)
        state[0] = 1 / np.sqrt(2)
        state[7] = 1 / np.sqrt(2)
        nodes = [
            {"mode_index": i, "o1": float(i), "o2": 0.0,
             "amplitude": {"modulus": 1 / np.sqrt(2)}}
            for i in range(3)
        ]
        result = analyze_many_body_laffita(
            state, 3,
            collective_sets=[
                {"id": "ab", "modes": [0, 1]},
                {"id": "ac", "modes": [0, 2]},
                {"id": "all", "modes": [0, 1, 2]},
            ],
            mode_nodes=nodes,
            parity_superselection=False,
        )
        self.assertEqual(result["node_collective_memberships"]["0"], ["ab", "ac", "all"])
        self.assertTrue(result["collective_overlaps"][0]["overlapping_collective_sets"] == ["ac", "all"])
        self.assertTrue(result["collective_overlaps"][2]["genuine_multipartite_entanglement_candidate"])
        self.assertEqual(result["collective_overlaps"][2]["chi_S"], 1)
        self.assertAlmostEqual(result["collective_overlaps"][2]["collective_intensity"], 1.0)

    def test_partial_coincidence_does_not_merge_mode_identity(self):
        state = np.array([0, 0, 1, 0], dtype=complex)
        labels = [
            {"n": 1, "l": 0, "ml": 0, "ms": "+1/2"},
            {"n": 1, "l": 0, "ml": 0, "ms": "-1/2"},
        ]
        nodes = [
            {"mode_index": i, "o1": float(i), "o2": 2.0,
             "amplitude": {"modulus": 0.5}}
            for i in range(2)
        ]
        result = analyze_many_body_laffita(
            state, 2, mode_labels=labels, partial_keys=["n", "l", "ml"], mode_nodes=nodes
        )
        group = result["partial_configuration_groups"][0]
        self.assertEqual(group["mode_indices"], [0, 1])
        self.assertAlmostEqual(group["partial_occupation_expectation"], 1.0)
        self.assertAlmostEqual(group["coincident_position"]["z"], 1.0)
        self.assertAlmostEqual(group["coincident_position"]["x"], 0.5)
        self.assertTrue(result["semantics"]["partial_coincidence_is_not_mode_identity"])

    def test_local_parity_superselection_removes_inaccessible_single_mode_bell_coherence(self):
        state = np.zeros(4, dtype=complex)
        state[0] = 1 / np.sqrt(2)
        state[3] = 1 / np.sqrt(2)
        result = analyze_many_body_laffita(
            state, 2, collective_sets=[{"id": "bell", "modes": [0]}],
            parity_superselection=True,
        )
        group = result["collective_overlaps"][0]
        self.assertTrue(result["semantics"]["fermionic_parity_superselection_enforced"])
        self.assertAlmostEqual(group["entanglement"]["accessible_entanglement_entropy_bits"], 0.0)
        self.assertGreater(group["entanglement"]["entropy_bits"], 0.0)
        self.assertFalse(group["entangled_across_declared_cut"])

    def test_parity_fixed_encoded_entanglement_remains_accessible(self):
        state = np.zeros(16, dtype=complex)
        state[0] = 1 / np.sqrt(2)
        state[15] = 1 / np.sqrt(2)
        result = analyze_many_body_laffita(
            state, 4, collective_sets=[{"id": "encoded-bell", "modes": [0, 1]}],
            parity_superselection=True,
        )
        group = result["collective_overlaps"][0]
        self.assertTrue(group["entangled_across_declared_cut"])
        self.assertAlmostEqual(group["entanglement"]["accessible_entanglement_entropy_bits"], 1.0)
        self.assertGreater(group["collective_intensity"], 0.0)

    def test_invalid_global_state_inputs_are_rejected_before_analysis(self):
        with self.assertRaisesRegex(ValueError, "normalized"):
            analyze_many_body_laffita(np.zeros(4, dtype=complex), 2)
        nonfinite = np.array([1, 0, 0, 0], dtype=complex)
        nonfinite[1] = np.nan
        with self.assertRaisesRegex(ValueError, "finite"):
            analyze_many_body_laffita(nonfinite, 2)
        nonhermitian = np.eye(4, dtype=complex) / 4
        nonhermitian[0, 1] = 0.1j
        with self.assertRaisesRegex(ValueError, "Hermitian"):
            analyze_many_body_laffita(nonhermitian, 2)
        nonpositive = np.diag([1.1, -0.1, 0, 0]).astype(complex)
        with self.assertRaisesRegex(ValueError, "positive semidefinite"):
            analyze_many_body_laffita(nonpositive, 2)

    def test_collective_set_validation_rejects_duplicate_ids_and_invalid_modes(self):
        state = np.array([1, 0, 0, 0], dtype=complex)
        with self.assertRaisesRegex(ValueError, "unique"):
            analyze_many_body_laffita(
                state, 2,
                collective_sets=[
                    {"id": "same", "modes": [0]},
                    {"id": "same", "modes": [1]},
                ],
            )
        with self.assertRaisesRegex(ValueError, "distinct"):
            analyze_many_body_laffita(
                state, 2, collective_sets=[{"id": "duplicate-mode", "modes": [0, 0]}]
            )
        with self.assertRaisesRegex(ValueError, "outside"):
            analyze_many_body_laffita(
                state, 2, collective_sets=[{"id": "outside-register", "modes": [2]}]
            )

    def test_collective_scale_must_be_finite_and_positive(self):
        state = np.array([1, 0, 0, 0], dtype=complex)
        for invalid_scale in (0, -1, np.inf, np.nan):
            with self.subTest(scale=invalid_scale):
                with self.assertRaisesRegex(ValueError, "finite and positive"):
                    analyze_many_body_laffita(state, 2, collective_scale=invalid_scale)

    def test_eight_mode_randomized_stress_preserves_density_and_cut_invariants(self):
        rng = np.random.default_rng(20261213)
        n_modes = 8
        dimension = 1 << n_modes
        collective_sets = [
            {"id": "all-modes", "modes": list(range(n_modes))},
            {"id": "left-half", "modes": list(range(4))},
            {"id": "right-half", "modes": list(range(4, 8))},
            {"id": "overlap-a", "modes": [0, 1, 2, 3]},
            {"id": "overlap-b", "modes": [2, 3, 4, 5]},
            {"id": "overlap-c", "modes": [3, 4, 5, 6, 7]},
        ]
        for sample in range(6):
            state = rng.normal(size=dimension) + 1j * rng.normal(size=dimension)
            state /= np.linalg.norm(state)
            result = analyze_many_body_laffita(
                state, n_modes, collective_sets=collective_sets,
                correlation_max_order=2, parity_superselection=False,
            )
            gamma = np.asarray([
                [complex(item["real"], item["imag"]) for item in row]
                for row in result["one_body_correlation_matrix"]
            ])
            np.testing.assert_allclose(gamma, gamma.conj().T, atol=1e-9)
            reduced = fermionic_reduced_density_matrix(state, n_modes, [0, 2, 4, 6])
            self.assertAlmostEqual(float(np.trace(reduced).real), 1.0, places=8)
            self.assertGreaterEqual(float(np.linalg.eigvalsh(reduced).min()), -1e-8)
            self.assertTrue(np.all(np.isfinite(gamma)))
            self.assertGreaterEqual(float(np.min(np.linalg.eigvalsh(gamma))), -1e-8)
            self.assertLessEqual(float(np.max(np.linalg.eigvalsh(gamma))), 1 + 1e-8)
            self.assertEqual(len(result["collective_overlaps"]), len(collective_sets))
            all_modes = result["collective_overlaps"][0]
            self.assertEqual(
                all_modes["entanglement_criterion"],
                "minimum_normalized_linear_entropy_over_all_bipartitions",
            )
            self.assertIsNotNone(all_modes["collective_intensity"])
            for group in result["collective_overlaps"]:
                intensity = group["collective_intensity"]
                self.assertTrue(np.isfinite(intensity))
                self.assertGreaterEqual(intensity, 0.0)
                self.assertLessEqual(intensity, 1.0 + 1e-8)
            memberships = result["node_collective_memberships"]
            self.assertEqual(memberships["3"], ["all-modes", "left-half", "overlap-a", "overlap-b", "overlap-c"])

    def test_repeated_eight_mode_analysis_is_deterministic_and_does_not_mutate_input(self):
        rng = np.random.default_rng(2026121310)
        n_modes = 8
        state = rng.normal(size=1 << n_modes) + 1j * rng.normal(size=1 << n_modes)
        state /= np.linalg.norm(state)
        original = state.copy()
        collective_sets = [
            {"id": "all", "modes": list(range(n_modes))},
            {"id": "left", "modes": [0, 1, 2, 3]},
            {"id": "overlap", "modes": [2, 3, 4, 5]},
        ]
        results = [
            analyze_many_body_laffita(
                state, n_modes, collective_sets=collective_sets,
                correlation_max_order=2, parity_superselection=False,
            )
            for _ in range(3)
        ]
        np.testing.assert_array_equal(state, original)
        for result in results[1:]:
            self.assertEqual(
                result["one_body_correlation_matrix"],
                results[0]["one_body_correlation_matrix"],
            )
            self.assertEqual(
                [group["collective_intensity"] for group in result["collective_overlaps"]],
                [group["collective_intensity"] for group in results[0]["collective_overlaps"]],
            )
            self.assertEqual(
                result["node_collective_memberships"],
                results[0]["node_collective_memberships"],
            )

    def test_eight_seed_mixed_six_mode_soak_keeps_density_outputs_finite(self):
        rng = np.random.default_rng(2026121308)
        n_modes = 6
        dimension = 1 << n_modes
        cuts = [
            {"id": "mixed-left", "modes": [0, 1]},
            {"id": "mixed-middle", "modes": [1, 2, 3]},
            {"id": "mixed-right", "modes": [3, 4, 5]},
        ]
        for sample in range(8):
            with self.subTest(sample=sample):
                factor = rng.normal(size=(dimension, 8)) + 1j * rng.normal(size=(dimension, 8))
                rho = factor @ factor.conj().T
                rho /= np.trace(rho)
                result = analyze_many_body_laffita(
                    rho, n_modes, collective_sets=cuts,
                    correlation_max_order=2, parity_superselection=False,
                )
                self.assertAlmostEqual(result["global_state"]["trace"], 1.0, places=8)
                self.assertGreater(result["global_state"]["purity"], 0.0)
                self.assertLessEqual(result["global_state"]["purity"], 1.0 + 1e-8)
                gamma = np.asarray([
                    [complex(item["real"], item["imag"]) for item in row]
                    for row in result["one_body_correlation_matrix"]
                ])
                np.testing.assert_allclose(gamma, gamma.conj().T, atol=1e-9)
                self.assertTrue(np.all(np.isfinite(gamma)))
                self.assertEqual(len(result["collective_overlaps"]), len(cuts))
                for group in result["collective_overlaps"]:
                    self.assertIn(group["entangled_across_declared_cut"], (True, False, None))
                    if group["collective_intensity"] is not None:
                        self.assertGreaterEqual(float(group["collective_intensity"]), 0.0)

    def test_seeded_seven_mode_soak_and_reduced_state_physicality(self):
        rng = np.random.default_rng(2026121307)
        n_modes = 7
        dimension = 1 << n_modes
        cuts = [
            {"id": "cut-012", "modes": [0, 1, 2]},
            {"id": "cut-234", "modes": [2, 3, 4]},
            {"id": "cut-456", "modes": [4, 5, 6]},
            {"id": "cut-0123456", "modes": list(range(n_modes))},
        ]
        for sample in range(12):
            with self.subTest(sample=sample):
                state = rng.normal(size=dimension) + 1j * rng.normal(size=dimension)
                state /= np.linalg.norm(state)
                result = analyze_many_body_laffita(
                    state, n_modes, collective_sets=cuts,
                    correlation_max_order=2, parity_superselection=False,
                )
                gamma = np.asarray([
                    [complex(item["real"], item["imag"]) for item in row]
                    for row in result["one_body_correlation_matrix"]
                ])
                np.testing.assert_allclose(gamma, gamma.conj().T, atol=1e-9)
                occupations = np.linalg.eigvalsh(gamma)
                self.assertGreaterEqual(float(occupations.min()), -1e-8)
                self.assertLessEqual(float(occupations.max()), 1 + 1e-8)
                reduced = fermionic_reduced_density_matrix(state, n_modes, [0, 2, 4, 6])
                self.assertAlmostEqual(float(np.trace(reduced).real), 1.0, places=8)
                self.assertGreaterEqual(float(np.linalg.eigvalsh(reduced).min()), -1e-8)
                self.assertEqual(len(result["collective_overlaps"]), len(cuts))
                self.assertEqual(result["global_state"]["state_kind"], "pure")

    def test_random_mixed_six_mode_density_matrix_is_physical_after_analysis(self):
        rng = np.random.default_rng(8162026)
        n_modes = 6
        dimension = 1 << n_modes
        factor = rng.normal(size=(dimension, 12)) + 1j * rng.normal(size=(dimension, 12))
        rho = factor @ factor.conj().T
        rho /= np.trace(rho)
        result = analyze_many_body_laffita(
            rho, n_modes,
            collective_sets=[
                {"id": "mixed-a", "modes": [0, 1, 2]},
                {"id": "mixed-b", "modes": [2, 3, 4]},
                {"id": "mixed-all", "modes": list(range(n_modes))},
            ],
            correlation_max_order=2,
            parity_superselection=False,
        )
        self.assertEqual(result["global_state"]["state_kind"], "mixed")
        self.assertAlmostEqual(result["global_state"]["trace"], 1.0, places=8)
        self.assertTrue(np.isfinite(result["global_state"]["purity"]))
        self.assertEqual(len(result["collective_overlaps"]), 3)
        for group in result["collective_overlaps"]:
            self.assertIsNotNone(group["entanglement"])
            if group["collective_intensity"] is not None:
                self.assertTrue(np.isfinite(float(group["collective_intensity"])))

    def test_full_mode_set_uses_minimum_over_bipartitions(self):
        state = np.zeros(8, dtype=complex)
        state[0] = 1 / np.sqrt(2)
        state[7] = 1 / np.sqrt(2)
        result = analyze_many_body_laffita(
            state, 3, collective_sets=[{"id": "ghz", "modes": [0, 1, 2]}],
            parity_superselection=False,
        )
        group = result["collective_overlaps"][0]
        self.assertEqual(
            group["entanglement_criterion"],
            "minimum_normalized_linear_entropy_over_all_bipartitions",
        )
        self.assertTrue(group["genuine_multipartite_entanglement_candidate"])


if __name__ == "__main__":
    unittest.main()
