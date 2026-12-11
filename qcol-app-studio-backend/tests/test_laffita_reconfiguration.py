import unittest

from qcol.laffita_space import LaffitaCoupling, LaffitaHyperedge, LaffitaNode, LaffitaSpace
from qcol.laffita_reconfiguration import (
    compose_reconfigurations,
    identity_reconfiguration,
    inverse_reconfiguration,
    reconfigure_space,
)


class LaffitaReconfigurationTests(unittest.TestCase):
    def setUp(self):
        self.s0 = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0)),
            (LaffitaCoupling("a", "b", 1),),
        )
        self.s1 = LaffitaSpace(
            (LaffitaNode("a", 2, 0, 0, 1), LaffitaNode("b", 1, 3, 0.5)),
            (LaffitaCoupling("a", "b", 1),),
        )
        self.s2 = LaffitaSpace(
            (LaffitaNode("a", 3, 1, -1), LaffitaNode("b", 2, 3, 0.5)),
            (LaffitaCoupling("a", "b", 1), LaffitaCoupling("b", "a", 2)),
        )

    def test_identity_reconfiguration(self):
        identity = identity_reconfiguration(self.s0)
        self.assertTrue(identity.is_identity)
        self.assertTrue(identity.topology_preserving)

    def test_reconfiguration_records_complex_amplitude_and_probability_changes(self):
        transition = reconfigure_space(self.s0, self.s1)
        node = next(item for item in transition.node_maps if item.node_id == "a")
        self.assertEqual(node.delta_o1, 2)
        self.assertEqual(node.delta_amplitude_real, -1)
        self.assertEqual(node.delta_amplitude_imag, 1)
        self.assertEqual(node.delta_probability, 0)
        self.assertTrue(transition.topology_preserving)

    def test_inverse_and_composition_laws(self):
        first = reconfigure_space(self.s0, self.s1)
        second = reconfigure_space(self.s1, self.s2)
        composed = compose_reconfigurations(first, second)
        direct = reconfigure_space(self.s0, self.s2)
        self.assertEqual(composed.source_signature, direct.source_signature)
        self.assertEqual(composed.target_signature, direct.target_signature)
        self.assertEqual(
            composed.node_maps[0].delta_amplitude_real,
            direct.node_maps[0].delta_amplitude_real,
        )
        inverse = inverse_reconfiguration(first)
        round_trip = compose_reconfigurations(first, inverse)
        self.assertEqual(round_trip.source_signature, round_trip.target_signature)
        self.assertTrue(round_trip.is_identity)

    def test_reconfiguration_tracks_hyperedge_port_changes(self):
        source = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0)),
            hyperedges=(LaffitaHyperedge("process", ("a", "b")),),
        )
        target = LaffitaSpace(
            (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0)),
            hyperedges=(LaffitaHyperedge("process", ("a", "b"), inputs=("a",), outputs=("b",)),),
        )
        transition = reconfigure_space(source, target)
        self.assertTrue(transition.topology_preserving)
        self.assertEqual(len(transition.added_hyperedges), 0)
        self.assertEqual(len(transition.removed_hyperedges), 0)
        self.assertEqual(len(transition.hyperedge_port_changes), 1)
        self.assertTrue(
            compose_reconfigurations(transition, inverse_reconfiguration(transition)).is_identity
        )

    def test_edge_orientation_change_does_not_change_incidence_topology(self):
        nodes = (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0))
        source = LaffitaSpace(nodes, (LaffitaCoupling("a", "b", directed=True),))
        target = LaffitaSpace(nodes, (LaffitaCoupling("b", "a", directed=True),))
        transition = reconfigure_space(source, target)
        self.assertTrue(transition.topology_preserving)
        self.assertEqual(len(transition.coupling_direction_changes), 1)
        self.assertTrue(
            compose_reconfigurations(transition, inverse_reconfiguration(transition)).is_identity
        )

    def test_coupling_weight_change_is_not_mistaken_for_topology_change(self):
        nodes = (LaffitaNode("a", 0, 0, 1), LaffitaNode("b", 1, 0, 0))
        source = LaffitaSpace(nodes, (LaffitaCoupling("a", "b", 1),))
        target = LaffitaSpace(nodes, (LaffitaCoupling("a", "b", 2, 1),))
        transition = reconfigure_space(source, target)
        self.assertTrue(transition.topology_preserving)
        self.assertEqual(len(transition.coupling_weight_changes), 1)
        round_trip = compose_reconfigurations(
            transition, inverse_reconfiguration(transition)
        )
        self.assertTrue(round_trip.is_identity)

    def test_basis_change_is_not_a_node_reconfiguration(self):
        nodes = (LaffitaNode("n0", 0, 0, 1),)
        source = LaffitaSpace(nodes, metadata={"basis_id": "position"})
        target = LaffitaSpace(nodes, metadata={"basis_id": "momentum"})
        with self.assertRaisesRegex(ValueError, "basis change"):
            reconfigure_space(source, target)

    def test_composition_rejects_nonmatching_intermediate_space(self):
        first = reconfigure_space(self.s0, self.s1)
        wrong = reconfigure_space(self.s2, self.s0)
        with self.assertRaises(ValueError):
            compose_reconfigurations(first, wrong)

    def test_basis_identity_change_is_not_silently_allowed(self):
        changed_basis = LaffitaSpace((LaffitaNode("other", 0, 0, 1),))
        with self.assertRaises(ValueError):
            reconfigure_space(self.s0, changed_basis)


if __name__ == "__main__":
    unittest.main()
