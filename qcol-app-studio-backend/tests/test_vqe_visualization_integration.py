import json
import tempfile
import time
from threading import Event
from types import SimpleNamespace
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from qcol.api import app, set_run_manager_for_testing
from qcol.run_manager import RunManager
from qcol.ui_service import GROUND_STATE_TASK_LABEL, build_request


class CompletedVqeVisualizationApiIntegrationTests(unittest.TestCase):
    def _request(self, *, two_body_terms, declare_momenta):
        request = build_request(
            backend_label="IBM (target; Phase 5 adapter)",
            model_family_label="General spin-orbital representation",
            run_mode_label="VQE — external COBYLA loop",
            shots=512,
            max_evaluations=16,
            energy_tolerance=0.002,
            seed=41,
            initial_parameters_text="",
            acceptance_abs_floor=0.03,
            fermion_problem="",
            epsilon_text="0,1",
            n_levels=4,
            pairing_strength=0.5,
            n_particles=2,
            n_pairs=1,
            fermion_energy_unit="MeV",
            oscillator_problem="",
            oscillator_n_modes=4,
            oscillator_omega_text="1",
            oscillator_coupling_text="0",
            oscillator_kappa_text="0",
            oscillator_energy_unit="MeV",
            custom_route_label="Guided occupation-coupling model (no-code)",
            guided_model_name="unused VQE fixture",
            guided_n_modes=4,
            guided_onsite_text="0,1,1,1",
            guided_couplings_text="0,1,0.2",
            guided_energy_offset=0.0,
            guided_energy_unit="MeV",
            custom_matrix_text="",
            custom_pauli_text="",
            custom_n_qubits=4,
            custom_ansatz_layers=1,
            custom_energy_unit="MeV",
            spin_n_modes=4,
            spin_particle_species="neutron",
            spin_mode_labels_text=(
                "neutron|a|m=+1/2\nneutron|a|m=-1/2\n"
                "neutron|b|m=+1/2\nneutron|b|m=-1/2"
            ),
            spin_one_body_terms_text=(
                "0,0,0.0\n1,1,0.2\n2,2,1.0\n3,3,1.2\n"
                "0,2,0.15\n2,0,0.15\n1,3,-0.10\n3,1,-0.10"
            ),
            spin_two_body_terms_text=two_body_terms,
            spin_target_particle_number=2,
            spin_initial_occupied_modes_text="0,1",
            spin_ansatz_layers=1,
            spin_declared_symmetries_text="particle_number",
            spin_coefficient_convention="explicit_operator_coefficient",
            spin_energy_unit="MeV",
            task_label=GROUND_STATE_TASK_LABEL,
        )
        if declare_momenta:
            request["parameters"]["mode_labels"] = [
                {"index": 0, "species": "neutron", "orbital": "a", "projection": "m=+1/2", "metadata": {"momentum": -1.5}},
                {"index": 1, "species": "neutron", "orbital": "a", "projection": "m=-1/2", "metadata": {"momentum": -0.5}},
                {"index": 2, "species": "neutron", "orbital": "b", "projection": "m=+1/2", "metadata": {"momentum": 0.5}},
                {"index": 3, "species": "neutron", "orbital": "b", "projection": "m=-1/2", "metadata": {"momentum": 1.5}},
            ]
            request["parameters"]["momentum_unit"] = "MeV/c"
        return request

    def _execute_and_get_projection(self, request):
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
                    self.assertEqual(projection["run_id"], run_id)
                    self.assertEqual(projection["schema_version"], "qsv-physics/1.1")
                    self.assertEqual(snapshot["visualization"], projection)
                    self.assertEqual(snapshot["result"]["task_id"], "ground_state_energy")
                    self.assertEqual(snapshot["result"]["run_mode"], "vqe")
                    return snapshot, projection
            finally:
                set_run_manager_for_testing(None)

    def test_four_mode_jw_vqe_projects_only_with_declared_physical_momenta(self):
        request = self._request(two_body_terms="", declare_momenta=True)
        snapshot, projection = self._execute_and_get_projection(request)

        self.assertTrue(projection.get("available"), projection.get("reason"))
        self.assertEqual(projection["graph_type"], "mode")
        self.assertEqual(projection["vertex_semantics"], "independent_fermionic_field_modes")
        self.assertEqual(len(projection["nodes"]), 4)
        self.assertEqual(projection["coordinate_spaces"]["default_x"], "momentum")
        self.assertEqual(projection["coordinate_spaces"]["default_y"], "energy")
        self.assertEqual(snapshot["result"]["run_mode"], "vqe")

    def test_four_mode_interacting_vqe_does_not_fabricate_undeclared_axes(self):
        interaction = (
            "0,1,0,1,0.08\n0,2,0,2,0.08\n0,3,0,3,0.08\n"
            "1,2,1,2,0.08\n1,3,1,3,0.08\n2,3,2,3,0.08"
        )
        request = self._request(two_body_terms=interaction, declare_momenta=False)
        _, projection = self._execute_and_get_projection(request)

        self.assertFalse(projection.get("available"))
        self.assertIn("no declared default physical X/Y observables", projection.get("reason", ""))
        self.assertFalse(projection.get("nodes"), "unavailable physical axes must not be replaced by fabricated graph coordinates")


    def test_cancelled_run_is_terminal_only_after_interrupted_evidence_is_written(self):
        with tempfile.TemporaryDirectory(prefix="rfl-cancel-api-") as directory:
            started = Event()
            def cancellable_stream(request, *, run_id, cancellation_token):
                started.set()
                while not cancellation_token.cancelled:
                    time.sleep(0.005)
                yield SimpleNamespace(
                    state=None, artifact=None, event=None, done=False,
                    cancelled=True, error=None, failure=None, result=None
                )

            manager = RunManager(evidence_root=Path(directory) / "evidence", stream_factory=cancellable_stream)
            set_run_manager_for_testing(manager)
            try:
                with TestClient(app) as client:
                    created = client.post("/runs", json=self._request(two_body_terms="", declare_momenta=True))
                    self.assertEqual(created.status_code, 202, created.text)
                    run_id = created.json()["run_id"]
                    self.assertTrue(started.wait(5), "run worker did not start")
                    cancellation = client.post(f"/runs/{run_id}/cancel", json={"reason": "browser-resilience-test"})
                    self.assertEqual(cancellation.status_code, 202, cancellation.text)
                    deadline = time.monotonic() + 5
                    snapshot = None
                    while time.monotonic() < deadline:
                        response = client.get(f"/runs/{run_id}")
                        self.assertEqual(response.status_code, 200, response.text)
                        snapshot = response.json()
                        if snapshot["status"] == "cancelled":
                            break
                        time.sleep(0.01)
                    self.assertIsNotNone(snapshot)
                    self.assertEqual(snapshot["status"], "cancelled")
                    self.assertTrue(snapshot["evidence_available"], "terminal cancellation must include interrupted evidence")
                    evidence = client.get(f"/runs/{run_id}/evidence")
                    self.assertEqual(evidence.status_code, 200, evidence.headers)
                    self.assertTrue(evidence.content.startswith(b"PK"), "interrupted evidence must be a ZIP archive")
                    repeated = client.post(f"/runs/{run_id}/cancel", json={"reason": "duplicate-cancel"})
                    self.assertEqual(repeated.status_code, 202, repeated.text)
                    self.assertEqual(repeated.json()["status"], "cancelled")
            finally:
                set_run_manager_for_testing(None)

if __name__ == "__main__":
    unittest.main()
