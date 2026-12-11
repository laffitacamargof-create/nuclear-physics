"""Unitary time evolution and geometric snapshots for fermionic Laffita spaces."""
from __future__ import annotations

from typing import Any, Mapping, Sequence
import numpy as np
from scipy.linalg import expm

from .fermionic_geometry import build_fermionic_occupation_lattice
from .laffita_space import (
    LaffitaCoupling, LaffitaNode, LaffitaSpace, LaffitaPolygon,
)
from .laffita_topology import enumerate_simple_cycles, topology_invariants


def _observable_value(node: Mapping[str, Any], key: str) -> float:
    observables = node.get("observables", {})
    # The occupation-lattice schema prefixes user-declared operators.
    candidates = (key, f"observable:{key}")
    for candidate in candidates:
        if candidate in observables:
            return float(observables[candidate])
    if key == "basis_index":
        return float(node["basis_index"])
    if key == "energy":
        return float(node["energy"])
    raise ValueError(
        f"Selected observable {key!r} is unavailable on Fock configuration "
        f"{node.get('id', '?')!r}."
    )


def build_laffita_fermionic_snapshot(
    statevector: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    *,
    x_observable: str,
    y_observable: str,
    units: Mapping[str, str] | None = None,
    name: str = "Espacio de Laffita",
) -> tuple[LaffitaSpace, dict[str, Any]]:
    """Project a normalized Fock state to Laffita nodes with explicit X/Y observables."""
    psi = np.asarray(statevector, dtype=np.complex128).reshape(-1)
    H = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << int(n_modes)
    if psi.size != dimension or H.shape != (dimension, dimension):
        raise ValueError("Statevector/Hamiltonian dimensions do not match n_modes.")
    if not np.allclose(H, H.conj().T, atol=1e-9):
        raise ValueError("The Hamiltonian must be Hermitian.")
    norm = float(np.vdot(psi, psi).real)
    if not np.isfinite(norm) or abs(norm - 1.0) > 1e-7:
        raise ValueError("The Fock statevector must be normalized.")

    lattice = build_fermionic_occupation_lattice(
        psi, H, n_modes, units=units
    )
    nodes = tuple(
        LaffitaNode(
            id=str(raw["id"]),
            o1=_observable_value(raw, x_observable),
            o2=_observable_value(raw, y_observable),
            amplitude_real=float(raw["amplitude"]["real"]),
            amplitude_imag=float(raw["amplitude"]["imag"]),
            metadata={
                "bitstring": raw["bitstring"],
                "occupation": raw["occupation"],
                "particle_number": raw["particle_number"],
                "basis_index": raw["basis_index"],
                "x_observable": x_observable,
                "y_observable": y_observable,
            },
        )
        for raw in lattice["nodes"]
    )
    couplings = tuple(
        LaffitaCoupling(
            source=str(edge["source"]),
            target=str(edge["target"]),
            weight_real=float(edge["value"]["real"]),
            weight_imag=float(edge["value"]["imag"]),
            label=str(edge.get("label", "Hamiltonian coupling")),
            directed=False,
            metadata={"physical_origin": "Fock-space Hamiltonian matrix element"},
        )
        for edge in lattice["couplings"]
    )
    preliminary = LaffitaSpace(
        nodes=nodes, couplings=couplings, name=name,
        metadata={
            "representation": "fermionic_fock_configuration_graph",
            "x_observable": x_observable,
            "y_observable": y_observable,
            "state_norm": norm,
        },
    )
    polygons = enumerate_simple_cycles(preliminary)
    space = LaffitaSpace(
        nodes=nodes, couplings=couplings, polygons=polygons,
        name=name, metadata=dict(preliminary.metadata),
    )
    physical = dict(lattice["physical_invariants"])
    geometry = {
        "topology": topology_invariants(space),
        "polygons": [
            {
                "id": polygon.id,
                "vertices": list(polygon.vertices),
                "area": space.polygon_area(polygon),
                "area_vector": list(space.polygon_area_vector(polygon)),
                "perimeter": space.polygon_perimeter(polygon),
            }
            for polygon in polygons
        ],
    }
    return space, {"physical_invariants": physical, "geometric_invariants": geometry}


def evolve_laffita_fermionic_state(
    initial_state: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    times: Sequence[float],
    *,
    x_observable: str,
    y_observable: str,
    hbar: float = 1.0,
    units: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Return Laffita snapshots under exact finite-dimensional unitary evolution.

    Evolution is psi(t)=exp[-i H (t-t0)/hbar] psi(t0). The Hamiltonian must
    be Hermitian and time-independent in this version. Topology is regenerated
    from the nonzero Hamiltonian transition matrix elements at every snapshot.
    """
    psi0 = np.asarray(initial_state, dtype=np.complex128).reshape(-1)
    H = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << int(n_modes)
    if psi0.size != dimension or H.shape != (dimension, dimension):
        raise ValueError("Statevector/Hamiltonian dimensions do not match n_modes.")
    if not np.all(np.isfinite(H.real)) or not np.all(np.isfinite(H.imag)):
        raise ValueError("Hamiltonian entries must be finite.")
    if not np.allclose(H, H.conj().T, atol=1e-9):
        raise ValueError("Unitary evolution requires a Hermitian Hamiltonian.")
    if not np.isfinite(hbar) or hbar <= 0:
        raise ValueError("hbar must be finite and positive.")
    norm = float(np.vdot(psi0, psi0).real)
    if abs(norm - 1.0) > 1e-7:
        raise ValueError("The initial state must be normalized.")
    sample_times = [float(t) for t in times]
    if not sample_times or not all(np.isfinite(t) for t in sample_times):
        raise ValueError("Provide at least one finite time.")
    t0 = sample_times[0]
    snapshots = []
    for time in sample_times:
        propagator = expm((-1j / hbar) * H * (time - t0))
        psi_t = propagator @ psi0
        space, diagnostics = build_laffita_fermionic_snapshot(
            psi_t, H, n_modes,
            x_observable=x_observable,
            y_observable=y_observable,
            units=units,
            name=f"Espacio de Laffita · t={time:g}",
        )
        snapshots.append({
            "time": time,
            "nodes": space.to_dict()["nodes"],
            "couplings": space.to_dict()["couplings"],
            "polygons": space.to_dict()["polygons"],
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
        })
    return snapshots
