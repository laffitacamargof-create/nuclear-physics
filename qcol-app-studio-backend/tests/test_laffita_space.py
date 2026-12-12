import json
import unittest

from qcol.laffita_space import (
    LaffitaChain, LaffitaCoupling, LaffitaNode, LaffitaPolygon,
    LaffitaHyperedge, LaffitaSpace, from_fermionic_fock_lattice,
)


class TestLaffitaSpace(unittest.TestCase):
    def triangle(self):
        nodes = (
            LaffitaNode("a", 0, 0, 1),
            LaffitaNode("b", 1, 0, 0, 1),
            LaffitaNode("c", 0, 1, -1),
        )
        edges = (
            LaffitaCoupling("a", "b", 2, 1),
            LaffitaCoupling("b", "c", 1),
            LaffitaCoupling("c", "a", 1),
        )
        return LaffitaSpace(
            nodes, edges,
            chains=(LaffitaChain("open", ("a", "b", "c")),),
            polygons=(LaffitaPolygon("face", ("a", "b", "c")),),
        )

    def test_complex_amplitude_retains_phase_and_probability(self):
        node = LaffitaNode("x", 2, 3, 0, 1)
        self.assertEqual(node.position3d, (2.0, 3.0, 1.0))
        self.assertAlmostEqual(node.probability, 1.0)
        self.assertAlmostEqual(node.phase, 1.57079632679, places=8)
        serialized = LaffitaSpace((node,)).to_dict()["nodes"][0]
        self.assertEqual(serialized["R"][2], {"real": 0.0, "imag": 1.0})
        self.assertEqual(serialized["o1"], 2.0)
        self.assertEqual(serialized["o2"], 3.0)
        self.assertEqual(serialized["R_components"]["A"]["imag"], 1.0)
        self.assertAlmostEqual(serialized["probability"], 1.0)

    def test_edges_are_explicit_not_proximity_inferred(self):
        space = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 0.01, 0, 1))
        )
        self.assertFalse(space.is_coupled("a", "b"))
        self.assertEqual(space.edge_vector("a", "b"), (0.01, 0.0, 0.0))

    def test_edge_displacement_preserves_complex_amplitude_difference(self):
        space = LaffitaSpace((
            LaffitaNode("a", 0, 0, 1, 0),
            LaffitaNode("b", 2, 3, 0, 1),
        ))
        exact = space.edge_vector("a", "b")
        rendered = space.rendered_edge_vector("a", "b")
        self.assertEqual(exact, (2.0, 3.0, -1 + 1j))
        self.assertAlmostEqual(rendered[2], 0.0)
        serialized = space.to_dict()["nodes"]
        self.assertEqual(len(serialized), 2)

    def test_independent_hyperedge_input_output_semantics(self):
        vertices = ("a", "b", "c")
        cases = (
            ((), (), "bidirectional"),
            (("a",), (), "input_only"),
            ((), ("b",), "output_only"),
            (("a", "b"), ("b", "c"), "directed"),
        )
        for index, (inputs, outputs, expected) in enumerate(cases):
            edge = LaffitaHyperedge(
                f"h{index}", vertices, inputs=inputs, outputs=outputs
            )
            self.assertEqual(edge.port_semantics, expected)
        overlap = LaffitaHyperedge(
            "overlap", vertices, inputs=("a", "b"), outputs=("b", "c")
        )
        self.assertEqual(overlap.overlapping_ports, ("b",))

    def test_complex_geometry_serialization_is_json_safe(self):
        space = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0, 1)),
            (LaffitaCoupling("a", "b", 1, 1),),
        )
        encoded = json.dumps(space.to_dict())
        self.assertIn('"imag": 1.0', encoded)
        self.assertIn('"rendered_displacement"', encoded)

    def test_chain_and_polygon_graph_support(self):
        space = self.triangle()
        self.assertTrue(space.chain_is_supported_by_graph(space.chains[0]))
        self.assertTrue(space.polygon_is_supported_by_graph(space.polygons[0]))

    def test_polygon_area_and_perimeter_in_3d(self):
        space = self.triangle()
        polygon = space.polygons[0]
        self.assertAlmostEqual(space.polygon_area(polygon), 0.5)
        self.assertAlmostEqual(space.polygon_triangulated_surface_area(polygon), 0.5)
        self.assertAlmostEqual(space.polygon_perimeter(polygon), 2 + 2 ** 0.5)

    def test_nonplanar_polygon_reports_vector_area_not_planar_area(self):
        nodes = (
            LaffitaNode("a", 0, 0, 0),
            LaffitaNode("b", 1, 0, 0),
            LaffitaNode("c", 1, 1, 1),
            LaffitaNode("d", 0, 1, 0),
        )
        edges = tuple(
            LaffitaCoupling(a, b, 1)
            for a, b in (("a", "b"), ("b", "c"), ("c", "d"), ("d", "a"))
        )
        polygon = LaffitaPolygon("warped", ("a", "b", "c", "d"))
        space = LaffitaSpace(nodes, edges, polygons=(polygon,))
        self.assertFalse(space.polygon_is_planar(polygon))
        serialized = space.to_dict()["polygons"][0]
        self.assertEqual(serialized["area_kind"], "oriented_vector_area_norm_for_nonplanar_cycle")
        self.assertEqual(serialized["triangulation_rule"], "fan_from_first_vertex")
        self.assertGreater(serialized["triangulated_surface_area"], serialized["area"])
        self.assertGreater(serialized["planarity_residual"], 0.0)

    def test_polygon_rejected_when_boundary_not_coupled(self):
        space = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 1),
             LaffitaNode("c", 0, 1, 1)),
            (LaffitaCoupling("a", "b"), LaffitaCoupling("b", "c")),
            polygons=(LaffitaPolygon("p", ("a", "b", "c")),),
        )
        with self.assertRaises(ValueError):
            space.polygon_area(space.polygons[0])

    def test_fock_adapter_uses_explicit_observables_and_couplings(self):
        lattice = {
            "nodes": [
                {"id": "00", "amplitude": {"real": 1, "imag": 0},
                 "observables": {"x": 0, "y": 1}, "occupation": [],
                 "particle_number": 0},
                {"id": "10", "amplitude": {"real": 0, "imag": 1},
                 "observables": {"x": 1, "y": 0}, "occupation": [0],
                 "particle_number": 1},
            ],
            "couplings": [
                {"source": "00", "target": "10",
                 "value": {"real": 0, "imag": -2}, "label": "H"}
            ],
            "hyperedges": [{
                "id": "process", "vertices": ["00", "10"],
                "inputs": ["00"], "outputs": ["10"],
            }],
        }
        space = from_fermionic_fock_lattice(
            lattice, x_observable="x", y_observable="y"
        )
        self.assertEqual(len(space.nodes), 2)
        self.assertTrue(space.is_coupled("00", "10"))
        self.assertAlmostEqual(space.couplings[0].magnitude, 2)
        self.assertAlmostEqual(space.nodes[1].probability, 1)
        self.assertEqual(space.hyperedges[0].port_semantics, "directed")


if __name__ == "__main__":
    unittest.main()
