"""Algebra of reconfigurations between Espacio de Laffita configurations.

A reconfiguration is a morphism between two configurations with the same
identified basis vertices. It records exact changes in observables and
complex basis amplitudes, as well as explicit coupling-graph edits.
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
    added_couplings: tuple[tuple[str, str, bool], ...]
    removed_couplings: tuple[tuple[str, str, bool], ...]
    topology_preserving: bool
    added_hyperedges: tuple[tuple[Any, ...], ...] = ()
    removed_hyperedges: tuple[tuple[Any, ...], ...] = ()

    @property
    def is_identity(self) -> bool:
        return (
            self.source_signature == self.target_signature
            and not self.added_couplings
            and not self.removed_couplings
            and not self.added_hyperedges
            and not self.removed_hyperedges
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
            "added_hyperedges": [list(item) for item in self.added_hyperedges],
            "removed_hyperedges": [list(item) for item in self.removed_hyperedges],
            "topology_preserving": self.topology_preserving,
            "identity": self.is_identity,
        }


def _coupling_key(edge: Any) -> tuple[str, str, bool]:
    a, b = edge.source, edge.target
    if not edge.directed and b < a:
        a, b = b, a
    return (a, b, bool(edge.directed))


def _hyperedge_key(edge: Any) -> tuple[Any, ...]:
    return (
        edge.id, tuple(edge.vertices), tuple(edge.inputs), tuple(edge.outputs),
    )


def reconfigure_space(source: LaffitaSpace, target: LaffitaSpace) -> LaffitaReconfiguration:
    """Compare two configurations over the same identified basis vertices."""
    source_nodes, target_nodes = source.node_index, target.node_index
    if set(source_nodes) != set(target_nodes):
        raise ValueError(
            "A basis-preserving reconfiguration requires identical node identities; "
            "use an explicit basis transformation for a changed basis."
        )
    maps = tuple(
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
    old_edges = {_coupling_key(edge) for edge in source.couplings}
    new_edges = {_coupling_key(edge) for edge in target.couplings}
    added, removed = tuple(sorted(new_edges - old_edges)), tuple(sorted(old_edges - new_edges))
    old_hyperedges = {_hyperedge_key(edge) for edge in source.hyperedges}
    new_hyperedges = {_hyperedge_key(edge) for edge in target.hyperedges}
    added_hyperedges = tuple(sorted(new_hyperedges - old_hyperedges))
    removed_hyperedges = tuple(sorted(old_hyperedges - new_hyperedges))
    return LaffitaReconfiguration(
        source_signature=space_signature(source),
        target_signature=space_signature(target),
        node_maps=maps,
        added_couplings=added,
        removed_couplings=removed,
        topology_preserving=not added and not removed and not added_hyperedges and not removed_hyperedges,
        added_hyperedges=added_hyperedges,
        removed_hyperedges=removed_hyperedges,
    )


def identity_reconfiguration(space: LaffitaSpace) -> LaffitaReconfiguration:
    return reconfigure_space(space, space)


def inverse_reconfiguration(
    transition: LaffitaReconfiguration,
) -> LaffitaReconfiguration:
    """Return the inverse morphism, swapping source and target coordinates."""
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
    return LaffitaReconfiguration(
        source_signature=transition.target_signature,
        target_signature=transition.source_signature,
        node_maps=inverse_nodes,
        added_couplings=transition.removed_couplings,
        removed_couplings=transition.added_couplings,
        topology_preserving=transition.topology_preserving,
        added_hyperedges=transition.removed_hyperedges,
        removed_hyperedges=transition.added_hyperedges,
    )


def compose_reconfigurations(
    first: LaffitaReconfiguration,
    second: LaffitaReconfiguration,
) -> LaffitaReconfiguration:
    """Compose S0→S1 and S1→S2 into S0→S2; reject mismatched endpoints."""
    if first.target_signature != second.source_signature:
        raise ValueError("Reconfiguration composition requires matching intermediate spaces.")
    first_nodes = {item.node_id: item for item in first.node_maps}
    second_nodes = {item.node_id: item for item in second.node_maps}
    if set(first_nodes) != set(second_nodes):
        raise ValueError("Composed reconfigurations must preserve the same basis vertex set.")
    composed = tuple(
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
    added = (set(first.added_couplings) - set(second.removed_couplings)) | set(second.added_couplings)
    removed = (set(first.removed_couplings) - set(second.added_couplings)) | set(second.removed_couplings)
    added -= removed
    added_hyperedges = (set(first.added_hyperedges) - set(second.removed_hyperedges)) | set(second.added_hyperedges)
    removed_hyperedges = (set(first.removed_hyperedges) - set(second.added_hyperedges)) | set(second.removed_hyperedges)
    added_hyperedges -= removed_hyperedges
    return LaffitaReconfiguration(
        source_signature=first.source_signature,
        target_signature=second.target_signature,
        node_maps=composed,
        added_couplings=tuple(sorted(added)),
        removed_couplings=tuple(sorted(removed)),
        topology_preserving=not added and not removed and not added_hyperedges and not removed_hyperedges,
        added_hyperedges=tuple(sorted(added_hyperedges)),
        removed_hyperedges=tuple(sorted(removed_hyperedges)),
    )
