import unittest

from qcol.laffita_space import LaffitaCoupling, LaffitaHyperedge, LaffitaNode, LaffitaSpace
from qcol.laffita_topology import (
    build_chains_from_paths, connected_components, cycle_rank,
    enumerate_simple_cycles, topology_invariants, with_generated_polygons,
)


class LaffitaTopologyTests(unittest.TestCase):
    def setUp(self):
        self.space = LaffitaSpace(
            nodes=tuple(LaffitaNode(key, *coords, 0.5) for key, coords in {
                "a": (0, 0), "b": (1, 0), "c": (1, 1), "d": (0, 1),
                "isolated": (4, 4),
            }.items()),
            couplings=(
                LaffitaCoupling("a", "b"), LaffitaCoupling("b", "c"),
                LaffitaCoupling("c", "a"), LaffitaCoupling("c", "d"),
                LaffitaCoupling("d", "a"),
            ),
        )

    def test_cycle_phase_is_gauge_invariant_under_local_mode_rephasing(self):
        import cmath
        from qcol.laffita_topology import cycle_phase_invariants
        from qcol.laffita_space import LaffitaCoupling, LaffitaNode, LaffitaSpace

        theta = [0.2, -0.7, 1.1]
        edges = (
            LaffitaCoupling("a", "b", *(
                cmath.exp(1j * (theta[1] - theta[0])).real,
                cmath.exp(1j * (theta[1] - theta[0])).imag,
            )),
            LaffitaCoupling("b", "c", *(
                cmath.exp(1j * (theta[2] - theta[1])).real,
                cmath.exp(1j * (theta[2] - theta[1])).imag,
            )),
            LaffitaCoupling("a", "c", *(
                cmath.exp(1j * (theta[2] - theta[0])).real,
                cmath.exp(1j * (theta[2] - theta[0])).imag,
            )),
        )
        space = LaffitaSpace(
            nodes=tuple(LaffitaNode(key, 0, 0, 0) for key in ("a", "b", "c")),
            couplings=edges,
        )
        phases = cycle_phase_invariants(space)
        self.assertEqual(len(phases), 1)
        self.assertTrue(phases[0]["defined"])
        self.assertAlmostEqual(phases[0]["cycle_phase_radians"], 0.0, places=9)

    def test_components_and_cycle_rank(self):
        self.assertEqual(len(connected_components(self.space)), 2)
        self.assertEqual(cycle_rank(self.space), 2)
        inv = topology_invariants(self.space)
        self.assertEqual(inv["vertex_count"], 5)
        self.assertEqual(inv["underlying_edge_count"], 5)
        self.assertEqual(inv["cycle_rank_beta_1"], 2)

    def test_hypergraph_incidence_invariants_are_separate(self):
        from qcol.laffita_topology import hypergraph_invariants
        space = LaffitaSpace(
            nodes=tuple(LaffitaNode(key, i, 0, 0.5) for i, key in enumerate("abc")),
            hyperedges=(
                LaffitaHyperedge("h1", ("a", "b"), inputs=("a",)),
                LaffitaHyperedge("h2", ("b", "c"), outputs=("c",)),
            ),
        )
        values = hypergraph_invariants(space)
        self.assertEqual(values["hyperedge_count"], 2)
        self.assertEqual(values["hyperedge_incidence_count"], 4)
        self.assertEqual(values["hypergraph_component_count"], 1)
        self.assertEqual(values["hypergraph_cycle_rank_beta_1"], 0)
        self.assertEqual(values["input_only_hyperedge_count"], 1)
        self.assertEqual(values["output_only_hyperedge_count"], 1)

    def test_topology_separates_structural_relations_from_active_coefficients(self):
        space = LaffitaSpace(
            nodes=tuple(LaffitaNode(key, i, 0, 0.5) for i, key in enumerate("abc")),
            couplings=(
                LaffitaCoupling("a", "b", weight_real=0.0, active=False),
                LaffitaCoupling("b", "c", weight_real=0.5, active=True),
            ),
            hyperedges=(
                LaffitaHyperedge("h0", ("a", "b"), weight_real=0.0, active=False),
                LaffitaHyperedge("h1", ("b", "c"), weight_real=0.5, active=True),
            ),
        )
        result = topology_invariants(space)
        self.assertEqual(result["underlying_edge_count"], 2)
        self.assertEqual(result["active_edge_count"], 1)
        self.assertEqual(result["inactive_structural_edge_count"], 1)
        self.assertEqual(result["hyperedge_count"], 2)
        self.assertEqual(result["active_hyperedge_count"], 1)
        self.assertEqual(result["inactive_structural_hyperedge_count"], 1)

    def test_enumerates_all_simple_cycles_from_edges_only(self):
        cycles = enumerate_simple_cycles(self.space)
        # The graph contains two triangles and their outer quadrilateral.
        self.assertEqual(len(cycles), 3)
        self.assertTrue(all(self.space.polygon_is_supported_by_graph(p) for p in cycles))

    def test_builds_polygon_copy_without_mutating_original(self):
        generated = with_generated_polygons(self.space)
        self.assertEqual(len(generated.polygons), 3)
        self.assertEqual(len(self.space.polygons), 0)

    def test_dense_directed_graph_cycle_enumeration_obeys_hard_cap(self):
        from itertools import combinations
        nodes = tuple(LaffitaNode(str(index), float(index), 0.0, 0.5) for index in range(10))
        edges = tuple(
            LaffitaCoupling(str(source), str(target), directed=True)
            for source, target in combinations(range(10), 2)
        ) + tuple(
            LaffitaCoupling(str(target), str(source), directed=True)
            for source, target in combinations(range(9), 2)
        )
        dense = LaffitaSpace(nodes=nodes, couplings=edges)
        cycles = enumerate_simple_cycles(dense, max_cycles=100)
        self.assertEqual(len(cycles), 100)
        self.assertTrue(all(len(cycle.vertices) >= 3 for cycle in cycles))
        self.assertEqual(len(connected_components(dense)), 1)

    def test_cycle_enumerator_rejects_nonpositive_cap(self):
        with self.assertRaises(ValueError):
            enumerate_simple_cycles(self.space, max_cycles=0)

    def test_validates_user_paths(self):
        chain = build_chains_from_paths(self.space, [("a", "b", "c")])[0]
        self.assertEqual(chain.nodes, ("a", "b", "c"))
        with self.assertRaises(ValueError):
            build_chains_from_paths(self.space, [("a", "isolated")])

    def test_directed_chain_and_cycle_orientation_are_preserved(self):
        directed = LaffitaSpace(
            nodes=tuple(LaffitaNode(key, i, 0, 0.5) for i, key in enumerate("abc")),
            couplings=(
                LaffitaCoupling("a", "b", directed=True),
                LaffitaCoupling("b", "c", directed=True),
                LaffitaCoupling("c", "a", directed=True),
            ),
        )
        self.assertEqual(
            build_chains_from_paths(directed, [("a", "b", "c")])[0].nodes,
            ("a", "b", "c"),
        )
        with self.assertRaises(ValueError):
            build_chains_from_paths(directed, [("b", "a")])
        cycles = enumerate_simple_cycles(directed)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0].vertices, ("a", "b", "c"))
        self.assertEqual(cycle_rank(directed), 1)


if __name__ == "__main__":
    unittest.main()
