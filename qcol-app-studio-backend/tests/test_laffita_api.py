import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from qcol.laffita_api import apply_operators, change_basis, compare_equivalence, compare_invariants, evolve, evolve_open, geometry, many_body, quantum_geometry, reconfigure, topology, router as laffita_router


class LaffitaApiTests(unittest.TestCase):
    def test_static_evolution_endpoint_returns_basis_amplitude_frames(self):
        result = evolve({
            "n_modes": 1,
            "graph_type": "fock",
            "initial_state": [1, 0],
            "hamiltonian": [[0, 1], [1, 0]],
            "times": [0.0, 0.1, 0.2],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(result["engine"], "Representación Fermiónica de Laffita")
        self.assertEqual(result["frame_count"], 3)
        self.assertEqual(result["default_state_space"], "occupation")
        self.assertEqual(result["state_representations"][0]["id"], "occupation")
        self.assertEqual(
            result["amplitude_semantics"],
            "complex_probability_amplitude_in_selected_basis",
        )
        self.assertAlmostEqual(
            sum(node["probability"] for node in result["frames"][1]["nodes"]),
            1.0,
            places=9,
        )

    def test_evolution_response_exposes_stable_session_identity(self):
        payload = {
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [1, 0, 0, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        }
        first = evolve(payload)
        second = evolve(payload)
        self.assertRegex(first["run_id"], r"^[0-9a-f]{24}$")
        self.assertNotEqual(first["run_id"], second["run_id"])

        payload["run_id"] = "caller-owned-run-42"
        self.assertEqual(evolve(payload)["run_id"], "caller-owned-run-42")

    def test_http_evolution_route_returns_unique_run_identity_and_physical_frames(self):
        app = FastAPI()
        app.include_router(laffita_router)
        client = TestClient(app)
        payload = {
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0],
            "hamiltonian": np.zeros((4, 4)).tolist(),
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        }
        first = client.post("/laffita/evolve", json=payload)
        second = client.post("/laffita/evolve", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        body = first.json()
        self.assertRegex(body["run_id"], r"^[0-9a-f]{24}$")
        self.assertNotEqual(body["run_id"], second.json()["run_id"])
        self.assertEqual(body["graph_type"], "mode")
        self.assertEqual(body["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(body["frame_count"], 2)
        self.assertEqual(len(body["nodes"]), 2)
        self.assertEqual(len(body["frames"]), 2)

    def test_http_evolution_route_generates_unique_ids_under_concurrent_load(self):
        app = FastAPI()
        app.include_router(laffita_router)
        payload = {
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0],
            "hamiltonian": np.zeros((4, 4)).tolist(),
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        }

        def submit(_):
            with TestClient(app) as client:
                response = client.post("/laffita/evolve", json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(submit, range(24)))
        run_ids = [item["run_id"] for item in results]
        self.assertEqual(len(run_ids), 24)
        self.assertEqual(len(set(run_ids)), 24)
        for result in results:
            self.assertEqual(result["frame_count"], 2)
            self.assertEqual(len(result["frames"]), 2)
            self.assertEqual(len(result["nodes"]), 2)

    def test_http_evolution_rejects_non_hermitian_hamiltonian(self):
        app = FastAPI()
        app.include_router(laffita_router)
        payload = {
            "n_modes": 1,
            "graph_type": "fock",
            "initial_state": [1, 0],
            "hamiltonian": [[0, 1], [0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "basis_index",
            "y_observable": "energy",
        }
        response = TestClient(app).post("/laffita/evolve", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "invalid_laffita_input")

    def test_http_evolution_rejects_hyperedges_with_unknown_modes(self):
        app = FastAPI()
        app.include_router(laffita_router)
        payload = {
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [1, 0, 0, 0],
            "hamiltonian": np.zeros((4, 4)).tolist(),
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "hyperedges": [{"id": "bad-edge", "vertices": ["mode:0", "mode:99"]}],
        }
        response = TestClient(app).post("/laffita/evolve", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "invalid_laffita_input")

    def test_http_evolution_route_returns_structured_422_for_invalid_input(self):
        app = FastAPI()
        app.include_router(laffita_router)
        response = TestClient(app).post("/laffita/evolve", json={"n_modes": 2})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "missing_laffita_input")

    def test_evolution_defaults_to_the_canonical_fermionic_mode_graph(self):
        result = evolve({
            "n_modes": 2,
            "initial_state": [0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0],
            "hamiltonian": np.zeros((4, 4)).tolist(),
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "structural_edges": [{"source_mode": 0, "target_mode": 1, "directed": True}],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")
        self.assertEqual(len(result["couplings"]), 1)
        self.assertTrue(result["couplings"][0]["structural"])
        self.assertFalse(result["couplings"][0]["active"])

    def test_evolution_api_can_return_independent_mode_graph(self):
        result = evolve({
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [0, 0.7071067811865475, 0.7071067811865475, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(len(result["frames"][1]["nodes"]), 2)
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["frames"][0]["metadata"]["basis_id"], "independent_fermionic_modes")
        self.assertEqual(result["fermionic_mode_geometry"]["representations"][0]["id"], "mode")

    def test_time_dependent_endpoint_interpolates_hermitian_samples(self):
        result = evolve({
            "n_modes": 1,
            "graph_type": "fock",
            "initial_state": [{"real": 1, "imag": 0}, {"real": 0, "imag": 0}],
            "hamiltonian_samples": [
                {"time": 0.0, "matrix": [[0, 0], [0, 0]]},
                {"time": 1.0, "matrix": [[0, 1], [1, 0]]},
            ],
            "times": [0.0, 0.5, 1.0],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(result["frame_count"], 3)
        self.assertEqual(
            result["dynamics_method"],
            "midpoint_exponential_with_linear_H_interpolation",
        )

    def test_evolution_preserves_declared_hyperedge_port_semantics(self):
        result = evolve({
            "n_modes": 2,
            "graph_type": "fock",
            "initial_state": [1, 0, 0, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "basis_index",
            "y_observable": "energy",
            "hyperedges": [{
                "id": "process",
                "vertices": ["00", "10"],
                "inputs": ["00"],
                "outputs": ["10"],
                "weight": {"real": 0, "imag": 0},
            }],
            "hyperedge_samples": [
                [{"id": "process", "weight": {"real": 0, "imag": 0}}],
                [{"id": "process", "weight": {"real": 0.5, "imag": 0}}],
            ],
        })
        self.assertEqual(result["hyperedges"][0]["port_semantics"], "directed")
        self.assertTrue(result["hyperedges"][0]["structural"])
        self.assertFalse(result["hyperedges"][0]["active"])
        self.assertEqual(result["frames"][1]["hyperedges"][0]["outputs"], ["10"])
        self.assertFalse(result["frames"][0]["hyperedges"][0]["active"])
        self.assertTrue(result["frames"][1]["hyperedges"][0]["active"])
        self.assertTrue(all(frame["hyperedges"][0]["structural"] for frame in result["frames"]))

    def test_reconfiguration_endpoint_returns_coordinate_transition(self):
        result = reconfigure({
            "source": {
                "nodes": [{"id": "n0", "o1": 0, "o2": 0, "amplitude": {"real": 1, "imag": 0}}],
            },
            "target": {
                "nodes": [{"id": "n0", "o1": 2, "o2": 3, "amplitude": {"real": 0, "imag": 1}}],
            },
        })
        self.assertEqual(result["algebra"], "LaffitaReconfigurationGroupoid/1.0")
        self.assertEqual(result["node_maps"][0]["delta_O1"], 2)
        self.assertEqual(result["node_maps"][0]["delta_A"], {"real": -1, "imag": 1})

    def test_invariant_comparison_endpoint(self):
        result = compare_invariants({
            "snapshots": [
                {"physical_invariants": {"state_norm": 1.0}},
                {"physical_invariants": {"state_norm": 1.0}},
            ]
        })
        self.assertEqual(result["physical"]["state_norm"]["status"], "invariant")

    def test_equivalence_endpoint_separates_topology_geometry_and_physics(self):
        source = {
            "nodes": [
                {"id": "a", "o1": 0, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "b", "o1": 1, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "c", "o1": 2, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
            ],
            "couplings": [{"source": "a", "target": "b"}, {"source": "b", "target": "c"}],
        }
        target = {
            "nodes": [
                {"id": "x", "o1": 10, "o2": 5, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "y", "o1": 10, "o2": 6, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "z", "o1": 10, "o2": 7, "amplitude": {"real": 0.5, "imag": 0}},
            ],
            "couplings": [{"source": "x", "target": "y"}, {"source": "y", "target": "z"}],
        }
        physical = {
            "state_norm": 1.0,
            "particle_number_expectation": 1.0,
            "energy_expectation": -0.5,
        }
        result = compare_equivalence({
            "source": source, "target": target,
            "source_physical": physical, "target_physical": physical,
        })
        self.assertEqual(result["topological_equivalence"]["status"], "equivalent")
        self.assertEqual(result["geometric_equivalence"]["status"], "equivalent")
        self.assertEqual(result["physical_equivalence"]["status"], "equivalent_on_supplied_signature")
        self.assertEqual(result["complete_equivalence"], "equivalent_on_supplied_signature")

    def test_change_basis_endpoint_returns_transformed_laffita_space(self):
        result = change_basis({
            "n_modes": 1,
            "one_particle_basis_matrix": [[1]],
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 1]],
            "observable_matrices": {
                "x": {"matrix": [[0, 0], [0, 1]], "label": "X"},
                "y": {"matrix": [[1, 0], [0, 0]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["schema_version"], "laffita-basis-transform/1.0")
        self.assertEqual(result["space"]["metadata"]["basis_id"], result["basis_id"])
        self.assertLess(result["basis_covariance"]["one_body_correlation_frobenius_residual"], 1e-9)
        self.assertTrue(result["basis_covariance"]["natural_occupation_spectrum_preserved"])
        self.assertTrue(result["basis_covariance"]["fock_hamiltonian_spectrum_preserved"])
        self.assertAlmostEqual(result["physical_invariants"]["state_norm"], 1.0)
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["space"]["nodes"]), 1)
        self.assertEqual(len(result["fock_configuration_space"]["nodes"]), 2)
        self.assertIsNotNone(result["mode_graph"])
        self.assertEqual(result["fermionic_mode_geometry"]["mode_count"], 1)
        self.assertEqual(len(result["mode_graph"]["nodes"]), 1)

    def test_nontrivial_basis_change_preserves_quantum_invariants(self):
        H = [[0, 0, 0, 0], [0, 1, 0, 0], [0, 0, 2, 0], [0, 0, 0, 3]]
        result = change_basis({
            "n_modes": 2,
            "one_particle_basis_matrix": [[0, 1], [1, 0]],
            "statevector": [0, 1, 0, 0],
            "hamiltonian": H,
            "observable_matrices": {
                "x": {"matrix": H, "label": "X"},
                "y": {"matrix": [[0, 0, 0, 0], [0, 2, 0, 0], [0, 0, 1, 0], [0, 0, 0, 3]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["statevector"][2], {"real": 1.0, "imag": 0.0})
        self.assertLess(result["basis_covariance"]["one_body_correlation_frobenius_residual"], 1e-9)
        self.assertAlmostEqual(result["basis_covariance"]["energy_expectation_difference"], 0.0)
        self.assertTrue(result["basis_covariance"]["natural_occupation_spectrum_preserved"])
        self.assertTrue(result["basis_covariance"]["fock_hamiltonian_spectrum_preserved"])

    def test_change_basis_endpoint_builds_energy_eigenbasis(self):
        result = change_basis({
            "n_modes": 1,
            "basis_kind": "energy",
            "one_body_hamiltonian": [[2]],
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 2]],
            "observable_matrices": {
                "x": {"matrix": [[0, 0], [0, 1]], "label": "X"},
                "y": {"matrix": [[0, 0], [0, 2]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["basis_kind"], "energy")
        self.assertAlmostEqual(result["basis_energies"][0], 2.0)

    def test_geometry_endpoint_returns_candidate_complex_amplitude_metric(self):
        result = geometry({
            "space": {
                "nodes": [
                    {"id": "a", "o1": 0, "o2": 0, "amplitude": {"real": 1, "imag": 0}},
                    {"id": "b", "o1": 3, "o2": 4, "amplitude": {"real": 0, "imag": 1}},
                ],
            },
            "metric_scales": {"s_o1": 3, "s_o2": 4, "s_amplitude": 1, "length_scale": 2},
        })
        self.assertEqual(result["schema_version"], "laffita-geometry/1.0")
        self.assertAlmostEqual(
            result["geometry"]["candidate_complex_amplitude_metric"]["distance_matrix"][0][1],
            4.0,
        )
        self.assertAlmostEqual(
            result["geometry"]["pairwise_amplitude_relations"][0]["relative_phase_difference"],
            1.5707963267948966,
        )

    def test_topology_endpoint_reports_binary_and_hypergraph_counts(self):
        result = topology({
            "space": {
                "nodes": [
                    {"id": "a", "o1": 0, "o2": 0, "amplitude": 1},
                    {"id": "b", "o1": 1, "o2": 0, "amplitude": 0},
                    {"id": "c", "o1": 0, "o2": 1, "amplitude": 0},
                ],
                "couplings": [
                    {"source": "a", "target": "b"},
                    {"source": "b", "target": "c"},
                    {"source": "c", "target": "a"},
                ],
                "chains": [{"id": "path", "nodes": ["a", "b", "c"]}],
                "polygons": [{"id": "triangle", "vertices": ["a", "b", "c"]}],
                "hyperedges": [{
                    "id": "h", "vertices": ["a", "b"],
                    "inputs": ["a"], "outputs": ["b"],
                }],
            }
        })
        self.assertEqual(result["invariants"]["hyperedge_count"], 1)
        self.assertEqual(result["invariants"]["directed_hyperedge_count"], 1)
        self.assertEqual(result["declared_chains"][0]["nodes"], ["a", "b", "c"])
        self.assertEqual(result["declared_polygons"][0]["vertices"], ["a", "b", "c"])
        self.assertEqual(len(result["generated_cycles"]), 1)

    def test_apply_operators_endpoint_updates_laffita_basis_amplitudes(self):
        created = apply_operators({
            "n_modes": 1,
            "graph_type": "fock",
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "create", "mode": 0}],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(created["statevector"][1], {"real": 1.0, "imag": 0.0})
        self.assertAlmostEqual(created["physical_invariants"]["particle_number_expectation"], 1.0)
        self.assertEqual(created["expanded_operations"][0]["ladder_steps"], [{"type": "create", "mode": 0}])
        self.assertEqual(created["reconfiguration"]["node_count"], 2)
        self.assertAlmostEqual(created["total_operator_norm_factor"], 1.0)
        self.assertEqual(
            created["before_after_invariant_comparison"]["physical"]["particle_number_expectation"]["status"],
            "variant",
        )

        annihilated = apply_operators({
            "n_modes": 1,
            "graph_type": "fock",
            "statevector": created["statevector"],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "annihilate", "mode": 0}],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(annihilated["statevector"][0], {"real": 1.0, "imag": 0.0})
        self.assertAlmostEqual(annihilated["physical_invariants"]["particle_number_expectation"], 0.0)

    def test_operator_endpoint_defaults_to_mode_graph_and_occupation_amplitude(self):
        result = apply_operators({
            "n_modes": 1,
            "statevector": [0, 1],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "annihilate", "mode": 0}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [0.0],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["nodes"]), 1)
        self.assertAlmostEqual(result["nodes"][0]["amplitude"]["real"], 0.0)
        self.assertAlmostEqual(result["nodes"][0]["amplitude"]["imag"], 0.0)
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")

    def test_apply_transfer_operator_updates_mode_graph(self):
        result = apply_operators({
            "n_modes": 2,
            "graph_type": "mode",
            "statevector": [0, 0, 1, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "operations": [{"type": "transfer", "source_mode": 0, "target_mode": 1}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(result["statevector"][1], {"real": 1.0, "imag": 0.0})
        self.assertEqual(result["reconfiguration"]["node_count"], 2)

    def test_apply_operators_parses_complex_observable_matrices_for_mode_geometry(self):
        result = apply_operators({
            "n_modes": 2,
            "graph_type": "mode",
            "statevector": [0, 1, 0, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "operations": [{"type": "annihilate", "mode": 1}],
            "x_observable": "position",
            "y_observable": "energy",
            "observable_matrices": {
                "position": {
                    "label": "Posición",
                    "unit": "m",
                    "matrix": [
                        [0, 0, 0, 0],
                        [0, 2, 0, 0],
                        [0, 0, 1, 0],
                        [0, 0, 0, 0],
                    ],
                }
            },
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertTrue(all(node["metadata"]["x_observable"] == "position" for node in result["nodes"]))

    def test_quantum_geometry_endpoint_returns_projective_invariants(self):
        result = quantum_geometry({
            "n_modes": 1,
            "states": [[1, 0], [0.7071067811865475, 0.7071067811865475]],
            "hamiltonian": [[0, 0], [0, 1]],
        })
        self.assertEqual(result["schema_version"], "laffita-quantum-geometry/1.0")
        self.assertEqual(result["quantum_geometry"]["snapshot_count"], 2)
        self.assertEqual(len(result["hamiltonian_spectral_invariants"]["eigenvalues"]), 2)

    def test_open_system_endpoint_returns_lindblad_density_frames(self):
        result = evolve_open({
            "n_modes": 1,
            "statevector": [0, 1],
            "hamiltonian": [[0, 0], [0, 0]],
            "times": [0.0, 1.0],
            "jump_operators": [{"type": "annihilate", "mode": 0, "rate": 0.5}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [0.0],
        })
        self.assertEqual(result["schema_version"], "laffita-open-system/1.0")
        self.assertEqual(result["state_kind"], "mixed")
        self.assertEqual(len(result["frames"]), 2)
        self.assertAlmostEqual(
            result["frames"][1]["physical_invariants"]["particle_number_expectation"],
            np.exp(-0.5),
            places=7,
        )
        self.assertEqual(len(result["frames"][1]["nodes"]), 1)

    def test_many_body_endpoint_returns_correlators_partial_groups_and_collective_overlaps(self):
        result = many_body({
            "n_modes": 2,
            "statevector": [1 / 2**0.5, 0, 0, 1 / 2**0.5],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "mode_labels": [
                {"n": 1, "l": 0, "ml": 0, "ms": "+1/2"},
                {"n": 1, "l": 0, "ml": 0, "ms": "-1/2"},
            ],
            "partial_keys": ["n", "l", "ml"],
            "collective_sets": [{"id": "spin-pair", "modes": [0]}],
            "parity_superselection": False,
            "interaction_terms": [{
                "id": "density-density",
                "creation_modes": [0, 1],
                "annihilation_modes": [0, 1],
                "coefficient": 0.5,
            }],
        })
        self.assertEqual(result["schema_version"], "laffita-many-body/1.0")
        self.assertEqual(result["partial_configuration_groups"][0]["mode_indices"], [0, 1])
        self.assertFalse(result["collective_overlaps"][0]["genuine_multipartite_entanglement_candidate"])
        self.assertFalse(result["semantics"]["fermionic_parity_superselection_enforced"])
        self.assertEqual(result["correlation_hierarchy"]["max_order_computed"], 2)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["hyperedges"][0]["port_semantics"], "directed")
        self.assertEqual(result["hyperedges"][0]["overlapping_ports"], ["mode:0", "mode:1"])
        self.assertEqual(len(result["entanglement_hyperedges"]), 1)
        self.assertEqual(result["entanglement_hyperedges"][0]["metadata"]["relationship_type"], "entanglement_candidate")
        self.assertEqual(result["entanglement_hyperedges"][0]["metadata"]["partition"]["subsystem_modes"], [0])
        projected = result["partial_configuration_projection"]["nodes"]
        self.assertNotEqual(projected[0]["id"], projected[1]["id"])
        self.assertEqual(projected[0]["projected_position3d"], projected[1]["projected_position3d"])
        self.assertEqual(projected[0]["position3d"], projected[0]["individual_position3d"])
        self.assertNotEqual(projected[0]["position3d"], projected[1]["position3d"])
        self.assertNotEqual(projected[0]["individual_position3d"], projected[1]["individual_position3d"])
        self.assertTrue(result["partial_configuration_projection"]["preserves_individual_positions"])

    def test_many_body_endpoint_accepts_mixed_density_matrix_without_false_entanglement_claim(self):
        result = many_body({
            "n_modes": 2,
            "density_matrix": [
                [0.25, 0, 0, 0],
                [0, 0.25, 0, 0],
                [0, 0, 0.25, 0],
                [0, 0, 0, 0.25],
            ],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "mode_labels": [
                {"n": 1, "l": 0, "ml": 0, "ms": "+1/2"},
                {"n": 1, "l": 0, "ml": 0, "ms": "-1/2"},
            ],
            "partial_keys": ["n", "l", "ml"],
            "collective_sets": [{"id": "spin-pair", "modes": [0]}],
            "parity_superselection": False,
        })
        self.assertEqual(result["state_kind"], "mixed")
        self.assertNotIn("statevector", result)
        self.assertEqual(len(result["density_matrix"]), 4)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertIsNotNone(result["partial_configuration_groups"][0]["coincident_position"])
        self.assertEqual(result["correlation_hierarchy"]["state_kind"], "mixed")
        self.assertFalse(result["collective_overlaps"][0]["entangled_across_declared_cut"])
        self.assertIsNone(result["collective_overlaps"][0]["collective_position"])
        self.assertEqual(
            result["collective_overlaps"][0]["entanglement"]["mixed_state_separability_diagnostic"]["status"],
            "ppt_separable_2x2",
        )
        self.assertEqual(result["entanglement_hyperedges"], [])
        self.assertAlmostEqual(result["physical_invariants"]["state_norm"], 1.0)
        self.assertAlmostEqual(result["physical_invariants"]["particle_number_expectation"], 1.0)


    def test_mixed_npt_entanglement_receives_collective_visual_position(self):
        # Werner-like mixture: 0.8 |psi+><psi+| + 0.2 I/4 is NPT entangled.
        result = many_body({
            "n_modes": 2,
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "density_matrix": [
                [0.05, 0, 0, 0],
                [0, 0.45, 0.40, 0],
                [0, 0.40, 0.45, 0],
                [0, 0, 0, 0.05],
            ],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "collective_sets": [{"id": "mixed-pair", "modes": [0]}],
            "parity_superselection": False,
        })
        group = result["collective_overlaps"][0]
        self.assertTrue(group["entangled_across_declared_cut"])
        self.assertIsNotNone(group["collective_position"])
        self.assertGreater(group["collective_position"]["z"], 0.0)
        self.assertEqual(group["collective_coordinate_rule"]["z"], "collective_scale*sqrt(normalized_negativity)")

    def test_overlapping_confirmed_entanglement_groups_preserve_both_memberships(self):
        result = many_body({
            "n_modes": 3,
            "statevector": [1 / 2**0.5, 0, 0, 0, 0, 0, 0, 1 / 2**0.5],
            "hamiltonian": [[0 for _ in range(8)] for _ in range(8)],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 0, 1],
            "collective_sets": [
                {"id": "left-pair", "modes": [0, 1]},
                {"id": "right-pair", "modes": [1, 2]},
            ],
            "parity_superselection": False,
        })
        groups = {group["id"]: group for group in result["collective_overlaps"]}
        self.assertTrue(groups["left-pair"]["entangled_across_declared_cut"])
        self.assertTrue(groups["right-pair"]["entangled_across_declared_cut"])
        self.assertEqual(groups["left-pair"]["overlapping_collective_sets"], ["right-pair"])
        self.assertEqual(groups["right-pair"]["overlapping_collective_sets"], ["left-pair"])
        self.assertEqual(groups["left-pair"]["candidate_set_intersections"], ["right-pair"])
        self.assertEqual(groups["right-pair"]["candidate_set_intersections"], ["left-pair"])
        self.assertEqual(
            [group["id"] for group in result["collective_overlaps"] if 1 in group["mode_indices"]],
            ["left-pair", "right-pair"],
        )

    def test_invalid_input_returns_422(self):
        with self.assertRaises(HTTPException) as raised:
            evolve({"n_modes": 1})
        self.assertEqual(raised.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
    def test_static_evolution_endpoint_returns_basis_amplitude_frames(self):
        result = evolve({
            "n_modes": 1,
            "graph_type": "fock",
            "initial_state": [1, 0],
            "hamiltonian": [[0, 1], [1, 0]],
            "times": [0.0, 0.1, 0.2],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(result["engine"], "Representación Fermiónica de Laffita")
        self.assertEqual(result["frame_count"], 3)
        self.assertEqual(result["default_state_space"], "occupation")
        self.assertEqual(result["state_representations"][0]["id"], "occupation")
        self.assertEqual(
            result["amplitude_semantics"],
            "complex_probability_amplitude_in_selected_basis",
        )
        self.assertAlmostEqual(
            sum(node["probability"] for node in result["frames"][1]["nodes"]),
            1.0,
            places=9,
        )

    def test_evolution_defaults_to_the_canonical_fermionic_mode_graph(self):
        result = evolve({
            "n_modes": 2,
            "initial_state": [0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0],
            "hamiltonian": np.zeros((4, 4)).tolist(),
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "structural_edges": [{"source_mode": 0, "target_mode": 1, "directed": True}],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")
        self.assertEqual(len(result["couplings"]), 1)
        self.assertTrue(result["couplings"][0]["structural"])
        self.assertFalse(result["couplings"][0]["active"])

    def test_evolution_api_can_return_independent_mode_graph(self):
        result = evolve({
            "n_modes": 2,
            "graph_type": "mode",
            "initial_state": [0, 0.7071067811865475, 0.7071067811865475, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(len(result["frames"][1]["nodes"]), 2)
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["frames"][0]["metadata"]["basis_id"], "independent_fermionic_modes")
        self.assertEqual(result["fermionic_mode_geometry"]["representations"][0]["id"], "mode")

    def test_time_dependent_endpoint_interpolates_hermitian_samples(self):
        result = evolve({
            "n_modes": 1,
            "graph_type": "fock",
            "initial_state": [{"real": 1, "imag": 0}, {"real": 0, "imag": 0}],
            "hamiltonian_samples": [
                {"time": 0.0, "matrix": [[0, 0], [0, 0]]},
                {"time": 1.0, "matrix": [[0, 1], [1, 0]]},
            ],
            "times": [0.0, 0.5, 1.0],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(result["frame_count"], 3)
        self.assertEqual(
            result["dynamics_method"],
            "midpoint_exponential_with_linear_H_interpolation",
        )

    def test_evolution_preserves_declared_hyperedge_port_semantics(self):
        result = evolve({
            "n_modes": 2,
            "graph_type": "fock",
            "initial_state": [1, 0, 0, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "times": [0.0, 0.1],
            "x_observable": "basis_index",
            "y_observable": "energy",
            "hyperedges": [{
                "id": "process",
                "vertices": ["00", "10"],
                "inputs": ["00"],
                "outputs": ["10"],
                "weight": {"real": 0, "imag": 0},
            }],
            "hyperedge_samples": [
                [{"id": "process", "weight": {"real": 0, "imag": 0}}],
                [{"id": "process", "weight": {"real": 0.5, "imag": 0}}],
            ],
        })
        self.assertEqual(result["hyperedges"][0]["port_semantics"], "directed")
        self.assertTrue(result["hyperedges"][0]["structural"])
        self.assertFalse(result["hyperedges"][0]["active"])
        self.assertEqual(result["frames"][1]["hyperedges"][0]["outputs"], ["10"])
        self.assertFalse(result["frames"][0]["hyperedges"][0]["active"])
        self.assertTrue(result["frames"][1]["hyperedges"][0]["active"])
        self.assertTrue(all(frame["hyperedges"][0]["structural"] for frame in result["frames"]))

    def test_reconfiguration_endpoint_returns_coordinate_transition(self):
        result = reconfigure({
            "source": {
                "nodes": [{"id": "n0", "o1": 0, "o2": 0, "amplitude": {"real": 1, "imag": 0}}],
            },
            "target": {
                "nodes": [{"id": "n0", "o1": 2, "o2": 3, "amplitude": {"real": 0, "imag": 1}}],
            },
        })
        self.assertEqual(result["algebra"], "LaffitaReconfigurationGroupoid/1.0")
        self.assertEqual(result["node_maps"][0]["delta_O1"], 2)
        self.assertEqual(result["node_maps"][0]["delta_A"], {"real": -1, "imag": 1})

    def test_invariant_comparison_endpoint(self):
        result = compare_invariants({
            "snapshots": [
                {"physical_invariants": {"state_norm": 1.0}},
                {"physical_invariants": {"state_norm": 1.0}},
            ]
        })
        self.assertEqual(result["physical"]["state_norm"]["status"], "invariant")

    def test_equivalence_endpoint_separates_topology_geometry_and_physics(self):
        source = {
            "nodes": [
                {"id": "a", "o1": 0, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "b", "o1": 1, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "c", "o1": 2, "o2": 0, "amplitude": {"real": 0.5, "imag": 0}},
            ],
            "couplings": [{"source": "a", "target": "b"}, {"source": "b", "target": "c"}],
        }
        target = {
            "nodes": [
                {"id": "x", "o1": 10, "o2": 5, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "y", "o1": 10, "o2": 6, "amplitude": {"real": 0.5, "imag": 0}},
                {"id": "z", "o1": 10, "o2": 7, "amplitude": {"real": 0.5, "imag": 0}},
            ],
            "couplings": [{"source": "x", "target": "y"}, {"source": "y", "target": "z"}],
        }
        physical = {
            "state_norm": 1.0,
            "particle_number_expectation": 1.0,
            "energy_expectation": -0.5,
        }
        result = compare_equivalence({
            "source": source, "target": target,
            "source_physical": physical, "target_physical": physical,
        })
        self.assertEqual(result["topological_equivalence"]["status"], "equivalent")
        self.assertEqual(result["geometric_equivalence"]["status"], "equivalent")
        self.assertEqual(result["physical_equivalence"]["status"], "equivalent")
        self.assertEqual(result["complete_equivalence"], "equivalent")

    def test_change_basis_endpoint_returns_transformed_laffita_space(self):
        result = change_basis({
            "n_modes": 1,
            "one_particle_basis_matrix": [[1]],
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 1]],
            "observable_matrices": {
                "x": {"matrix": [[0, 0], [0, 1]], "label": "X"},
                "y": {"matrix": [[1, 0], [0, 0]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["schema_version"], "laffita-basis-transform/1.0")
        self.assertEqual(result["space"]["metadata"]["basis_id"], result["basis_id"])
        self.assertLess(result["basis_covariance"]["one_body_correlation_frobenius_residual"], 1e-9)
        self.assertTrue(result["basis_covariance"]["natural_occupation_spectrum_preserved"])
        self.assertTrue(result["basis_covariance"]["fock_hamiltonian_spectrum_preserved"])
        self.assertAlmostEqual(result["physical_invariants"]["state_norm"], 1.0)
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["space"]["nodes"]), 1)
        self.assertEqual(len(result["fock_configuration_space"]["nodes"]), 2)
        self.assertIsNotNone(result["mode_graph"])
        self.assertEqual(result["fermionic_mode_geometry"]["mode_count"], 1)
        self.assertEqual(len(result["mode_graph"]["nodes"]), 1)

    def test_nontrivial_basis_change_preserves_quantum_invariants(self):
        H = [[0, 0, 0, 0], [0, 1, 0, 0], [0, 0, 2, 0], [0, 0, 0, 3]]
        result = change_basis({
            "n_modes": 2,
            "one_particle_basis_matrix": [[0, 1], [1, 0]],
            "statevector": [0, 1, 0, 0],
            "hamiltonian": H,
            "observable_matrices": {
                "x": {"matrix": H, "label": "X"},
                "y": {"matrix": [[0, 0, 0, 0], [0, 2, 0, 0], [0, 0, 1, 0], [0, 0, 0, 3]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["statevector"][2], {"real": 1.0, "imag": 0.0})
        self.assertLess(result["basis_covariance"]["one_body_correlation_frobenius_residual"], 1e-9)
        self.assertAlmostEqual(result["basis_covariance"]["energy_expectation_difference"], 0.0)
        self.assertTrue(result["basis_covariance"]["natural_occupation_spectrum_preserved"])
        self.assertTrue(result["basis_covariance"]["fock_hamiltonian_spectrum_preserved"])

    def test_change_basis_endpoint_builds_energy_eigenbasis(self):
        result = change_basis({
            "n_modes": 1,
            "basis_kind": "energy",
            "one_body_hamiltonian": [[2]],
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 2]],
            "observable_matrices": {
                "x": {"matrix": [[0, 0], [0, 1]], "label": "X"},
                "y": {"matrix": [[0, 0], [0, 2]], "label": "Y"},
            },
            "x_observable": "x",
            "y_observable": "y",
        })
        self.assertEqual(result["basis_kind"], "energy")
        self.assertAlmostEqual(result["basis_energies"][0], 2.0)

    def test_geometry_endpoint_returns_candidate_complex_amplitude_metric(self):
        result = geometry({
            "space": {
                "nodes": [
                    {"id": "a", "o1": 0, "o2": 0, "amplitude": {"real": 1, "imag": 0}},
                    {"id": "b", "o1": 3, "o2": 4, "amplitude": {"real": 0, "imag": 1}},
                ],
            },
            "metric_scales": {"s_o1": 3, "s_o2": 4, "s_amplitude": 1, "length_scale": 2},
        })
        self.assertEqual(result["schema_version"], "laffita-geometry/1.0")
        self.assertAlmostEqual(
            result["geometry"]["candidate_complex_amplitude_metric"]["distance_matrix"][0][1],
            4.0,
        )
        self.assertAlmostEqual(
            result["geometry"]["pairwise_amplitude_relations"][0]["relative_phase_difference"],
            1.5707963267948966,
        )

    def test_topology_endpoint_reports_binary_and_hypergraph_counts(self):
        result = topology({
            "space": {
                "nodes": [
                    {"id": "a", "o1": 0, "o2": 0, "amplitude": 1},
                    {"id": "b", "o1": 1, "o2": 0, "amplitude": 0},
                    {"id": "c", "o1": 0, "o2": 1, "amplitude": 0},
                ],
                "couplings": [
                    {"source": "a", "target": "b"},
                    {"source": "b", "target": "c"},
                    {"source": "c", "target": "a"},
                ],
                "chains": [{"id": "path", "nodes": ["a", "b", "c"]}],
                "polygons": [{"id": "triangle", "vertices": ["a", "b", "c"]}],
                "hyperedges": [{
                    "id": "h", "vertices": ["a", "b"],
                    "inputs": ["a"], "outputs": ["b"],
                }],
            }
        })
        self.assertEqual(result["invariants"]["hyperedge_count"], 1)
        self.assertEqual(result["invariants"]["directed_hyperedge_count"], 1)
        self.assertEqual(result["declared_chains"][0]["nodes"], ["a", "b", "c"])
        self.assertEqual(result["declared_polygons"][0]["vertices"], ["a", "b", "c"])
        self.assertEqual(len(result["generated_cycles"]), 1)

    def test_apply_operators_endpoint_updates_laffita_basis_amplitudes(self):
        created = apply_operators({
            "n_modes": 1,
            "graph_type": "fock",
            "statevector": [1, 0],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "create", "mode": 0}],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(created["statevector"][1], {"real": 1.0, "imag": 0.0})
        self.assertAlmostEqual(created["physical_invariants"]["particle_number_expectation"], 1.0)
        self.assertEqual(created["expanded_operations"][0]["ladder_steps"], [{"type": "create", "mode": 0}])
        self.assertEqual(created["reconfiguration"]["node_count"], 2)
        self.assertAlmostEqual(created["total_operator_norm_factor"], 1.0)
        self.assertEqual(
            created["before_after_invariant_comparison"]["physical"]["particle_number_expectation"]["status"],
            "variant",
        )

        annihilated = apply_operators({
            "n_modes": 1,
            "graph_type": "fock",
            "statevector": created["statevector"],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "annihilate", "mode": 0}],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(annihilated["statevector"][0], {"real": 1.0, "imag": 0.0})
        self.assertAlmostEqual(annihilated["physical_invariants"]["particle_number_expectation"], 0.0)

    def test_operator_endpoint_defaults_to_mode_graph_and_occupation_amplitude(self):
        result = apply_operators({
            "n_modes": 1,
            "statevector": [0, 1],
            "hamiltonian": [[0, 0], [0, 0]],
            "operations": [{"type": "annihilate", "mode": 0}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [0.0],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["default_state_space"], "mode:mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(result["nodes"]), 1)
        self.assertAlmostEqual(result["nodes"][0]["amplitude"]["real"], 0.0)
        self.assertAlmostEqual(result["nodes"][0]["amplitude"]["imag"], 0.0)
        self.assertEqual(result["amplitude_semantics"], "sqrt_mode_occupation_with_coherences_stored_separately")

    def test_apply_transfer_operator_updates_mode_graph(self):
        result = apply_operators({
            "n_modes": 2,
            "graph_type": "mode",
            "statevector": [0, 0, 1, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "operations": [{"type": "transfer", "source_mode": 0, "target_mode": 1}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(result["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(result["statevector"][1], {"real": 1.0, "imag": 0.0})
        self.assertEqual(result["reconfiguration"]["node_count"], 2)

    def test_apply_operators_parses_complex_observable_matrices_for_mode_geometry(self):
        result = apply_operators({
            "n_modes": 2,
            "graph_type": "mode",
            "statevector": [0, 1, 0, 0],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "operations": [{"type": "annihilate", "mode": 1}],
            "x_observable": "position",
            "y_observable": "energy",
            "observable_matrices": {
                "position": {
                    "label": "Posición",
                    "unit": "m",
                    "matrix": [
                        [0, 0, 0, 0],
                        [0, 2, 0, 0],
                        [0, 0, 1, 0],
                        [0, 0, 0, 0],
                    ],
                }
            },
        })
        self.assertEqual(result["graph_type"], "mode")
        self.assertEqual(len(result["nodes"]), 2)
        self.assertTrue(all(node["metadata"]["x_observable"] == "position" for node in result["nodes"]))

    def test_quantum_geometry_endpoint_returns_projective_invariants(self):
        result = quantum_geometry({
            "n_modes": 1,
            "states": [[1, 0], [0.7071067811865475, 0.7071067811865475]],
            "hamiltonian": [[0, 0], [0, 1]],
        })
        self.assertEqual(result["schema_version"], "laffita-quantum-geometry/1.0")
        self.assertEqual(result["quantum_geometry"]["snapshot_count"], 2)
        self.assertEqual(len(result["hamiltonian_spectral_invariants"]["eigenvalues"]), 2)

    def test_open_system_endpoint_returns_lindblad_density_frames(self):
        result = evolve_open({
            "n_modes": 1,
            "statevector": [0, 1],
            "hamiltonian": [[0, 0], [0, 0]],
            "times": [0.0, 1.0],
            "jump_operators": [{"type": "annihilate", "mode": 0, "rate": 0.5}],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [0.0],
        })
        self.assertEqual(result["schema_version"], "laffita-open-system/1.0")
        self.assertEqual(result["state_kind"], "mixed")
        self.assertEqual(len(result["frames"]), 2)
        self.assertAlmostEqual(
            result["frames"][1]["physical_invariants"]["particle_number_expectation"],
            np.exp(-0.5),
            places=7,
        )
        self.assertEqual(len(result["frames"][1]["nodes"]), 1)

    def test_many_body_endpoint_returns_correlators_partial_groups_and_collective_overlaps(self):
        result = many_body({
            "n_modes": 2,
            "statevector": [1 / 2**0.5, 0, 0, 1 / 2**0.5],
            "hamiltonian": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "mode_labels": [
                {"n": 1, "l": 0, "ml": 0, "ms": "+1/2"},
                {"n": 1, "l": 0, "ml": 0, "ms": "-1/2"},
            ],
            "partial_keys": ["n", "l", "ml"],
            "collective_sets": [{"id": "spin-pair", "modes": [0]}],
            "parity_superselection": False,
            "interaction_terms": [{
                "id": "density-density",
                "creation_modes": [0, 1],
                "annihilation_modes": [0, 1],
                "coefficient": 0.5,
            }],
        })
        self.assertEqual(result["schema_version"], "laffita-many-body/1.0")
        self.assertEqual(result["partial_configuration_groups"][0]["mode_indices"], [0, 1])
        self.assertTrue(result["collective_overlaps"][0]["genuine_multipartite_entanglement_candidate"])
        self.assertFalse(result["semantics"]["fermionic_parity_superselection_enforced"])
        self.assertEqual(result["correlation_hierarchy"]["max_order_computed"], 2)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["hyperedges"][0]["port_semantics"], "directed")
        self.assertEqual(result["hyperedges"][0]["overlapping_ports"], ["mode:0", "mode:1"])
        self.assertEqual(len(result["entanglement_hyperedges"]), 1)
        self.assertEqual(result["entanglement_hyperedges"][0]["metadata"]["relationship_type"], "entanglement_candidate")
        self.assertEqual(result["entanglement_hyperedges"][0]["metadata"]["partition"]["subsystem_modes"], [0])
        projected = result["partial_configuration_projection"]["nodes"]
        self.assertNotEqual(projected[0]["id"], projected[1]["id"])
        self.assertEqual(projected[0]["projected_position3d"], projected[1]["projected_position3d"])
        self.assertEqual(projected[0]["position3d"], projected[0]["individual_position3d"])
        self.assertNotEqual(projected[0]["position3d"], projected[1]["position3d"])
        self.assertNotEqual(projected[0]["individual_position3d"], projected[1]["individual_position3d"])
        self.assertTrue(result["partial_configuration_projection"]["preserves_individual_positions"])

    def test_many_body_endpoint_accepts_mixed_density_matrix_without_false_entanglement_claim(self):
        result = many_body({
            "n_modes": 2,
            "density_matrix": [
                [0.25, 0, 0, 0],
                [0, 0.25, 0, 0],
                [0, 0, 0.25, 0],
                [0, 0, 0, 0.25],
            ],
            "x_observable": "momentum",
            "y_observable": "energy",
            "mode_momenta": [-1, 1],
            "mode_labels": [
                {"n": 1, "l": 0, "ml": 0, "ms": "+1/2"},
                {"n": 1, "l": 0, "ml": 0, "ms": "-1/2"},
            ],
            "partial_keys": ["n", "l", "ml"],
            "collective_sets": [{"id": "spin-pair", "modes": [0]}],
            "parity_superselection": False,
        })
        self.assertEqual(result["state_kind"], "mixed")
        self.assertNotIn("statevector", result)
        self.assertEqual(len(result["density_matrix"]), 4)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertIsNotNone(result["partial_configuration_groups"][0]["coincident_position"])
        self.assertEqual(result["correlation_hierarchy"]["state_kind"], "mixed")
        self.assertFalse(result["collective_overlaps"][0]["entangled_across_declared_cut"])
        self.assertIsNone(result["collective_overlaps"][0]["collective_position"])
        self.assertEqual(
            result["collective_overlaps"][0]["entanglement"]["mixed_state_separability_diagnostic"]["status"],
            "ppt_separable_2x2",
        )
        self.assertEqual(result["entanglement_hyperedges"], [])
        self.assertAlmostEqual(result["physical_invariants"]["state_norm"], 1.0)
        self.assertAlmostEqual(result["physical_invariants"]["particle_number_expectation"], 1.0)

    def test_invalid_input_returns_422(self):
        with self.assertRaises(HTTPException) as raised:
            evolve({"n_modes": 1})
        self.assertEqual(raised.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
