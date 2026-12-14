import unittest

from qcol.laffita_invariants import compare_laffita_snapshots


class LaffitaInvariantComparisonTests(unittest.TestCase):
    def test_distinguishes_physical_invariants_from_changing_geometry(self):
        snapshots = [
            {
                "physical_invariants": {
                    "state_norm": 1.0, "particle_number_expectation": 1.0,
                    "energy_expectation": -0.25,
                },
                "topology_invariants": {
                    "vertex_count": 3, "underlying_edge_count": 3,
                    "connected_component_count": 1, "cycle_rank_beta_1": 1,
                    "euler_characteristic": 0,
                },
                "geometric_invariants": {
                    "polygons": [{"area": 0.5, "perimeter": 3.4}],
                },
            },
            {
                "physical_invariants": {
                    "state_norm": 1.0, "particle_number_expectation": 1.0,
                    "energy_expectation": -0.25,
                },
                "topology_invariants": {
                    "vertex_count": 3, "underlying_edge_count": 3,
                    "connected_component_count": 1, "cycle_rank_beta_1": 1,
                    "euler_characteristic": 0,
                },
                "geometric_invariants": {
                    "polygons": [{"area": 0.7, "perimeter": 3.8}],
                },
            },
        ]
        report = compare_laffita_snapshots(snapshots)
        self.assertEqual(report["physical"]["state_norm"]["status"], "invariant")
        self.assertEqual(report["topological"]["cycle_rank_beta_1"]["status"], "invariant")
        self.assertEqual(report["geometric"]["total_polygon_area"]["status"], "variant")
        self.assertEqual(report["geometric"]["total_polygon_perimeter"]["status"], "variant")

    def test_hypergraph_port_invariants_are_compared(self):
        snapshots = [
            {"topology_invariants": {
                "hyperedge_count": 2, "input_port_count": 1,
                "output_port_count": 1, "bidirectional_hyperedge_count": 1,
            }},
            {"topology_invariants": {
                "hyperedge_count": 2, "input_port_count": 1,
                "output_port_count": 1, "bidirectional_hyperedge_count": 1,
            }},
        ]
        report = compare_laffita_snapshots(snapshots)
        self.assertEqual(report["topological"]["hyperedge_count"]["status"], "invariant")
        self.assertEqual(report["topological"]["input_port_count"]["status"], "invariant")

    def test_natural_occupation_spectrum_is_compared_componentwise(self):
        report = compare_laffita_snapshots([
            {"quantum_invariants": {"natural_occupation_spectrum": [0.0, 1.0]}},
            {"quantum_invariants": {"natural_occupation_spectrum": [0.0, 1.0]}},
        ])
        self.assertEqual(report["quantum"]["natural_occupation_spectrum"]["status"], "invariant")
        variant = compare_laffita_snapshots([
            {"quantum_invariants": {"natural_occupation_spectrum": [0.0, 1.0]}},
            {"quantum_invariants": {"natural_occupation_spectrum": [0.2, 0.8]}},
        ])
        self.assertEqual(variant["quantum"]["natural_occupation_spectrum"]["status"], "variant")

    def test_planar_and_nonplanar_area_metrics_are_not_conflated(self):
        report = compare_laffita_snapshots([
            {"geometric_invariants": {"polygons": [
                {"area": 2.0, "area_kind": "planar_polygon_area",
                 "perimeter": 4.0, "planarity_residual": 0.0},
            ]}},
            {"geometric_invariants": {"polygons": [
                {"area": 3.0, "area_kind": "oriented_vector_area_norm_for_nonplanar_cycle",
                 "perimeter": 5.0, "planarity_residual": 0.2},
            ]}},
        ])
        self.assertEqual(report["geometric"]["total_planar_polygon_area"]["values"], [2.0, 0.0])
        self.assertEqual(report["geometric"]["total_nonplanar_vector_area_norm"]["values"], [0.0, 3.0])
        self.assertEqual(report["geometric"]["maximum_polygon_planarity_residual"]["status"], "variant")

    def test_missing_data_is_not_misreported_as_invariant(self):
        report = compare_laffita_snapshots([
            {"physical_invariants": {"state_norm": 1.0}},
            {"physical_invariants": {}},
        ])
        self.assertEqual(report["physical"]["state_norm"]["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
