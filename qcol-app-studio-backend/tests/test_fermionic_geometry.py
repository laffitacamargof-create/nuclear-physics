import unittest

import numpy as np

from qcol.fermionic_geometry import (
    apply_fermionic_operator_sequence,
    build_fermionic_mode_geometry,
    build_fermionic_occupation_lattice,
    expand_operator_request,
    one_body_density_matrix,
)


def fock_index(occupied, n_modes):
    return sum(1 << (n_modes - 1 - i) for i in occupied)


class FermionicOperatorActionTests(unittest.TestCase):
    def test_creation_and_annihilation_obey_pauli_and_normalize(self):
        vacuum = np.zeros(4, dtype=complex)
        vacuum[0] = 1.0
        created, norm = apply_fermionic_operator_sequence(
            vacuum, 2, expand_operator_request({"type": "create", "mode": 0}, 2)
        )
        self.assertAlmostEqual(norm, 1.0)
        self.assertAlmostEqual(abs(created[fock_index((0,), 2)]), 1.0)
        restored, norm = apply_fermionic_operator_sequence(
            created, 2, expand_operator_request({"type": "annihilate", "mode": 0}, 2)
        )
        self.assertAlmostEqual(norm, 1.0)
        self.assertAlmostEqual(abs(restored[0]), 1.0)
        with self.assertRaisesRegex(ValueError, "annihilates this state"):
            apply_fermionic_operator_sequence(
                created, 2, expand_operator_request({"type": "create", "mode": 0}, 2)
            )

    def test_pair_creation_and_annihilation_keep_canonical_fermion_signs(self):
        vacuum = np.zeros(4, dtype=complex)
        vacuum[0] = 1.0
        created, _ = apply_fermionic_operator_sequence(
            vacuum, 2, expand_operator_request(
                {"type": "pair_create", "first_mode": 0, "second_mode": 1}, 2
            )
        )
        self.assertAlmostEqual(created[fock_index((0, 1), 2)], 1.0)
        restored, _ = apply_fermionic_operator_sequence(
            created, 2, expand_operator_request(
                {"type": "pair_annihilate", "first_mode": 0, "second_mode": 1}, 2
            )
        )
        self.assertAlmostEqual(restored[0], 1.0)

    def test_mode_transfer_is_number_conserving(self):
        state = np.zeros(4, dtype=complex)
        state[fock_index((0,), 2)] = 1.0
        moved, _ = apply_fermionic_operator_sequence(
            state, 2, expand_operator_request(
                {"type": "transfer", "source_mode": 0, "target_mode": 1}, 2
            )
        )
        self.assertAlmostEqual(abs(moved[fock_index((1,), 2)]), 1.0)
        self.assertAlmostEqual(np.vdot(moved, moved).real, 1.0)

    def test_annihilation_creation_order_has_the_canonical_minus_sign(self):
        state = np.zeros(4, dtype=complex)
        state[fock_index((0,), 2)] = 1.0
        transformed, _ = apply_fermionic_operator_sequence(
            state, 2, expand_operator_request(
                {"type": "annihilate_create", "first_mode": 0, "second_mode": 1}, 2
            )
        )
        self.assertAlmostEqual(transformed[fock_index((1,), 2)], -1.0)


