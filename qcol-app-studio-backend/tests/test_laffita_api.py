import unittest

from fastapi import HTTPException

from qcol.laffita_api import evolve


class LaffitaApiTests(unittest.TestCase):
    def test_static_evolution_endpoint_returns_basis_amplitude_frames(self):
        result = evolve({
            "n_modes": 1,
            "initial_state": [1, 0],
            "hamiltonian": [[0, 1], [1, 0]],
            "times": [0.0, 0.1, 0.2],
            "x_observable": "basis_index",
            "y_observable": "energy",
        })
        self.assertEqual(result["engine"], "Espacio de Laffita")
        self.assertEqual(result["frame_count"], 3)
        self.assertEqual(
            result["amplitude_semantics"],
            "complex_probability_amplitude_in_selected_basis",
        )
        self.assertAlmostEqual(
            sum(node["probability"] for node in result["frames"][1]["nodes"]),
            1.0,
            places=9,
        )

    def test_time_dependent_endpoint_interpolates_hermitian_samples(self):
        result = evolve({
            "n_modes": 1,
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

    def test_invalid_input_returns_422(self):
        with self.assertRaises(HTTPException) as raised:
            evolve({"n_modes": 1})
        self.assertEqual(raised.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
