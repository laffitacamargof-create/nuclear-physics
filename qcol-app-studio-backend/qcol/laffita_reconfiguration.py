"""Algebra of reconfigurations between Espacio de Laffita configurations.

The transition separates incidence topology from orientation and port semantics.
It is a groupoid: configurations are objects, basis-preserving transitions are
morphisms, and composition is defined only for matching intermediate objects.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any

from .laffita_space import LaffitaSpace


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def space_signature(space: LaffitaSpace) -> str:
    """Stable content signature; excludes display-only name."""
    payload = space.to_dict()
    payload.pop("name", None)
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class NodeReconfiguration:
    node_id: str
    source_o1: float
    source_o2: float
    source_amplitude_real: float
    source_amplitude_imag: float
    target_o1: float
    target_o2: float
    target_amplitude_real: float
    target_amplitude_imag: float

    @property
    def delta_o1(self) -> float:
        return self.target_o1 - self.source_o1

    @property
    def delta_o2(self) -> float:
        return self.target_o2 - self.source_o2

    @property
    def delta_amplitude_real(self) -> float:
        return self.target_amplitude_real - self.source_amplitude_real

    @property
    def delta_amplitude_imag(self) -> float:
        return self.target_amplitude_imag - self.source_amplitude_imag

    @property
    def delta_probability(self) -> float:
        source = complex(self.source_amplitude_real, self.source_amplitude_imag)
        target = complex(self.target_amplitude_real, self.target_amplitude_imag)
        return abs(target) ** 2 - abs(source) ** 2

    @property
    def delta_rendered_z(self) -> float:
        source = complex(self.source_amplitude_real, self.source_amplitude_imag)
        target = complex(self.target_amplitude_real, self.target_amplitude_imag)
        return abs(target) - abs(source)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "source_R": [self.source_o1, self.source_o2, {
                "real": self.source_amplitude_real, "imag": self.source_amplitude_imag,
            }],
            "target_R": [self.target_o1, self.target_o2, {
                "real": self.target_amplitude_real, "imag": self.target_amplitude_imag,
            }],
            "delta_O1": self.delta_o1,
            "delta_O2": self.delta_o2,
            "delta_A": {
                "real": self.delta_amplitude_real,
                "imag": self.delta_amplitude_imag,
            },
            "delta_probability": self.delta_probability,
            "delta_rendered_Z": self.delta_rendered_z,
        }


@dataclass(frozen=True)
class LaffitaReconfiguration:
    source_signature: str
    target_signature: str
    node_maps: tuple[NodeReconfiguration, ...]
    added_couplings: tuple[tuple[str, str], ...]
    removed_couplings: tuple[tuple[str, str], ...]
    topology_preserving: bool
    coupling_direction_changes: tuple[tuple[Any, ...], ...] = ()
    coupling_weight_changes: tuple[tuple[Any, ...], ...] = ()
    added_hyperedges: tuple[tuple[Any, ...], ...] = ()
    removed_hyperedges: tuple[tuple[Any, ...], ...] = ()
    hyperedge_port_changes: tuple[tuple[Any, ...], ...] = ()
    hyperedge_weight_changes: tuple[tuple[Any, ...], ...] = ()

    @property
    def is_identity(self) -> bool:
        return (
            self.source_signature == self.target_signature
            and not self.added_couplings and not self.removed_couplings
            and not self.coupling_direction_changes
            and not self.coupling_weight_changes
            and not self.added_hyperedges and not self.removed_hyperedges
            and not self.hyperedge_port_changes
            and not self.hyperedge_weight_changes
            and all(
                item.delta_o1 == 0 and item.delta_o2 == 0
                and item.delta_amplitude_real == 0
                and item.delta_amplitude_imag == 0
                for item in self.node_maps
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "algebra": "LaffitaReconfigurationGroupoid/1.0",
            "source_signature": self.source_signature,
            "target_signature": self.target_signature,
            "node_count": len(self.node_maps),
            "node_maps": [item.to_dict() for item in self.node_maps],
            "added_couplings": [list(item) for item in self.added_couplings],
            "removed_couplings": [list(item) for item in self.removed_couplings],
            "coupling_direction_changes": [list(item) for item in self.coupling_direction_changes],
            "coupling_weight_changes": [list(item) for item in self.coupling_weight_changes],
            "added_hyperedges": [list(item) for item in self.added_hyperedges],
            "removed_hyperedges": [list(item) for item in self.removed_hyperedges],
            "hyperedge_port_changes": [list(item) for item in self.hyperedge_port_changes],
            "hyperedge_weight_changes": [list(item) for item in self.hyperedge_weight_changes],
            "topology_preserving": self.topology_preserving,
            "identity": self.is_identity,
        }


def _coupling_key(edge: Any) -> tuple[str, str]:
    """Underlying incidence key; arrow direction is not part of topology."""
    return tuple(sorted((edge.source, edge.target)))


def _coupling_orientation(edge: Any) -> tuple[bool, tuple[str, str] | None]:
    return (
        bool(edge.directed),
        (edge.source, edge.target) if edge.directed else None,
    )


def _hyperedge_key(edge: Any) -> tuple[Any, ...]:
    """Hyperedge incidence identity; port roles are tracked separately."""
    return (edge.id, tuple(sorted(edge.vertices)))


def _hyperedge_ports(edge: Any) -> tuple[tuple[str, ...], tuple[str, ...]]:
    return tuple(sorted(edge.inputs)), tuple(sorted(edge.outputs))


def reconfigure_space(source: LaffitaSpace, target: LaffitaSpace) -> LaffitaReconfiguration:
    """Compare two configurations over the same identified basis vertices."""
    source_basis = source.metadata.get("basis_id")
    target_basis = target.metadata.get("basis_id")
    if source_basis != target_basis and (source_basis is not None or target_basis is not None):
        raise ValueError(
            "A basis change is not a node reconfiguration; use the explicit "
            "fermionic basis-transformation map."
        )
    source_nodes, target_nodes = source.node_index, target.node_index
    if set(source_nodes) != set(target_nodes):
        raise ValueError(
            "A basis-preserving reconfiguration requires identical node identities; "
            "use an explicit basis transformation for a changed basis."
        )
    node_maps = tuple(
        NodeReconfiguration(
            node_id=node_id,
            source_o1=source_nodes[node_id].o1,
            source_o2=source_nodes[node_id].o2,
            source_amplitude_real=source_nodes[node_id].amplitude.real,
            source_amplitude_imag=source_nodes[node_id].amplitude.imag,
            target_o1=target_nodes[node_id].o1,
            target_o2=target_nodes[node_id].o2,
            target_amplitude_real=target_nodes[node_id].amplitude.real,
            target_amplitude_imag=target_nodes[node_id].amplitude.imag,
        )
        for node_id in sorted(source_nodes)
    )

    old_edges = {_coupling_key(edge): edge for edge in source.couplings}
    new_edges = {_coupling_key(edge): edge for edge in target.couplings}
    old_edge_keys, new_edge_keys = set(old_edges), set(new_edges)
    added_edges = tuple(sorted(new_edge_keys - old_edge_keys))
    removed_edges = tuple(sorted(old_edge_keys - new_edge_keys))
    direction_changes = []
    for key in sorted(old_edge_keys & new_edge_keys):
        old_orientation = _coupling_orientation(old_edges[key])
        new_orientation = _coupling_orientation(new_edges[key])
        if old_orientation != new_orientation:
            direction_changes.append((key, *old_orientation, *new_orientation))

    weight_changes = []
    for key in sorted(old_edge_keys & new_edge_keys):
        old_weight = (old_edges[key].weight.real, old_edges[key].weight.imag)
        new_weight = (new_edges[key].weight.real, new_edges[key].weight.imag)
        if old_weight != new_weight:
            weight_changes.append((key, *old_weight, *new_weight))

    old_hyperedges = {_hyperedge_key(edge): edge for edge in source.hyperedges}
    new_hyperedges = {_hyperedge_key(edge): edge for edge in target.hyperedges}
    old_hyperedge_keys, new_hyperedge_keys = set(old_hyperedges), set(new_hyperedges)
    added_hyperedges = tuple(sorted(new_hyperedge_keys - old_hyperedge_keys))
    removed_hyperedges = tuple(sorted(old_hyperedge_keys - new_hyperedge_keys))
    port_changes = []
    for key in sorted(old_hyperedge_keys & new_hyperedge_keys):
        old_ports = _hyperedge_ports(old_hyperedges[key])
        new_ports = _hyperedge_ports(new_hyperedges[key])
        if old_ports != new_ports:
            port_changes.append((key, *old_ports, *new_ports))

    hyperedge_weight_changes = []
    for key in sorted(old_hyperedge_keys & new_hyperedge_keys):
        old_weight = (old_hyperedges[key].weight.real, old_hyperedges[key].weight.imag)
        new_weight = (new_hyperedges[key].weight.real, new_hyperedges[key].weight.imag)
        if old_weight != new_weight:
            hyperedge_weight_changes.append((key, *old_weight, *new_weight))

    return LaffitaReconfiguration(
        source_signature=space_signature(source),
        target_signature=space_signature(target),
        node_maps=node_maps,
        added_couplings=added_edges,
        removed_couplings=removed_edges,
        coupling_direction_changes=tuple(direction_changes),
        coupling_weight_changes=tuple(weight_changes),
        added_hyperedges=added_hyperedges,
        removed_hyperedges=removed_hyperedges,
        hyperedge_port_changes=tuple(port_changes),
        hyperedge_weight_changes=tuple(hyperedge_weight_changes),
        topology_preserving=not added_edges and not removed_edges and not added_hyperedges and not removed_hyperedges,
    )


def identity_reconfiguration(space: LaffitaSpace) -> LaffitaReconfiguration:
    return reconfigure_space(space, space)


def inverse_reconfiguration(transition: LaffitaReconfiguration) -> LaffitaReconfiguration:
    """Return the inverse morphism, swapping source and target data."""
    inverse_nodes = tuple(
        NodeReconfiguration(
            node_id=item.node_id,
            source_o1=item.target_o1,
            source_o2=item.target_o2,
            source_amplitude_real=item.target_amplitude_real,
            source_amplitude_imag=item.target_amplitude_imag,
            target_o1=item.source_o1,
            target_o2=item.source_o2,
            target_amplitude_real=item.source_amplitude_real,
            target_amplitude_imag=item.source_amplitude_imag,
        )
        for item in transition.node_maps
    )
    direction_changes = tuple(
        (key, target_directed, target_orientation, source_directed, source_orientation)
        for key, source_directed, source_orientation, target_directed, target_orientation
        in transition.coupling_direction_changes
    )
    weight_changes = tuple(
        (key, target_real, target_imag, source_real, source_imag)
        for key, source_real, source_imag, target_real, target_imag
        in transition.coupling_weight_changes
    )
    port_changes = tuple(
        (key, target_inputs, target_outputs, source_inputs, source_outputs)
        for key, source_inputs, source_outputs, target_inputs, target_outputs
        in transition.hyperedge_port_changes
    )
    hyperedge_weight_changes = tuple(
        (key, target_real, target_imag, source_real, source_imag)
        for key, source_real, source_imag, target_real, target_imag
        in transition.hyperedge_weight_changes
    )
    return LaffitaReconfiguration(
        source_signature=transition.target_signature,
        target_signature=transition.source_signature,
        node_maps=inverse_nodes,
        added_couplings=transition.removed_couplings,
        removed_couplings=transition.added_couplings,
        coupling_direction_changes=direction_changes,
        coupling_weight_changes=weight_changes,
        added_hyperedges=transition.removed_hyperedges,
        removed_hyperedges=transition.added_hyperedges,
        hyperedge_port_changes=port_changes,
        hyperedge_weight_changes=hyperedge_weight_changes,
        topology_preserving=transition.topology_preserving,
    )


def _compose_changes(first_changes, second_changes):
    first = {item[0]: item for item in first_changes}
    second = {item[0]: item for item in second_changes}
    result = []
    for key in sorted(set(first) | set(second)):
        a, b = first.get(key), second.get(key)
        source = a[1:3] if a is not None else b[1:3]
        target = b[3:5] if b is not None else a[3:5]
        if source != target:
            result.append((key, *source, *target))
    return tuple(result)


def compose_reconfigurations(
    first: LaffitaReconfiguration,
    second: LaffitaReconfiguration,
) -> LaffitaReconfiguration:
    """Compose S0→S1 and S1→S2 into S0→S2."""
    if first.target_signature != second.source_signature:
        raise ValueError("Reconfiguration composition requires matching intermediate spaces.")
    first_nodes = {item.node_id: item for item in first.node_maps}
    second_nodes = {item.node_id: item for item in second.node_maps}
    if set(first_nodes) != set(second_nodes):
        raise ValueError("Composed reconfigurations must preserve the same basis vertex set.")
    node_maps = tuple(
        NodeReconfiguration(
            node_id=node_id,
            source_o1=first_nodes[node_id].source_o1,
            source_o2=first_nodes[node_id].source_o2,
            source_amplitude_real=first_nodes[node_id].source_amplitude_real,
            source_amplitude_imag=first_nodes[node_id].source_amplitude_imag,
            target_o1=second_nodes[node_id].target_o1,
            target_o2=second_nodes[node_id].target_o2,
            target_amplitude_real=second_nodes[node_id].target_amplitude_real,
            target_amplitude_imag=second_nodes[node_id].target_amplitude_imag,
        )
        for node_id in sorted(first_nodes)
    )
    added_edges = (set(first.added_couplings) - set(second.removed_couplings)) | set(second.added_couplings)
    removed_edges = (set(first.removed_couplings) - set(second.added_couplings)) | set(second.removed_couplings)
    added_edges -= removed_edges
    added_hyperedges = (set(first.added_hyperedges) - set(second.removed_hyperedges)) | set(second.added_hyperedges)
    removed_hyperedges = (set(first.removed_hyperedges) - set(second.added_hyperedges)) | set(second.removed_hyperedges)
    added_hyperedges -= removed_hyperedges
    direction_changes = _compose_changes(
        first.coupling_direction_changes, second.coupling_direction_changes
    )
    port_changes = _compose_changes(
        first.hyperedge_port_changes, second.hyperedge_port_changes
    )
    weight_changes = _compose_changes(
        first.coupling_weight_changes, second.coupling_weight_changes
    )
    hyperedge_weight_changes = _compose_changes(
        first.hyperedge_weight_changes, second.hyperedge_weight_changes
    )
    return LaffitaReconfiguration(
        source_signature=first.source_signature,
        target_signature=second.target_signature,
        node_maps=node_maps,
        added_couplings=tuple(sorted(added_edges)),
        removed_couplings=tuple(sorted(removed_edges)),
        coupling_direction_changes=direction_changes,
        coupling_weight_changes=weight_changes,
        added_hyperedges=tuple(sorted(added_hyperedges)),
        removed_hyperedges=tuple(sorted(removed_hyperedges)),
        hyperedge_port_changes=port_changes,
        hyperedge_weight_changes=hyperedge_weight_changes,
        topology_preserving=not added_edges and not removed_edges and not added_hyperedges and not removed_hyperedges,
    )