class FermionicOccupationLatticeTests(unittest.TestCase):
    def test_vertices_carry_full_complex_fock_amplitudes_not_mode_occupations(self):
        state = np.zeros(4, dtype=complex)
        state[fock_index((0,), 2)] = 1 / np.sqrt(2)
        state[fock_index((1,), 2)] = 1j / np.sqrt(2)
        hamiltonian = np.zeros((4, 4), dtype=complex)
        hamiltonian[1, 2] = 0.3 + 0.2j
        hamiltonian[2, 1] = 0.3 - 0.2j
        lattice = build_fermionic_occupation_lattice(state, hamiltonian, 2)
        self.assertEqual(lattice["vertex_semantics"], "complete_fermionic_fock_configurations")
        self.assertEqual(len(lattice["nodes"]), 4)
        self.assertEqual({node["bitstring"] for node in lattice["nodes"]}, {"00", "10", "01", "11"})
        self.assertEqual(lattice["active_particle_sectors"], [1])
        first = next(node for node in lattice["nodes"] if node["bitstring"] == "10")
        second = next(node for node in lattice["nodes"] if node["bitstring"] == "01")
        self.assertAlmostEqual(first["amplitude"]["real"], 1 / np.sqrt(2))
        self.assertAlmostEqual(second["amplitude"]["imag"], 1 / np.sqrt(2))
        self.assertAlmostEqual(first["probability"], 0.5)
        self.assertAlmostEqual(lattice["physical_invariants"]["configuration_probability_sum"], 1.0)
        self.assertAlmostEqual(lattice["physical_invariants"]["fermion_parity_expectation"], -1.0)
        self.assertEqual(len(lattice["couplings"]), 1)

    def test_relative_configuration_phases_ignore_global_state_phase(self):
        state = np.zeros(4, dtype=complex)
        state[fock_index((0,), 2)] = 1 / np.sqrt(2)
        state[fock_index((1,), 2)] = 1j / np.sqrt(2)
        hamiltonian = np.zeros((4, 4), dtype=complex)
        first = build_fermionic_occupation_lattice(state, hamiltonian, 2)
        shifted = build_fermionic_occupation_lattice(state * np.exp(1j * 0.73), hamiltonian, 2)
        phases_a = [node["relative_phase"] for node in first["nodes"] if node["relative_phase"] is not None]
        phases_b = [node["relative_phase"] for node in shifted["nodes"] if node["relative_phase"] is not None]
        np.testing.assert_allclose(phases_a, phases_b, atol=1e-10)
        self.assertAlmostEqual(phases_a[0], 0.0)
        self.assertAlmostEqual(phases_a[1], np.pi / 2)

    def test_vacuum_is_the_zero_particle_vertex_in_the_full_fock_lattice(self):
        state = np.zeros(4, dtype=complex)
        state[0] = 1.0
        lattice = build_fermionic_occupation_lattice(state, np.zeros((4, 4)), 2)
        self.assertEqual(len(lattice["nodes"]), 4)
        vacuum = next(node for node in lattice["nodes"] if node["bitstring"] == "00")
        self.assertAlmostEqual(abs(complex(
            vacuum["amplitude"]["real"],
            vacuum["amplitude"]["imag"]
        )), 1.0)
        self.assertEqual(vacuum["occupation"], [])
        self.assertEqual(sum(node["probability"] for node in lattice["nodes"]), 1.0)
        self.assertEqual(lattice["active_particle_sectors"], [0])
        self.assertAlmostEqual(lattice["physical_invariants"]["fermion_parity_expectation"], 1.0)

    def test_occupation_lattice_builds_polygon_from_hamiltonian_transition_edges(self):
        n_modes = 3
        state = np.zeros(1 << n_modes, dtype=complex)
        for occupied in ((0,), (1,), (2,)):
            state[fock_index(occupied, n_modes)] = 1 / np.sqrt(3)
        hamiltonian = np.zeros((1 << n_modes, 1 << n_modes), dtype=complex)
        indices = [fock_index((mode,), n_modes) for mode in range(n_modes)]
        hopping = ((0, 1, 0.2), (1, 2, 0.3), (0, 2, 0.4))
        for left, right, value in hopping:
            hamiltonian[indices[left], indices[right]] = value
            hamiltonian[indices[right], indices[left]] = value
        lattice = build_fermionic_occupation_lattice(state, hamiltonian, n_modes)
        self.assertEqual(len(lattice["nodes"]), 8)
        self.assertEqual(len(lattice["couplings"]), 3)
        self.assertEqual(len(lattice["cycles"]), 1)
        self.assertEqual(len(lattice["cycles"][0]["vertices"]), 3)

    def test_lattice_warns_that_noncommuting_observables_are_not_a_joint_distribution(self):
        state = np.zeros(4, dtype=complex)
        state[fock_index((0,), 2)] = 1.0
        x = np.diag([0, 1, 2, 3]).astype(complex)
        y = np.zeros((4, 4), dtype=complex)
        y[1, 2] = y[2, 1] = 1.0
        lattice = build_fermionic_occupation_lattice(
            state, np.zeros((4, 4)), 2,
            observable_matrices={
                "position": {"matrix": x, "label": "Posición", "unit": "m"},
                "momentum": {"matrix": y, "label": "Momento", "unit": "kg m/s"},
            },
        )
        self.assertIn("no joint probability", lattice["geometry_warning"])


