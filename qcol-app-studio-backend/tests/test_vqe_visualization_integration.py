import json
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from qcol.api import app, set_run_manager_for_testing
from qcol.run_manager import RunManager
from qcol.ui_service import GROUND_STATE_TASK_LABEL, build_request


class CompletedVqeVisualizationApiIntegrationTests(unittest.TestCase):
    def test_real_jw_vqe_run_publishes_one_cached_visualization_projection(self):
        request = build_request(
            backend_label="IBM (target; Phase 5 adapter)",
            model_family_label="General spin-orbital representation",
            run_mode_label="VQE — external COBYLA loop",
            shots=512,
            max_evaluations=12,
            energy_tolerance=1e-5,
            seed=41,
            initial_parameters_text="",
            acceptance_abs_floor=1e-8,
            fermion_problem="",
            epsilon_text="0,1",
            n_levels=4,
            pairing_strength=0.5,
            n_particles=1,
            n_pairs=1,
            fermion_energy_unit="MeV",
            oscillator_problem="",
            oscillator_n_modes=2,
            oscillator_omega_text="1",
            oscillator_coupling_text="0",
            oscillator_kappa_text="0",
            oscillator_energy_unit="MeV",
            custom_route_label="Guided occupation-coupling model (no-code)",
            guided_model_name="unused VQE fixture",
            guided_n_modes=2,
            guided_onsite_text="0,1",
            guided_couplings_text="0,1,0.2",
            guided_energy_offset=0.0,
            guided_energy_unit="MeV",
            custom_matrix_text="",
            custom_pauli_text="",
            custom_n_qubits=2,
            custom_ansatz_layers=1,
            custom_energy_unit="MeV",
            spin_n_modes=4,
            spin_particle_species="neutron",
            spin_mode_labels_text="neutron|a|m=+1/2\nneutron|a|m=-1/2\nneutron|b|m=+1/2\nneutron|b|m=-1/2",
            spin_one_body_terms_text="0,0,0.0\n1,1,0.0\n2,2,1.0\n3,3,1.0\n0,2,0.2\n2,0,0.2\n1,3,0.2\n3,1,0.2",
            spin_two_body_terms_text="0,1,0,1,0.3",
            spin_target_particle_number=2,
            spin_initial_occupied_modes_text="0,1",
            spin_ansatz_layers=1,
            spin_declared_symmetries_text="particle_number",
            spin_coefficient_convention="explicit_operator_coefficient",
            spin_energy_unit="MeV",
            task_label=GROUND_STATE_TASK_LABEL,
        )
        with tempfile.TemporaryDirectory(prefix="rfl-vqe-api-") as directory:
            manager = RunManager(evidence_root=Path(directory) / "evidence")
            set_run_manager_for_testing(manager)
            try:
                with TestClient(app) as client:
                    created = client.post("/runs", json=request)
                    self.assertEqual(created.status_code, 202, created.text)
                    run_id = created.json()["run_id"]
                    self.assertTrue(run_id.startswith("run-"))

                    deadline = time.monotonic() + 120.0
                    snapshot = None
                    while time.monotonic() < deadline:
                        response = client.get(f"/runs/{run_id}")
                        self.assertEqual(response.status_code, 200, response.text)
                        snapshot = response.json()
                        if snapshot["status"] in {"failed", "cancelled"}:
                            self.fail("VQE execution did not complete: " + json.dumps(snapshot.get("failure"), default=str))
                        if snapshot["status"] == "completed" and snapshot.get("visualization") is not None:
                            break
                        time.sleep(0.1)
                    else:
                        self.fail("Timed out waiting for a completed VQE visualization projection.")

                    projection_response = client.get(f"/runs/{run_id}/visualization")
                    self.assertEqual(projection_response.status_code, 200, projection_response.text)
                    projection = projection_response.json()
                    self.assertTrue(projection.get("available"), projection.get("reason"))
                    self.assertEqual(projection["run_id"], run_id)
                    self.assertEqual(projection["schema_version"], "qsv-physics/1.1")
                    self.assertEqual(projection["graph_type"], "mode")
                    self.assertEqual(projection["vertex_semantics"], "independent_fermionic_field_modes")
                    self.assertEqual(len(projection["nodes"]), 4)
                    self.assertEqual(snapshot["visualization"], projection)
                    self.assertEqual(snapshot["result"]["task_id"], "ground_state_energy")
                    self.assertEqual(snapshot["result"]["run_mode"], "vqe")
            finally:
                set_run_manager_for_testing(None)


if __name__ == "__main__":
    unittest.main()
