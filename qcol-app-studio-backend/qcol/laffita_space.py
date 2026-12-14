"""Independent geometric data model for the Espacio de Laffita.

This module deliberately separates:
  * the abstract Laffita point R_i = (O1_i, O2_i, A_i),
  * its real 3-D rendering coordinates (O1_i, O2_i, |A_i|),
  * the coupling relation/weighted graph,
  * optional ordered chains and closed polygons.

No edge is inferred from Euclidean proximity. No polygon is invented from
an arbitrary point cloud. Topology is supplied explicitly or derived from an
explicit coupling graph. Complex amplitudes retain their phase as data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, isfinite, sqrt

import numpy as np
from typing import Any, Iterable, Mapping, Sequence


_EPS = 1e-12


@dataclass(frozen=True)
class LaffitaNode:
    """A point of the abstract space: two observable coordinates and amplitude."""
    id: str
    o1: float
    o2: float
    amplitude_real: float
    amplitude_imag: float = 0.0
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        vals = (self.o1, self.o2, self.amplitude_real, self.amplitude_imag)
        if not self.id:
            raise ValueError("A Laffita node needs a non-empty id.")
        if not all(isfinite(float(x)) for x in vals):
            raise ValueError("Laffita coordinates and amplitude must be finite.")

    @property
    def amplitude(self) -> complex:
        return complex(self.amplitude_real, self.amplitude_imag)

    @property
    def probability(self) -> float:
        return abs(self.amplitude) ** 2

    @property
    def phase(self) -> float | None:
        if abs(self.amplitude) <= _EPS:
            return None
        return atan2(self.amplitude.imag, self.amplitude.real)

    @property
    def position3d(self) -> tuple[float, float, float]:
        """Real rendering: O1, O2, amplitude modulus; phase remains metadata."""
        return (float(self.o1), float(self.o2), float(abs(self.amplitude)))


@dataclass(frozen=True)
class LaffitaCoupling:
    """An explicitly declared directed or undirected coupling between nodes."""
    source: str
    target: str
    weight_real: float = 1.0
    weight_imag: float = 0.0
    label: str = "coupling"
    directed: bool = False
    structural: bool = True
    active: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source == self.target:
            raise ValueError("Self-couplings are not accepted as geometric edges.")
        if not all(isfinite(float(x)) for x in (self.weight_real, self.weight_imag)):
            raise ValueError("Coupling weights must be finite.")

    @property
    def weight(self) -> complex:
        return complex(self.weight_real, self.weight_imag)

    @property
    def magnitude(self) -> float:
        return abs(self.weight)

    @property
    def phase(self) -> float | None:
        if self.magnitude <= _EPS:
            return None
        return atan2(self.weight.imag, self.weight.real)


@dataclass(frozen=True)
class LaffitaHyperedge:
    """Hyperconnection with independently declared input and output ports.

    Empty input and output sets denote a bidirectional/undirected relation.
    Input-only and output-only hyperconnections are valid. Inputs and outputs
    may overlap because their independence is part of the model.
    """
    id: str
    vertices: tuple[str, ...]
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    weight_real: float = 1.0
    weight_imag: float = 0.0
    label: str = "hyperconnection"
    structural: bool = True
    active: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.vertices or len(set(self.vertices)) != len(self.vertices):
            raise ValueError("A hyperedge needs an id and distinct incident vertices.")
        if len(set(self.inputs)) != len(self.inputs) or len(set(self.outputs)) != len(self.outputs):
            raise ValueError("Hyperedge input and output ports cannot contain duplicates.")
        if not set(self.inputs).issubset(self.vertices):
            raise ValueError("Hyperedge inputs must belong to its incident vertices.")
        if not set(self.outputs).issubset(self.vertices):
            raise ValueError("Hyperedge outputs must belong to its incident vertices.")
        if not all(isfinite(float(x)) for x in (self.weight_real, self.weight_imag)):
            raise ValueError("Hyperedge weights must be finite.")

    @property
    def weight(self) -> complex:
        return complex(self.weight_real, self.weight_imag)

    @property
    def port_semantics(self) -> str:
        if not self.inputs and not self.outputs:
            return "bidirectional"
        if self.inputs and not self.outputs:
            return "input_only"
        if self.outputs and not self.inputs:
            return "output_only"
        return "directed"

    @property
    def overlapping_ports(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.inputs) & set(self.outputs)))


@dataclass(frozen=True)
class LaffitaChain:
    """An ordered open sequence of node ids."""
    id: str
    nodes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.id or len(self.nodes) < 2 or len(set(self.nodes)) != len(self.nodes):
            raise ValueError("A chain needs an id and at least two distinct ordered nodes.")


@dataclass(frozen=True)
class LaffitaPolygon:
    """An explicitly ordered closed cycle; closure is implicit."""
    id: str
    vertices: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.id or len(self.vertices) < 3 or len(set(self.vertices)) != len(self.vertices):
            raise ValueError("A polygon needs an id and at least three distinct vertices.")


@dataclass
class LaffitaSpace:
    """Finite presentation of an Espacio de Laffita configuration."""
    nodes: tuple[LaffitaNode, ...]
    couplings: tuple[LaffitaCoupling, ...] = ()
    chains: tuple[LaffitaChain, ...] = ()
    polygons: tuple[LaffitaPolygon, ...] = ()
    name: str = "Espacio de Laffita"
    metadata: Mapping[str, Any] = field(default_factory=dict)
    hyperedges: tuple[LaffitaHyperedge, ...] = ()

    def __post_init__(self) -> None:
        ids = [node.id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("Node ids must be unique.")
        known = set(ids)
        for edge in self.couplings:
            if edge.source not in known or edge.target not in known:
                raise ValueError(f"Coupling references an unknown node: {edge}.")
        for structure in (*self.chains, *self.polygons):
            members = structure.nodes if isinstance(structure, LaffitaChain) else structure.vertices
            if any(node_id not in known for node_id in members):
                raise ValueError(f"Structure {structure.id!r} references an unknown node.")
        hyperedge_ids = [edge.id for edge in self.hyperedges]
        if len(hyperedge_ids) != len(set(hyperedge_ids)):
            raise ValueError("Hyperedge ids must be unique.")
        for hyperedge in self.hyperedges:
            if any(node_id not in known for node_id in hyperedge.vertices):
                raise ValueError(f"Hyperedge {hyperedge.id!r} references an unknown node.")

    @property
    def node_index(self) -> dict[str, LaffitaNode]:
        return {node.id: node for node in self.nodes}

    def edge_vector(self, source: str, target: str) -> tuple[float, float, complex]:
        """Exact abstract displacement R_target - R_source, including complex ΔA."""
        by_id = self.node_index
        if source not in by_id or target not in by_id:
            raise KeyError("Unknown node id.")
        a, b = by_id[source], by_id[target]
        return (float(b.o1 - a.o1), float(b.o2 - a.o2), b.amplitude - a.amplitude)

    def rendered_edge_vector(self, source: str, target: str) -> tuple[float, float, float]:
        """Displacement in the current real 3-D embedding (O1, O2, |A|)."""
        by_id = self.node_index
        if source not in by_id or target not in by_id:
            raise KeyError("Unknown node id.")
        a, b = by_id[source].position3d, by_id[target].position3d
        return tuple(float(y - x) for x, y in zip(a, b))

    def is_coupled(self, source: str, target: str) -> bool:
        return any(
            (e.source == source and e.target == target)
            or (not e.directed and e.source == target and e.target == source)
            for e in self.couplings
        )

    def chain_is_supported_by_graph(self, chain: LaffitaChain) -> bool:
        return all(self.is_coupled(a, b) for a, b in zip(chain.nodes, chain.nodes[1:]))

    def polygon_is_supported_by_graph(self, polygon: LaffitaPolygon) -> bool:
        pairs = list(zip(polygon.vertices, polygon.vertices[1:] + polygon.vertices[:1]))
        return all(self.is_coupled(a, b) for a, b in pairs)

    def polygon_area_vector(self, polygon: LaffitaPolygon) -> tuple[float, float, float]:
        """Oriented 3-D area vector: 1/2 sum r_i x r_(i+1)."""
        if not self.polygon_is_supported_by_graph(polygon):
            raise ValueError("Polygon boundary must consist of declared couplings.")
        pts = [self.node_index[key].position3d for key in polygon.vertices]
        ax = ay = az = 0.0
        for p, q in zip(pts, pts[1:] + pts[:1]):
            ax += p[1] * q[2] - p[2] * q[1]
            ay += p[2] * q[0] - p[0] * q[2]
            az += p[0] * q[1] - p[1] * q[0]
        return (0.5 * ax, 0.5 * ay, 0.5 * az)

    def polygon_planarity_residual(self, polygon: LaffitaPolygon) -> float:
        points = np.asarray([self.node_index[key].position3d for key in polygon.vertices], dtype=float)
        if len(points) < 4:
            return 0.0
        origin = points[0]
        normal = None
        for i in range(1, len(points) - 1):
            candidate = np.cross(points[i] - origin, points[i + 1] - origin)
            norm = float(np.linalg.norm(candidate))
            if norm > 1e-12:
                normal = candidate / norm
                break
        if normal is None:
            return 0.0
        return float(np.max(np.abs((points - origin) @ normal)))

    def polygon_is_planar(self, polygon: LaffitaPolygon, *, atol: float = 1e-9) -> bool:
        return self.polygon_planarity_residual(polygon) <= atol

    def polygon_area(self, polygon: LaffitaPolygon) -> float:
        """Norm of oriented vector area; it equals planar area only for planar cycles."""
        x, y, z = self.polygon_area_vector(polygon)
        return sqrt(x*x + y*y + z*z)

    def polygon_triangulated_surface_area(self, polygon: LaffitaPolygon) -> float:
        """Surface area under the explicit fan triangulation from the first vertex."""
        if not self.polygon_is_supported_by_graph(polygon):
            raise ValueError("Polygon boundary must consist of declared couplings.")
        points = [np.asarray(self.node_index[key].position3d, dtype=float) for key in polygon.vertices]
        anchor = points[0]
        area = 0.0
        for index in range(1, len(points) - 1):
            area += 0.5 * float(np.linalg.norm(
                np.cross(points[index] - anchor, points[index + 1] - anchor)
            ))
        return float(area)

    def polygon_perimeter(self, polygon: LaffitaPolygon) -> float:
        if not self.polygon_is_supported_by_graph(polygon):
            raise ValueError("Polygon boundary must consist of declared couplings.")
        pts = [self.node_index[key].position3d for key in polygon.vertices]
        closed = pts[1:] + pts[:1]
        return sum(sqrt(sum((b[k]-a[k])**2 for k in range(3))) for a, b in zip(pts, closed))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "coordinate_definition": "R_i=(O1_i,O2_i,A_i); A_i semantics are declared in node metadata: complex basis coefficient for a one-particle state, or sqrt expected mode occupation for a many-body mode node; relative coherence is stored separately",
            "real_embedding_convention": "Z_i=|A_i|; single-particle nodes use |c_i| and generalized many-body mode nodes use sqrt(N_i), with amplitude semantics declared in metadata",
            "nodes": [{
                "id": n.id,
                "o1": n.o1,
                "o2": n.o2,
                "R": [n.o1, n.o2, {"real": n.amplitude.real, "imag": n.amplitude.imag}],
                "R_components": {"O1": n.o1, "O2": n.o2, "A": {
                    "real": n.amplitude.real, "imag": n.amplitude.imag,
                    "modulus": abs(n.amplitude), "phase": n.phase,
                }},
                "position3d": list(n.position3d), "amplitude": {
                    "real": n.amplitude.real, "imag": n.amplitude.imag,
                    "modulus": abs(n.amplitude), "phase": n.phase,
                }, "probability": n.probability,
                **({"occupation_probability": float(n.metadata["occupation_probability"])}
                   if "occupation_probability" in n.metadata else {}),
                "metadata": dict(n.metadata),
            } for n in self.nodes],
            "couplings": [{
                "source": e.source, "target": e.target,
                "weight": {"real": e.weight.real, "imag": e.weight.imag},
                "magnitude": e.magnitude, "phase": e.phase,
                "directed": e.directed, "structural": e.structural,
                "active": e.active, "label": e.label,
                "displacement": [
                    self.edge_vector(e.source, e.target)[0],
                    self.edge_vector(e.source, e.target)[1],
                    {"real": self.edge_vector(e.source, e.target)[2].real,
                     "imag": self.edge_vector(e.source, e.target)[2].imag},
                ],
                "rendered_displacement": list(self.rendered_edge_vector(e.source, e.target)),
                "metadata": dict(e.metadata),
            } for e in self.couplings],
            "chains": [{
                "id": c.id, "nodes": list(c.nodes),
                "graph_supported": self.chain_is_supported_by_graph(c),
            } for c in self.chains],
            "polygons": [{
                "id": p.id, "vertices": list(p.vertices),
                "graph_supported": self.polygon_is_supported_by_graph(p),
                "area": self.polygon_area(p) if self.polygon_is_supported_by_graph(p) else None,
                "area_kind": (
                    "planar_polygon_area" if self.polygon_is_planar(p)
                    else "oriented_vector_area_norm_for_nonplanar_cycle"
                ) if self.polygon_is_supported_by_graph(p) else None,
                "is_planar": self.polygon_is_planar(p) if self.polygon_is_supported_by_graph(p) else None,
                "planarity_residual": self.polygon_planarity_residual(p) if self.polygon_is_supported_by_graph(p) else None,
                "area_vector": list(self.polygon_area_vector(p)) if self.polygon_is_supported_by_graph(p) else None,
                "perimeter": self.polygon_perimeter(p) if self.polygon_is_supported_by_graph(p) else None,
                "triangulation_rule": "fan_from_first_vertex",
                "triangulated_surface_area": self.polygon_triangulated_surface_area(p) if self.polygon_is_supported_by_graph(p) else None,
            } for p in self.polygons],
            "hyperedges": [{
                "id": edge.id,
                "vertices": list(edge.vertices),
                "inputs": list(edge.inputs),
                "outputs": list(edge.outputs),
                "port_semantics": edge.port_semantics,
                "overlapping_ports": list(edge.overlapping_ports),
                "weight": {"real": edge.weight.real, "imag": edge.weight.imag},
                "label": edge.label,
                "structural": edge.structural,
                "active": edge.active,
                "metadata": dict(edge.metadata),
            } for edge in self.hyperedges],
            "metadata": dict(self.metadata),
        }


def from_fermionic_fock_lattice(
    lattice: Mapping[str, Any],
    *,
    x_observable: str,
    y_observable: str,
    name: str = "Espacio de Laffita — proyección fermiónica",
) -> LaffitaSpace:
    """Adapter: map an existing Fock-lattice result into the independent model.

    The two axes must be explicitly selected physical observables. This adapter
    does not silently substitute a basis index or assume position coordinates.
    """
    raw_nodes = lattice.get("nodes")
    if not isinstance(raw_nodes, Sequence):
        raise ValueError("Fock lattice must contain a node sequence.")
    nodes: list[LaffitaNode] = []
    for raw in raw_nodes:
        observables = raw.get("observables", {})
        if x_observable not in observables or y_observable not in observables:
            raise ValueError(f"Node lacks selected observables {x_observable!r}/{y_observable!r}.")
        amplitude = raw.get("amplitude", {})
        if isinstance(amplitude, Mapping):
            ar, ai = float(amplitude.get("real", 0.0)), float(amplitude.get("imag", 0.0))
        else:
            ar, ai = float(complex(amplitude).real), float(complex(amplitude).imag)
        nodes.append(LaffitaNode(
            id=str(raw.get("id", raw.get("bitstring", raw.get("basis_index")))),
            o1=float(observables[x_observable]),
            o2=float(observables[y_observable]),
            amplitude_real=ar,
            amplitude_imag=ai,
            metadata={
                "source": "fermionic_fock_lattice",
                "bitstring": raw.get("bitstring"),
                "occupation": raw.get("occupation"),
                "particle_number": raw.get("particle_number"),
                "relative_phase": raw.get("relative_phase"),
                "x_observable": x_observable,
                "y_observable": y_observable,
            },
        ))
    couplings = []
    for edge in lattice.get("couplings", ()):
        weight = edge.get("value", edge.get("weight", edge.get("matrix_element", 1.0)))
        if isinstance(weight, Mapping):
            wr, wi = float(weight.get("real", 0.0)), float(weight.get("imag", 0.0))
        else:
            wr, wi = float(complex(weight).real), float(complex(weight).imag)
        couplings.append(LaffitaCoupling(
            source=str(edge.get("source", edge.get("source_id"))),
            target=str(edge.get("target", edge.get("target_id"))),
            weight_real=wr, weight_imag=wi,
            label=str(edge.get("label", "Hamiltonian coupling")),
            directed=bool(edge.get("directed", False)),
            metadata={"source": "fermionic_hamiltonian"},
        ))
    hyperedges = []
    for index, edge in enumerate(lattice.get("hyperedges", ())):
        weight = edge.get("weight", edge.get("value", 1.0))
        if isinstance(weight, Mapping):
            wr, wi = float(weight.get("real", 0.0)), float(weight.get("imag", 0.0))
        else:
            wr, wi = float(complex(weight).real), float(complex(weight).imag)
        hyperedges.append(LaffitaHyperedge(
            id=str(edge.get("id", f"hyperedge_{index+1}")),
            vertices=tuple(map(str, edge.get("vertices", ()))),
            inputs=tuple(map(str, edge.get("inputs", ()))),
            outputs=tuple(map(str, edge.get("outputs", ()))),
            weight_real=wr, weight_imag=wi,
            label=str(edge.get("label", "fermionic process")),
            metadata={"source": "fermionic_lattice"},
        ))
    return LaffitaSpace(
        tuple(nodes), tuple(couplings), name=name,
        metadata={"x_observable": x_observable, "y_observable": y_observable,
                  "basis_id": str(lattice.get("basis_id", "occupation"))},
        hyperedges=tuple(hyperedges),
    )