class FermionicModeGeometryTests(unittest.TestCase):
    def test_vacuum_places_every_abstract_mode_at_origin(self):
        n = 3
        psi = np.zeros(1 << n, dtype=complex)
        psi[0] = 1.0
        h = np.zeros((1 << n, 1 << n), dtype=complex)
        geometry = build_fermionic_mode_geometry(psi, h, n)
        rep = geometry["representations"][0]
        self.assertEqual(geometry["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(rep["nodes"]), n)
        for node in rep["nodes"]:
            self.assertEqual(node["occupation_probability"], 0.0)
            self.assertEqual(node["amplitude"]["real"], 0.0)
            self.assertEqual(node["observables"]["energy"], 0.0)

    def test_one_particle_superposition_has_mode_amplitudes_and_coherence(self):
        n = 3
        psi = np.zeros(1 << n, dtype=complex)
        psi[fock_index((0,), n)] = 1 / np.sqrt(2)
        psi[fock_index((2,), n)] = 1j / np.sqrt(2)
        density = one_body_density_matrix(psi, n)
        self.assertAlmostEqual(density[0, 0].real, 0.5)
        self.assertAlmostEqual(density[2, 2].real, 0.5)
        self.assertGreater(abs(density[0, 2]), 0.49)
        h = np.zeros((1 << n, 1 << n), dtype=complex)
        geometry = build_fermionic_mode_geometry(
            psi, h, n, mode_momenta=(-1.0, 0.0, 1.0),
        )
        rep = geometry["representations"][0]
        active = [node for node in rep["nodes"] if node["occupation_probability"] > 1e-9]
        self.assertEqual(len(active), 2)
        self.assertEqual(active[0]["superposition_group"], active[1]["superposition_group"])
        self.assertAlmostEqual(active[0]["amplitude"]["real"], 1 / np.sqrt(2))
        self.assertAlmostEqual(geometry["physical_invariants"]["state_norm"], 1.0)
        self.assertAlmostEqual(geometry["physical_invariants"]["particle_number_expectation"], 1.0)
        self.assertTrue(np.allclose(
            geometry["physical_invariants"]["natural_occupation_spectrum"],
            [0.0, 0.0, 1.0],
            atol=1e-10,
        ))
        for representation in geometry["representations"]:
            transformed_density = np.asarray([
                [complex(item["real"], item["imag"]) for item in row]
                for row in representation["one_body_density_matrix"]
            ])
            self.assertAlmostEqual(np.trace(transformed_density).real, 1.0)
            self.assertTrue(np.allclose(
                np.linalg.eigvalsh(transformed_density),
                [0.0, 0.0, 1.0],
                atol=1e-10,
            ))

    def test_jordan_wigner_free_hamiltonian_is_normal_ordered_and_verified(self):
        n = 2
        # H = I - 2 n_0, represented in the mode-0-most-significant convention.
        hamiltonian = np.diag([1.0, 1.0, -1.0, -1.0]).astype(complex)
        psi = np.zeros(4, dtype=complex)
        psi[fock_index((0,), n)] = 1.0
        geometry = build_fermionic_mode_geometry(psi, hamiltonian, n)
        self.assertTrue(geometry["free_hamiltonian_verified"])
        rep = geometry["representations"][0]
        self.assertAlmostEqual(rep["nodes"][0]["observables"]["energy"], -2.0)
        self.assertAlmostEqual(rep["nodes"][1]["observables"]["energy"], 0.0)

    def test_interacting_or_nonquadratic_hamiltonian_is_not_claimed_free(self):
        n = 2
        psi = np.zeros(4, dtype=complex)
        psi[0] = 1.0
        hamiltonian = np.diag([0.0, 0.0, 0.0, 2.0]).astype(complex)
        geometry = build_fermionic_mode_geometry(psi, hamiltonian, n)
        self.assertFalse(geometry["free_hamiltonian_verified"])

    def test_fermionic_signs_and_one_body_density_are_hermitian(self):
        n = 3
        psi = np.zeros(1 << n, dtype=complex)
        psi[fock_index((0, 2), n)] = 1 / np.sqrt(2)
        psi[fock_index((1, 2), n)] = 1j / np.sqrt(2)
        density = one_body_density_matrix(psi, n)
        self.assertTrue(np.allclose(density, density.conj().T, atol=1e-10))
        self.assertTrue(np.all(np.linalg.eigvalsh(density) >= -1e-10))
        self.assertAlmostEqual(np.trace(density).real, 2.0)

    def test_only_hamiltonian_couplings_create_geometric_edges(self):
        n = 2
        psi = np.zeros(4, dtype=complex)
        psi[fock_index((0,), n)] = 1.0
        # Free hopping h_01 = h_10 = 0.25.
        h = np.zeros((2, 2), dtype=complex)
        h[0, 1] = h[1, 0] = 0.25
        full = np.zeros((4, 4), dtype=complex)
        full[1, 1] = 0.0
        full[2, 2] = 0.0
        full[1, 2] = full[2, 1] = 0.25
        geometry = build_fermionic_mode_geometry(psi, full, n)
        self.assertTrue(geometry["free_hamiltonian_verified"])
        self.assertEqual(len(geometry["representations"][0]["couplings"]), 1)

    def test_structural_mode_relation_survives_when_its_hamiltonian_coefficient_is_zero(self):
        n = 2
        psi = np.zeros(1 << n, dtype=complex)
        psi[fock_index((0,), n)] = 1.0
        geometry = build_fermionic_mode_geometry(
            psi,
            np.zeros((1 << n, 1 << n), dtype=complex),
            n,
            structural_edges=[{
                "source_mode": 0,
                "target_mode": 1,
                "directed": True,
                "label": "transfer structurally permitted",
            }],
        )
        rep = geometry["representations"][0]
        self.assertEqual(len(rep["couplings"]), 1)
        edge = rep["couplings"][0]
        self.assertEqual((edge["source"], edge["target"]), ("mode:0", "mode:1"))
        self.assertTrue(edge["directed"])
        self.assertTrue(edge["structural"])
        self.assertFalse(edge["active"])
        self.assertEqual(edge["magnitude"], 0.0)
        self.assertEqual(rep["geometric_invariants"]["edge_count"], 1)

    def test_structural_relation_becomes_active_when_hamiltonian_coupling_is_nonzero(self):
        n = 2
        psi = np.zeros(1 << n, dtype=complex)
        psi[fock_index((0,), n)] = 1.0
        full = np.zeros((1 << n, 1 << n), dtype=complex)
        full[2, 1] = 0.25 + 0.1j
        full[1, 2] = 0.25 - 0.1j
        geometry = build_fermionic_mode_geometry(
            psi, full, n,
            structural_edges=[{"source_mode": 1, "target_mode": 0, "directed": True}],
        )
        edge = geometry["representations"][0]["couplings"][0]
        self.assertEqual((edge["source"], edge["target"]), ("mode:1", "mode:0"))
        self.assertTrue(edge["directed"])
        self.assertTrue(edge["structural"])
        self.assertTrue(edge["active"])
        self.assertAlmostEqual(edge["magnitude"], abs(0.25 + 0.1j))

    def test_triangle_coupling_graph_produces_a_polygon_cycle(self):
        n = 3
        h = np.asarray([
            [0.0, 0.2, 0.3],
            [0.2, 0.0, 0.4],
            [0.3, 0.4, 0.0],
        ], dtype=complex)
        full = np.zeros((1 << n, 1 << n), dtype=complex)
        for source in range(1 << n):
            occupied = {i for i in range(n) if source & (1 << (n - 1 - i))}
            for annihilate in occupied:
                for create in range(n):
                    if create in occupied and create != annihilate:
                        continue
                    sign = -1 if sum(mode < annihilate for mode in occupied) % 2 else 1
                    remaining = set(occupied)
                    remaining.remove(annihilate)
                    if create in remaining:
                        continue
                    if sum(mode < create for mode in remaining) % 2:
                        sign = -sign
                    remaining.add(create)
                    target = sum(1 << (n - 1 - mode) for mode in remaining)
                    full[target, source] += h[create, annihilate] * sign
        psi = np.zeros(1 << n, dtype=complex)
        for mode in range(n):
            psi[fock_index((mode,), n)] = 1 / np.sqrt(n)
        geometry = build_fermionic_mode_geometry(
            psi, full, n, mode_momenta=(-1.0, 0.0, 1.0)
        )
        rep = geometry["representations"][0]
        self.assertEqual(len(rep["couplings"]), 3)
        self.assertEqual(rep["geometric_invariants"]["cycle_count"], 1)
        self.assertEqual(len(rep["cycles"][0]["vertices"]), 3)
        self.assertGreater(rep["cycles"][0]["reference_perimeter"], 0.0)
        # The selected reference coordinates are collinear in this fixture;
        # a valid graph cycle does not imply a nonzero Euclidean area.
        self.assertAlmostEqual(rep["cycles"][0]["reference_area_vector_norm"], 0.0, places=10)


if __name__ == "__main__":
    unittest.main()
