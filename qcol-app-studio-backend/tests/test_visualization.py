from types import SimpleNamespace
import unittest

import cirq
import numpy as np
from openfermion import QubitOperator

from qcol.mappings import get_mapping_plugin
from qcol.models.general_spin_orbital.policies import _visualization_observables
from qcol.visualization import (
    _cirq_statevector_index,
    _openfermion_matrix_index,
    _declared_mode_momenta,
    _occupation_momentum,
    _declared_observable_matrices,
    _build_state_representations,
    build_visualization_payload,
    build_operator_visualization_payload,
)


def test_cirq_and_openfermion_basis_indices_share_mode_zero_msb_order():
    occupied_modes = (0, 2)
    assert _cirq_statevector_index(occupied_modes, 4) == 10
    assert _openfermion_matrix_index(occupied_modes, 4) == 10


def test_visualization_projection_uses_vqe_circuit_and_mapped_hamiltonian():
    q0, q1 = cirq.LineQubit.range(2)
    artifact = SimpleNamespace(
        artifact_id="artifact-test",
        model_id="fermion.general_spin_orbital",
        mapping="jordan_wigner.v1",
        n_qubits=2,
        parameter_symbols=(),
        ansatz_template=cirq.Circuit(cirq.X(q0)),
        hamiltonian_payload=QubitOperator("Z0", 1.0),
        units={"energy": "MeV"},
        provenance={
            "quantum_realization": {
                "initial_state": {"occupied_indices": [0]},
                "mapping_metadata": {
                    "mode_labels": [
                        {"index": 0, "metadata": {"momentum": -2.0}},
                        {"index": 1, "metadata": {"momentum": 3.0}},
                    ],
                    "momentum_unit": "MeV/c",
                },
            },
        },
        crosscheck_payloads={
            "visualization_observables": {
                "spin_projection": {
                    "operator": QubitOperator("Z0", 1.0),
                    "label": "Proyección de espín",
                    "unit": "hbar",
                },
            },
        },
    )
    result = SimpleNamespace(
        task_id="ground_state_energy",
        final_parameters=(),
        reconstructed_energy=-1.0,
    )
    record = SimpleNamespace(
        run_id="run-visual-test",
        status="completed",
        artifact=artifact,
        result=result,
    )

    payload = build_visualization_payload(record)

    assert payload["available"] is True
    assert payload["run_id"] == "run-visual-test"
    assert payload["n_qubits"] == 2
    assert payload["sector"]["particle_number"] == 1
    assert np.isclose(payload["state_norm"], 1.0)
    assert np.isclose(payload["sector_probability"], 1.0)
    assert np.isclose(payload["statevector_energy"], -1.0)
    assert payload["n_modes"] == 2
    assert payload["mode_count"] == 2
    assert len(payload["statevector"]) == 4
    assert len(payload["hamiltonian"]) == 4
    assert len(payload["hamiltonian"][0]) == 4
    assert np.isclose(
        sum(item["real"]**2 + item["imag"]**2 for item in payload["statevector"]),
        1.0,
    )
    assert len(payload["mode_labels"]) == 2
    assert payload["mode_labels"][0]["momentum"] == -2.0
    occupied = next(node for node in payload["fock_configuration_nodes"] if node["bitstring"] == "10")
    empty = next(node for node in payload["fock_configuration_nodes"] if node["bitstring"] == "01")
    assert np.isclose(occupied["amplitude"]["real"], 1.0)
    assert np.isclose(occupied["amplitude"]["imag"], 0.0)
    assert np.isclose(occupied["energy"], -1.0)
    assert np.isclose(empty["energy"], 1.0)
    assert np.isclose(occupied["momentum"], -2.0)
    assert np.isclose(occupied["observables"]["spin_projection"], -1.0)
    assert payload["coordinate_spaces"]["default_x"] == "momentum"
    assert any(item["id"] == "observable:spin_projection" for item in payload["coordinate_spaces"]["y"])
    representations = {item["id"]: item for item in payload["state_representations"]}
    assert {"position", "momentum", "energy", "spin_projection"} <= set(representations)
    momentum_nodes = representations["momentum"]["nodes"]
    assert np.isclose(sum(abs(node["amplitude"]["real"] + 1j * node["amplitude"]["imag"]) ** 2 for node in momentum_nodes), 1.0)
    assert max(abs(node["amplitude"]["real"] + 1j * node["amplitude"]["imag"]) for node in momentum_nodes) > 0.999
    assert any(item["id"] == "spin_projection" for item in payload["state_observable_spaces"])
    for representation in payload["state_representations"]:
        probabilities = [
            abs(node["amplitude"]["real"] + 1j * node["amplitude"]["imag"]) ** 2
            for node in representation["nodes"]
        ]
        assert np.isclose(sum(probabilities), 1.0)
    assert payload["default_state_space"] == "mode:" + payload["fermionic_mode_geometry"]["default_representation"]


