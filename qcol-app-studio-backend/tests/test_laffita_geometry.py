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
        self.assertAlmostEqual(candidate[0][1], 2 * np.sqrt(3))
        pair = result["pairwise_amplitude_relations"][0]
        self.assertAlmostEqual(pair["delta_amplitude_modulus"], 0.0)
        self.assertAlmostEqual(pair["delta_probability"], 0.0)
        self.assertAlmostEqual(pair["relative_phase_difference"], np.pi / 2)
        self.assertAlmostEqual(pair["constructive_interference_probability"], 2.0)
        self.assertAlmostEqual(pair["destructive_interference_probability"], 2.0)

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

    def test_candidate_metric_rejects_nonpositive_scales(self):
        space = LaffitaSpace(nodes=(LaffitaNode("a", 0, 0, 1),))
        with self.assertRaises(ValueError):
            analyze_laffita_geometry(
                space,
                metric_scales={"s_o1": 0, "s_o2": 1, "s_amplitude": 1},
            )


if __name__ == "__main__":
    unittest.main()
