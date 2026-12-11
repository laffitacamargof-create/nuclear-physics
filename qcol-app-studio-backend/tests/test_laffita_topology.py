import unittest

from qcol.laffita_space import LaffitaCoupling, LaffitaNode, LaffitaSpace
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

    def test_components_and_cycle_rank(self):
        self.assertEqual(len(connected_components(self.space)), 2)
        self.assertEqual(cycle_rank(self.space), 2)
        inv = topology_invariants(self.space)
        self.assertEqual(inv["vertex_count"], 5)
        self.assertEqual(inv["undirected_edge_count"], 5)
        self.assertEqual(inv["cycle_rank_beta_1"], 2)

    def test_enumerates_simple_cycles_from_edges_only(self):
        cycles = enumerate_simple_cycles(self.space)
        self.assertEqual(len(cycles), 2)
        self.assertTrue(all(self.space.polygon_is_supported_by_graph(p) for p in cycles))

    def test_builds_polygon_copy_without_mutating_original(self):
        generated = with_generated_polygons(self.space)
        self.assertEqual(len(generated.polygons), 2)
        self.assertEqual(len(self.space.polygons), 0)

    def test_validates_user_paths(self):
        chain = build_chains_from_paths(self.space, [("a", "b", "c")])[0]
        self.assertEqual(chain.nodes, ("a", "b", "c"))
        with self.assertRaises(ValueError):
            build_chains_from_paths(self.space, [("a", "isolated")])


if __name__ == "__main__":
    unittest.main()