def test_declared_mode_momenta_are_summed_only_from_explicit_metadata():
    metadata = {
        "mode_labels": [
            {"index": 0, "metadata": {"momentum": -1.5}},
            {"index": 1, "metadata": {"momentum": 0.25}},
            {"index": 2, "metadata": {"momentum": 2.0}},
        ],
    }
    values = _declared_mode_momenta(metadata, 3)
    assert values == (-1.5, 0.25, 2.0)
    shuffled = {"mode_labels": list(reversed(metadata["mode_labels"]))}
    assert _declared_mode_momenta(shuffled, 3) == values
    assert np.isclose(_occupation_momentum((0, 2), values), 0.5)


def test_momentum_is_unavailable_when_any_mode_lacks_a_declared_value():
    metadata = {
        "mode_labels": [
            {"index": 0, "metadata": {"momentum": 1.0}},
            {"index": 1, "metadata": {}},
        ],
    }
    assert _declared_mode_momenta(metadata, 2) is None
    assert _occupation_momentum((0,), None) is None


def test_model_declared_hermitian_observable_is_exposed_as_basis_coordinate():
    artifact = SimpleNamespace(
        crosscheck_payloads={"visualization_observables": {
            "spin_projection": {
                "operator": QubitOperator("Z0", 1.0),
                "label": "Proyección de espín",
                "unit": "hbar",
            },
        }},
    )
    operators = _declared_observable_matrices(artifact, 2)
    assert "spin_projection" in operators
    matrix = operators["spin_projection"]["matrix"]
    assert np.isclose(matrix[0, 0].real, 1.0)
    assert np.isclose(matrix[2, 2].real, -1.0)



