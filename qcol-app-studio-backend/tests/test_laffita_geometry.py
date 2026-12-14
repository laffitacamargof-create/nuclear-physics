import unittest
import numpy as np

from qcol.laffita_geometry import analyze_laffita_geometry
from qcol.laffita_space import LaffitaNode, LaffitaSpace


class LaffitaGeometryTests(unittest.TestCase):
    def test_complex_amplitude_metric_and_interference_are_reported_separately(self):
        space = LaffitaSpace(nodes=(
            LaffitaNode("a", 0, 0, 1, 0),
            LaffitaNode("b", 3, 4, 0, 1),
        ))
        result = analyze_laffita_geometry(
            space,
            metric_scales={"s_o1": 3, "s_o2": 4, "s_amplitude": 1, "length_scale": 2},
        )
        candidate = result["candidate_complex_amplitude_metric"]["distance_matrix"]
        self.assertAlmostEqual(candidate[0][1], 4.0)
        self.assertEqual(result["candidate_complex_amplitude_metric"]["metric_axioms"]["status"], "metric")
        pair = result["pairwise_amplitude_relations"][0]
        self.assertAlmostEqual(pair["delta_amplitude_modulus"], 0.0)
        self.assertAlmostEqual(pair["delta_probability"], 0.0)
        self.assertAlmostEqual(pair["relative_phase_difference"], np.pi / 2)
        self.assertAlmostEqual(pair["constructive_interference_probability"], 2.0)
        self.assertAlmostEqual(pair["destructive_interference_probability"], 2.0)

    def test_correlation_candidate_metric_uses_occupations_and_coherence(self):
        space = LaffitaSpace(nodes=(
            LaffitaNode("a", 0, 0, 0.5, metadata={
                "mode_index": 0, "occupation_probability": 0.25,
                "coherence_row": [{"mode": 1, "real": 0.1, "imag": 0.2}],
            }),
            LaffitaNode("b", 1, 2, np.sqrt(0.75), metadata={
                "mode_index": 1, "occupation_probability": 0.75,
                "coherence_row": [{"mode": 0, "real": 0.1, "imag": -0.2}],
            }),
        ))
        result = analyze_laffita_geometry(
            space,
            correlation_metric_scales={
                "s_o1": 1, "s_o2": 1, "s_occupation": 1, "s_coherence": 1,
            },
        )
        metric = result["candidate_correlation_metric"]
        self.assertTrue(metric["available"])
        expected = np.sqrt(1 + 4 + (0.5 - np.sqrt(0.75))**2 + 0.05)
        self.assertAlmostEqual(metric["distance_matrix"][0][1], expected)

    def test_candidate_correlation_distance_is_not_assumed_to_be_a_metric(self):
        root_two = np.sqrt(0.5)
        space = LaffitaSpace(nodes=(
            LaffitaNode("a", 0, 0, root_two, metadata={
                "mode_index": 0, "occupation_probability": 0.5,
                "coherence_row": [{"mode": 2, "real": 0.5, "imag": 0.0}],
            }),
            LaffitaNode("b", 0, 0, root_two, metadata={
                "mode_index": 1, "occupation_probability": 0.5,
                "coherence_row": [],
            }),
            LaffitaNode("c", 0, 0, root_two, metadata={
                "mode_index": 2, "occupation_probability": 0.5,
                "coherence_row": [{"mode": 0, "real": 0.5, "imag": 0.0}],
            }),
        ))
        result = analyze_laffita_geometry(
            space,
            correlation_metric_scales={
                "s_o1": 1, "s_o2": 1, "s_occupation": 1, "s_coherence": 1,
            },
        )
        report = result["candidate_correlation_metric"]["metric_axioms"]
        self.assertEqual(report["status"], "not_metric")
        self.assertFalse(report["axioms"]["triangle_inequality"])
        self.assertGreater(report["diagnostics"]["maximum_triangle_violation"], 0.0)

    def test_euclidean_gram_and_affine_rank(self):
        space = LaffitaSpace(nodes=(
            LaffitaNode("a", 0, 0, 0),
            LaffitaNode("b", 1, 0, 0),
            LaffitaNode("c", 0, 1, 0),
        ))
        result = analyze_laffita_geometry(space)
        self.assertEqual(result["euclidean"]["affine_rank"], 2)
        self.assertAlmostEqual(result["euclidean"]["pairwise_distance_matrix"][0][1], 1.0)
        self.assertEqual(len(result["euclidean"]["gram_matrix"]), 3)

    def test_complex_metric_is_withheld_when_mode_phase_is_undetermined(self):
        space = LaffitaSpace(nodes=(
            LaffitaNode("a", 0, 0, 0.5, metadata={"amplitude_phase_known": True}),
            LaffitaNode("b", 1, 0, 0.5, metadata={"amplitude_phase_known": False}),
        ))
        result = analyze_laffita_geometry(
            space,
            metric_scales={"s_o1": 1, "s_o2": 1, "s_amplitude": 1},
        )
        metric = result["candidate_complex_amplitude_metric"]
        self.assertFalse(metric["available"])
        self.assertIsNone(metric["distance_matrix"])
        self.assertIsNone(result["pairwise_amplitude_relations"][0]["delta_amplitude"])
        self.assertIsNone(result["pairwise_amplitude_relations"][0]["constructive_interference_probability"])

    def test_candidate_metric_rejects_nonpositive_scales(self):
        space = LaffitaSpace(nodes=(LaffitaNode("a", 0, 0, 1),))
        with self.assertRaises(ValueError):
            analyze_laffita_geometry(
                space,
                metric_scales={"s_o1": 0, "s_o2": 1, "s_amplitude": 1},
            )


if __name__ == "__main__":
    unittest.main()