class TestWavefunctionBasisRepresentations(unittest.TestCase):
    def test_full_vqe_projection_keeps_state_energy_and_observable_indices_consistent(self):
        q0, q1 = cirq.LineQubit.range(2)
        artifact = SimpleNamespace(
            artifact_id="artifact-unittest",
            model_id="fermion.general_spin_orbital",
            mapping="jordan_wigner.v1",
            n_qubits=2,
            parameter_symbols=(),
            ansatz_template=cirq.Circuit(cirq.X(q0)),
            hamiltonian_payload=QubitOperator("Z0", 1.0),
            units={"energy": "MeV"},
            provenance={"quantum_realization": {
                "initial_state": {"occupied_indices": [0]},
                "mapping_metadata": {"mode_labels": [
                    {"index": 0, "metadata": {"momentum": -2.0}},
                    {"index": 1, "metadata": {"momentum": 3.0}},
                ], "momentum_unit": "MeV/c"},
            }},
            crosscheck_payloads={"visualization_observables": {
                "spin_projection": {"operator": QubitOperator("Z0", 1.0), "label": "Spin", "unit": "hbar"},
            }},
        )
        result = SimpleNamespace(task_id="ground_state_energy", final_parameters=(), reconstructed_energy=-1.0)
        record = SimpleNamespace(run_id="basis-order-run", status="completed", artifact=artifact, result=result)
        payload = build_visualization_payload(record)
        self.assertTrue(payload["available"], payload.get("reason"))
        mode_geometry = payload["fermionic_mode_geometry"]
        self.assertEqual(mode_geometry["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(mode_geometry["mode_count"], 2)
        self.assertEqual(len(mode_geometry["representations"][0]["nodes"]), 2)
        mode_node = mode_geometry["representations"][0]["nodes"][0]
        self.assertIn("o1", mode_node)
        self.assertIn("o2", mode_node)
        self.assertIn("position3d", mode_node)
        self.assertEqual(mode_node["metadata"]["amplitude_kind"], "sqrt_mode_occupation")
        self.assertFalse(mode_node["metadata"]["amplitude_phase_known"])
        self.assertIn("space", mode_geometry["representations"][0])
        self.assertTrue(mode_geometry["free_hamiltonian_verified"])
        occupied = next(node for node in payload["fock_configuration_nodes"] if node["bitstring"] == "10")
        empty = next(node for node in payload["fock_configuration_nodes"] if node["bitstring"] == "01")
        self.assertAlmostEqual(occupied["energy"], -1.0)
        self.assertAlmostEqual(empty["energy"], 1.0)
        self.assertAlmostEqual(occupied["momentum"], -2.0)
        self.assertAlmostEqual(occupied["amplitude"]["real"], 1.0)
        self.assertEqual(payload["state_representations"][0]["id"], "occupation")
        self.assertEqual(payload["default_state_space"], "mode:" + mode_geometry["default_representation"])
        self.assertEqual(payload["state_representations"][0]["nodes"][0]["id"], "00")
        self.assertEqual(len(payload["state_representations"][0]["nodes"]), 4)

    def test_openfermion_sparse_operator_uses_mode_zero_as_most_significant_bit(self):
        matrices = _declared_observable_matrices(
            SimpleNamespace(visualization_observables={"z0": QubitOperator("Z0", 1.0)}),
            2,
        )
        matrix = matrices["z0"]["matrix"]
        self.assertAlmostEqual(matrix[2, 2].real, -1.0)
        self.assertAlmostEqual(matrix[1, 1].real, 1.0)
        self.assertEqual(_openfermion_matrix_index((0,), 2), 2)
        self.assertEqual(_cirq_statevector_index((0,), 2), 2)

    def test_general_fermion_mode_metadata_builds_momentum_position_and_spin_operators(self):
        modes = (
            SimpleNamespace(index=0, projection="orbital-a", metadata={"momentum": -1.0, "position": 0.0, "spin_projection": "+1/2"}),
            SimpleNamespace(index=1, projection="orbital-b", metadata={"momentum": 1.0, "position": 1.0, "spin_projection": "-1/2"}),
        )
        spin_instance = SimpleNamespace(mode_labels=modes, n_modes=2)
        operators = _visualization_observables(
            spin_instance,
            get_mapping_plugin("jordan_wigner.v1"),
        )
        self.assertEqual(set(operators), {"momentum", "position", "spin_projection"})
        matrices = _declared_observable_matrices(
            SimpleNamespace(visualization_observables=operators),
            2,
        )
        self.assertEqual(set(matrices), set(operators))
        self.assertAlmostEqual(matrices["spin_projection"]["matrix"][1, 1].real, -0.5)
        self.assertAlmostEqual(matrices["spin_projection"]["matrix"][2, 2].real, 0.5)

    def test_position_momentum_energy_and_spin_bases_preserve_state_norm(self):
        statevector = np.zeros(4, dtype=np.complex128)
        statevector[1] = 1.0
        hamiltonian = np.diag([0.0, -1.0, 1.0, 0.0]).astype(np.complex128)
        spin_matrix = np.diag([0.0, -1.0, 1.0, 0.0]).astype(np.complex128)
        observables = {
            "spin_projection": {
                "matrix": spin_matrix,
                "label": "Proyección de espín",
                "unit": "hbar",
            },
        }
        representations, spaces = _build_state_representations(
            statevector,
            (1, 2),
            ((0,), (1,)),
            2,
            hamiltonian,
            observables,
            (-2.0, 3.0),
            "MeV/c",
            "MeV",
        )
        by_id = {item["id"]: item for item in representations}
        self.assertTrue({"occupation", "momentum", "energy", "spin_projection"} <= set(by_id))
        self.assertNotIn("position", by_id)
        self.assertTrue(any(item["id"] == "spin_projection" for item in spaces))
        for representation in representations:
            probability = sum(
                abs(complex(node["amplitude"]["real"], node["amplitude"]["imag"])) ** 2
                for node in representation["nodes"]
            )
            self.assertAlmostEqual(probability, 1.0, places=10)
        self.assertIn("couplings", by_id["occupation"])
        self.assertIn("cycles", by_id["occupation"])
        momentum = by_id["momentum"]["nodes"]
        self.assertAlmostEqual(momentum[0]["basis_eigenvalue"], -2.0)
        self.assertAlmostEqual(abs(complex(momentum[0]["amplitude"]["real"], momentum[0]["amplitude"]["imag"])), 1.0)
        self.assertAlmostEqual(abs(complex(momentum[1]["amplitude"]["real"], momentum[1]["amplitude"]["imag"])), 0.0)


class FermionicOperatorVisualizationTests(unittest.TestCase):
    def test_annihilation_rebuilds_mode_geometry_from_the_transformed_state(self):
        q0, q1 = cirq.LineQubit.range(2)
        artifact = SimpleNamespace(
            artifact_id="operator-artifact",
            model_id="fermion.general_spin_orbital",
            mapping="jordan_wigner.v1",
            n_qubits=2,
            parameter_symbols=(),
            ansatz_template=cirq.Circuit(cirq.X(q0)),
            hamiltonian_payload=QubitOperator("Z0", 1.0),
            units={"energy": "MeV"},
            provenance={"quantum_realization": {
                "initial_state": {"occupied_indices": [0]},
                "mapping_metadata": {"mode_labels": [
                    {"index": 0, "metadata": {"momentum": -2.0}},
                    {"index": 1, "metadata": {"momentum": 3.0}},
                ], "momentum_unit": "MeV/c"},
            }},
        )
        result = SimpleNamespace(
            task_id="ground_state_energy",
            final_parameters=(),
            reconstructed_energy=-1.0,
        )
        record = SimpleNamespace(
            run_id="operator-transform-run",
            status="completed",
            artifact=artifact,
            result=result,
        )
        transformed = build_operator_visualization_payload(
            record, [{"type": "annihilate", "mode": 0}]
        )
        geometry = transformed["fermionic_mode_geometry"]
        self.assertEqual(transformed["stateKind"], "operator_transformed")
        self.assertEqual(transformed["n_modes"], 2)
        self.assertEqual(len(transformed["statevector"]), 4)
        self.assertAlmostEqual(transformed["statevector"][0]["real"], 1.0)
        self.assertEqual(len(transformed["hamiltonian"]), 4)
        self.assertEqual(transformed["fock_occupation_lattice"]["active_particle_sectors"], [0])
        self.assertEqual(len(transformed["nodes"]), 2)
        self.assertEqual(transformed["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(transformed["fock_configuration_nodes"]), 4)
        vacuum = next(node for node in transformed["fock_configuration_nodes"] if node["bitstring"] == "00")
        self.assertAlmostEqual(vacuum["probability"], 1.0)
        self.assertEqual(transformed["operator_transition"]["particle_number_before"], 1.0)
        self.assertAlmostEqual(transformed["operator_transition"]["particle_number_after"], 0.0)
        self.assertAlmostEqual(transformed["operator_transition"]["particle_number_change"], -1.0)
        self.assertAlmostEqual(transformed["operator_transition"]["fermion_parity_before"], -1.0)
        self.assertAlmostEqual(transformed["operator_transition"]["fermion_parity_after"], 1.0)
        self.assertAlmostEqual(transformed["operator_transition"]["fermion_parity_change"], 2.0)
        self.assertTrue(all(node["amplitude"]["real"] == 0.0 for node in geometry["representations"][0]["nodes"]))

    def test_transfer_reconfigures_modes_without_changing_particle_number(self):
        q0, q1 = cirq.LineQubit.range(2)
        artifact = SimpleNamespace(
            artifact_id="operator-transfer-artifact",
            model_id="fermion.general_spin_orbital",
            mapping="jordan_wigner.v1",
            n_qubits=2,
            parameter_symbols=(),
            ansatz_template=cirq.Circuit(cirq.X(q0)),
            hamiltonian_payload=QubitOperator("Z0", 1.0),
            units={"energy": "MeV"},
            provenance={"quantum_realization": {
                "initial_state": {"occupied_indices": [0]},
                "mapping_metadata": {"mode_labels": [
                    {"index": 0, "metadata": {"momentum": -2.0}},
                    {"index": 1, "metadata": {"momentum": 3.0}},
                ], "momentum_unit": "MeV/c"},
            }},
        )
        record = SimpleNamespace(
            run_id="operator-transfer-run",
            status="completed",
            artifact=artifact,
            result=SimpleNamespace(task_id="ground_state_energy", final_parameters=(), reconstructed_energy=-1.0),
        )
        transformed = build_operator_visualization_payload(
            record, [{"type": "transfer", "source_mode": 0, "target_mode": 1}]
        )
        geometry = transformed["fermionic_mode_geometry"]
        self.assertAlmostEqual(transformed["operator_transition"]["particle_number_after"], 1.0)
        self.assertAlmostEqual(transformed["operator_transition"]["fermion_parity_change"], 0.0)
        self.assertEqual(transformed["fock_occupation_lattice"]["active_particle_sectors"], [1])
        self.assertEqual(len(transformed["nodes"]), 2)
        self.assertEqual(len(transformed["fock_configuration_nodes"]), 4)
        moved_node = next(node for node in transformed["fock_configuration_nodes"] if node["bitstring"] == "01")
        self.assertAlmostEqual(moved_node["probability"], 1.0)
        nodes = geometry["representations"][0]["nodes"]
        self.assertAlmostEqual(nodes[0]["occupation_probability"], 0.0)
        self.assertAlmostEqual(nodes[1]["occupation_probability"], 1.0)
