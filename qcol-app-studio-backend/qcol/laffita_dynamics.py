"""Unitary time evolution and geometric snapshots for fermionic Laffita spaces."""
from __future__ import annotations

from typing import Any, Mapping, Sequence
import numpy as np
from scipy.linalg import expm

from .fermionic_geometry import build_fermionic_occupation_lattice
from .laffita_space import LaffitaCoupling, LaffitaNode, LaffitaSpace
from .laffita_topology import cycle_phase_invariants, enumerate_simple_cycles, topology_invariants


def _serialize_statevector(state: Sequence[complex]) -> list[dict[str, float]]:
    values = np.asarray(state, dtype=np.complex128).reshape(-1)
    return [
        {"real": float(value.real), "imag": float(value.imag)}
        for value in values
    ]


def _observable_value(node: Mapping[str, Any], key: str) -> float:
    observables = node.get("observables", {})
    for candidate in (key, f"observable:{key}"):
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


def _geometric_summary(space: LaffitaSpace) -> dict[str, Any]:
    polygons = space.to_dict()["polygons"]
    planar = [item["area"] for item in polygons if item.get("area_kind") == "planar_polygon_area" and item.get("area") is not None]
    nonplanar = [item["area"] for item in polygons if item.get("area_kind") == "oriented_vector_area_norm_for_nonplanar_cycle" and item.get("area") is not None]
    areas = [item["area"] for item in polygons if item.get("area") is not None]
    perimeters = [item["perimeter"] for item in polygons if item.get("perimeter") is not None]
    triangulated_areas = [
        item["triangulated_surface_area"] for item in polygons
        if item.get("triangulated_surface_area") is not None
    ]
    residuals = [item["planarity_residual"] for item in polygons if item.get("planarity_residual") is not None]
    return {
        "topology": topology_invariants(space),
        "cycle_phase_invariants": cycle_phase_invariants(space),
        "polygons": polygons,
        "total_polygon_area": float(sum(planar)),
        "total_polygon_vector_area_norm": float(sum(areas)),
        "total_planar_polygon_area": float(sum(planar)),
        "total_nonplanar_vector_area_norm": float(sum(nonplanar)),
        "maximum_polygon_planarity_residual": float(max(residuals, default=0.0)),
        "total_polygon_perimeter": float(sum(perimeters)),
        "total_fan_triangulated_surface_area": float(sum(triangulated_areas)),
        "nonplanar_area_convention": "fan triangulation from the first listed vertex; triangulation choice is part of the reported definition",
    }


def build_laffita_fermionic_snapshot(
    statevector: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    *,
    x_observable: str,
    y_observable: str,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    units: Mapping[str, str] | None = None,
    name: str = "Espacio de Laffita",
    basis_id: str = "occupation",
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
        psi, H, n_modes, observable_matrices=observable_matrices,
        mode_momenta=None if mode_momenta is None else tuple(mode_momenta),
        units=units,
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
            source=str(edge["source"]), target=str(edge["target"]),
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
            "basis_id": basis_id,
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
    geometry = _geometric_summary(space)
    return space, {
        "physical_invariants": dict(lattice["physical_invariants"]),
        "geometric_invariants": geometry,
    }


def evolve_laffita_fermionic_state(
    initial_state: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    times: Sequence[float],
    *,
    x_observable: str,
    y_observable: str,
    hbar: float = 1.0,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    units: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Return snapshots under exact finite-dimensional, time-independent unitary evolution.

    psi(t)=exp[-i H (t-t0)/hbar] psi(t0). The topology is derived from
    Hamiltonian transition elements, never from point proximity.
    """
    psi0 = np.asarray(initial_state, dtype=np.complex128).reshape(-1)
    H = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << int(n_modes)
    if psi0.size != dimension or H.shape != (dimension, dimension):
        raise ValueError("Statevector/Hamiltonian dimensions do not match n_modes.")
    if not np.all(np.isfinite(psi0.real)) or not np.all(np.isfinite(psi0.imag)):
        raise ValueError("Initial state entries must be finite.")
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
    spaces = []
    states = []
    for time in sample_times:
        psi_t = expm((-1j / hbar) * H * (time - t0)) @ psi0
        space, diagnostics = build_laffita_fermionic_snapshot(
            psi_t, H, n_modes,
            x_observable=x_observable, y_observable=y_observable,
            observable_matrices=observable_matrices,
            mode_momenta=mode_momenta, units=units,
            name=f"Espacio de Laffita · t={time:g}",
        )
        payload = space.to_dict()
        spaces.append(space)
        states.append(psi_t.copy())
        snapshots.append({
            "time": time,
            "statevector": _serialize_statevector(psi_t),
            "nodes": payload["nodes"],
            "couplings": payload["couplings"],
            "chains": payload["chains"],
            "polygons": payload["polygons"],
            "metadata": payload["metadata"],
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
            "coordinate_spaces": diagnostics.get("coordinate_spaces", {}),
        })
    from .laffita_quantum_geometry import natural_occupation_spectrum, fubini_study_distance
    for index, snapshot in enumerate(snapshots):
        snapshot["quantum_invariants"] = {
            "natural_occupation_spectrum": natural_occupation_spectrum(states[index], n_modes),
            "natural_occupation_purity": float(sum(
                value * value for value in natural_occupation_spectrum(states[index], n_modes)
            )),
            "fubini_study_segment_distance": (
                fubini_study_distance(states[index - 1], states[index]) if index else None
            ),
        }
    if len(snapshots) > 1:
        from .laffita_reconfiguration import reconfigure_space
        for index in range(1, len(snapshots)):
            snapshots[index]["reconfiguration_from_previous"] = reconfigure_space(
                spaces[index - 1], spaces[index]
            ).to_dict()
    return snapshots



def build_laffita_mode_snapshot(
    statevector: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    *,
    x_observable: str,
    y_observable: str,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    mode_labels: Sequence[Any] | None = None,
    units: Mapping[str, str] | None = None,
    structural_edges: Sequence[Mapping[str, Any]] | None = None,
    name: str = "Espacio de Laffita · modos",
    basis_id: str = "independent_fermionic_modes",
) -> tuple[LaffitaSpace, dict[str, Any]]:
    """Project the distinct one-particle mode graph, not the Fock-configuration graph."""
    from .fermionic_geometry import build_fermionic_mode_geometry

    geometry = build_fermionic_mode_geometry(
        np.asarray(statevector, dtype=np.complex128),
        np.asarray(hamiltonian, dtype=np.complex128),
        n_modes,
        observable_matrices=observable_matrices,
        mode_momenta=None if mode_momenta is None else tuple(mode_momenta),
        mode_labels=mode_labels,
        units=units,
        structural_edges=structural_edges,
    )
    representations = geometry.get("representations", [])
    representation = next(
        (item for item in representations if item.get("id") == "mode"),
        representations[0] if representations else None,
    )
    if representation is None:
        raise ValueError("The fermionic mode geometry has no available representation.")

    def value_for(node: Mapping[str, Any], key: str) -> float:
        observables = node.get("observables", {})
        if key in observables:
            return float(observables[key])
        if key.startswith("observable:") and key[11:] in observables:
            return float(observables[key[11:]])
        raise ValueError(f"Mode observable {key!r} is unavailable.")

    nodes = tuple(
        LaffitaNode(
            id=str(raw["id"]),
            o1=value_for(raw, x_observable),
            o2=value_for(raw, y_observable),
            # The many-body node height is the nonnegative occupation
            # coordinate sqrt(N_i). Relative phases belong to Gamma_ij and
            # must never be smuggled into this real geometric coordinate.
            amplitude_real=float(np.sqrt(max(
                0.0, float(raw.get("occupation_probability", 0.0))
            ))),
            amplitude_imag=0.0,
            metadata={
                "mode_index": raw.get("mode_index"),
                "amplitude_kind": "sqrt_mode_occupation",
                "amplitude_phase_gauge": "not_applicable_to_nonnegative_occupation_coordinate",
                "amplitude_phase_known": False,
                "amplitude_phase_semantics": "the node amplitude coordinate is real and nonnegative; relative phases are stored only in the one-body coherence matrix",
                "global_state_kind": geometry.get("physical_invariants", {}).get("state_kind", "unknown"),
                "occupation_probability": raw.get("occupation_probability"),
                "relative_phase": raw.get("relative_phase"),
                "coherence_row": raw.get("coherence_row", []),
                "superposition_group": raw.get("superposition_group"),
                "x_observable": x_observable,
                "y_observable": y_observable,
                "vertex_semantics": "independent_fermionic_field_mode",
            },
        )
        for raw in representation["nodes"]
    )
    couplings = tuple(
        LaffitaCoupling(
            source=str(edge["source"]), target=str(edge["target"]),
            weight_real=float(edge["value"]["real"]),
            weight_imag=float(edge["value"]["imag"]),
            label=str(edge.get("label", "mode Hamiltonian coupling")),
            directed=bool(edge.get("directed", False)),
            structural=bool(edge.get("structural", True)),
            active=bool(edge.get("active", True)),
            metadata={"physical_origin": "one-body Hamiltonian", **dict(edge.get("metadata", {}))},
        )
        for edge in representation.get("couplings", [])
    )
    preliminary = LaffitaSpace(
        nodes=nodes, couplings=couplings, name=name,
        metadata={
            "representation": "independent_fermionic_field_modes",
            "basis_id": basis_id,
            "x_observable": x_observable,
            "y_observable": y_observable,
        },
    )
    polygons = enumerate_simple_cycles(preliminary)
    space = LaffitaSpace(
        nodes=nodes, couplings=couplings, polygons=polygons,
        name=name, metadata=dict(preliminary.metadata),
    )
    return space, {
        "physical_invariants": geometry.get("physical_invariants", {}),
        "geometric_invariants": _geometric_summary(space),
        "coordinate_spaces": geometry.get("coordinate_spaces", {}),
    }


def evolve_laffita_mode_state(
    initial_state: Sequence[complex],
    hamiltonian: Sequence[Sequence[complex]],
    n_modes: int,
    times: Sequence[float],
    *,
    x_observable: str,
    y_observable: str,
    hbar: float = 1.0,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    mode_labels: Sequence[Any] | None = None,
    units: Mapping[str, str] | None = None,
    structural_edges: Sequence[Mapping[str, Any]] | None = None,
    basis_id: str = "independent_fermionic_modes",
) -> list[dict[str, Any]]:
    """Static-H evolution projected onto the independent fermionic mode graph."""
    psi0 = np.asarray(initial_state, dtype=np.complex128).reshape(-1)
    H = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << int(n_modes)
    if psi0.size != dimension or H.shape != (dimension, dimension):
        raise ValueError("Statevector/Hamiltonian dimensions do not match n_modes.")
    if not np.all(np.isfinite(psi0.real)) or not np.all(np.isfinite(psi0.imag)):
        raise ValueError("Initial state entries must be finite.")
    if not np.all(np.isfinite(H.real)) or not np.all(np.isfinite(H.imag)):
        raise ValueError("Hamiltonian entries must be finite.")
    if not np.allclose(H, H.conj().T, atol=1e-9):
        raise ValueError("Unitary evolution requires a Hermitian Hamiltonian.")
    if not np.isfinite(hbar) or hbar <= 0:
        raise ValueError("hbar must be finite and positive.")
    if abs(float(np.vdot(psi0, psi0).real) - 1.0) > 1e-7:
        raise ValueError("The initial state must be normalized.")
    sample_times = [float(t) for t in times]
    if not sample_times or not all(np.isfinite(t) for t in sample_times):
        raise ValueError("Provide at least one finite time.")
    snapshots, spaces, states = [], [], []
    for time in sample_times:
        psi_t = expm((-1j / hbar) * H * (time - sample_times[0])) @ psi0
        space, diagnostics = build_laffita_mode_snapshot(
            psi_t, H, n_modes,
            x_observable=x_observable,
            y_observable=y_observable,
            observable_matrices=observable_matrices,
            mode_momenta=mode_momenta,
            mode_labels=mode_labels,
            units=units,
            structural_edges=structural_edges,
            name=f"Espacio de Laffita · modos · t={time:g}",
            basis_id=basis_id,
        )
        payload = space.to_dict()
        spaces.append(space)
        states.append(psi_t.copy())
        snapshots.append({
            "time": time,
            "statevector": _serialize_statevector(psi_t),
            "nodes": payload["nodes"],
            "couplings": payload["couplings"],
            "chains": payload["chains"],
            "polygons": payload["polygons"],
            "hyperedges": payload["hyperedges"],
            "metadata": payload["metadata"],
            "vertex_semantics": "independent_fermionic_field_modes",
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
            "coordinate_spaces": diagnostics["coordinate_spaces"],
        })
    from .laffita_quantum_geometry import natural_occupation_spectrum, fubini_study_distance
    for index, snapshot in enumerate(snapshots):
        spectrum = natural_occupation_spectrum(states[index], n_modes)
        snapshot["quantum_invariants"] = {
            "natural_occupation_spectrum": spectrum,
            "natural_occupation_purity": float(sum(value * value for value in spectrum)),
            "fubini_study_segment_distance": (
                fubini_study_distance(states[index - 1], states[index]) if index else None
            ),
        }
    if len(snapshots) > 1:
        from .laffita_reconfiguration import reconfigure_space
        for index in range(1, len(snapshots)):
            snapshots[index]["reconfiguration_from_previous"] = reconfigure_space(
                spaces[index - 1], spaces[index]
            ).to_dict()
    return snapshots


def evolve_laffita_time_dependent_mode_state(
    initial_state: Sequence[complex],
    hamiltonian_at: Any,
    n_modes: int,
    times: Sequence[float],
    *,
    x_observable: str,
    y_observable: str,
    hbar: float = 1.0,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    mode_labels: Sequence[Any] | None = None,
    units: Mapping[str, str] | None = None,
    structural_edges: Sequence[Mapping[str, Any]] | None = None,
    basis_id: str = "independent_fermionic_modes",
) -> list[dict[str, Any]]:
    """Midpoint-exponential evolution projected onto independent fermionic modes."""
    psi = np.asarray(initial_state, dtype=np.complex128).reshape(-1)
    dimension = 1 << int(n_modes)
    if psi.size != dimension or not np.all(np.isfinite(psi.real)) or not np.all(np.isfinite(psi.imag)):
        raise ValueError("Initial state has invalid dimension or non-finite entries.")
    if abs(float(np.vdot(psi, psi).real) - 1.0) > 1e-7:
        raise ValueError("The initial state must be normalized.")
    if not np.isfinite(hbar) or hbar <= 0:
        raise ValueError("hbar must be finite and positive.")
    sample_times = [float(t) for t in times]
    if not sample_times or not all(np.isfinite(t) for t in sample_times):
        raise ValueError("Provide at least one finite time.")
    if any(b <= a for a, b in zip(sample_times, sample_times[1:])):
        raise ValueError("Time samples must be strictly increasing.")

    def checked_hamiltonian(time: float) -> np.ndarray:
        matrix = np.asarray(hamiltonian_at(time), dtype=np.complex128)
        if matrix.shape != (dimension, dimension):
            raise ValueError(f"Hamiltonian at t={time:g} has an invalid shape.")
        if not np.all(np.isfinite(matrix.real)) or not np.all(np.isfinite(matrix.imag)):
            raise ValueError(f"Hamiltonian at t={time:g} contains non-finite entries.")
        if not np.allclose(matrix, matrix.conj().T, atol=1e-9):
            raise ValueError(f"Hamiltonian at t={time:g} must be Hermitian.")
        return matrix

    snapshots, spaces, states = [], [], []
    for index, time in enumerate(sample_times):
        if index:
            previous = sample_times[index - 1]
            h_mid = checked_hamiltonian(0.5 * (previous + time))
            psi = expm((-1j / hbar) * h_mid * (time - previous)) @ psi
        h_now = checked_hamiltonian(time)
        space, diagnostics = build_laffita_mode_snapshot(
            psi, h_now, n_modes,
            x_observable=x_observable,
            y_observable=y_observable,
            observable_matrices=observable_matrices,
            mode_momenta=mode_momenta,
            mode_labels=mode_labels,
            units=units,
            structural_edges=structural_edges,
            name=f"Espacio de Laffita · modos · t={time:g}",
        )
        payload = space.to_dict()
        spaces.append(space)
        states.append(psi.copy())
        snapshots.append({
            "time": time,
            "statevector": _serialize_statevector(psi),
            "nodes": payload["nodes"],
            "couplings": payload["couplings"],
            "chains": payload["chains"],
            "polygons": payload["polygons"],
            "hyperedges": payload["hyperedges"],
            "metadata": payload["metadata"],
            "vertex_semantics": "independent_fermionic_field_modes",
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
            "coordinate_spaces": diagnostics["coordinate_spaces"],
            "propagator": "midpoint_exponential",
            "hamiltonian_time_dependent": True,
        })
    from .laffita_quantum_geometry import natural_occupation_spectrum, fubini_study_distance
    for index, snapshot in enumerate(snapshots):
        spectrum = natural_occupation_spectrum(states[index], n_modes)
        snapshot["quantum_invariants"] = {
            "natural_occupation_spectrum": spectrum,
            "natural_occupation_purity": float(sum(value * value for value in spectrum)),
            "fubini_study_segment_distance": (
                fubini_study_distance(states[index - 1], states[index]) if index else None
            ),
        }
    if len(snapshots) > 1:
        from .laffita_reconfiguration import reconfigure_space
        for index in range(1, len(snapshots)):
            snapshots[index]["reconfiguration_from_previous"] = reconfigure_space(
                spaces[index - 1], spaces[index]
            ).to_dict()
    return snapshots


def evolve_laffita_time_dependent_state(
    initial_state: Sequence[complex],
    hamiltonian_at: Any,
    n_modes: int,
    times: Sequence[float],
    *,
    x_observable: str,
    y_observable: str,
    hbar: float = 1.0,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: Sequence[float] | None = None,
    units: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Evolve under H(t) with a second-order midpoint propagator.

    Each interval uses exp[-i H((t_k+t_{k+1})/2) Δt / ħ]. The propagator
    is unitary when every sampled Hamiltonian is Hermitian. This is a
    controlled numerical integrator, not an exact solution for arbitrary H(t).
    """
    psi = np.asarray(initial_state, dtype=np.complex128).reshape(-1)
    dimension = 1 << int(n_modes)
    if psi.size != dimension:
        raise ValueError("Initial state dimension does not match n_modes.")
    if not np.all(np.isfinite(psi.real)) or not np.all(np.isfinite(psi.imag)):
        raise ValueError("Initial state entries must be finite.")
    norm = float(np.vdot(psi, psi).real)
    if abs(norm - 1.0) > 1e-7:
        raise ValueError("The initial state must be normalized.")
    if not np.isfinite(hbar) or hbar <= 0:
        raise ValueError("hbar must be finite and positive.")
    sample_times = [float(t) for t in times]
    if len(sample_times) < 1 or not all(np.isfinite(t) for t in sample_times):
        raise ValueError("Provide at least one finite time.")
    if any(b <= a for a, b in zip(sample_times, sample_times[1:])):
        raise ValueError("Time samples must be strictly increasing.")

    def checked_hamiltonian(time: float) -> np.ndarray:
        matrix = np.asarray(hamiltonian_at(time), dtype=np.complex128)
        if matrix.shape != (dimension, dimension):
            raise ValueError(f"Hamiltonian at t={time:g} has an invalid shape.")
        if not np.all(np.isfinite(matrix.real)) or not np.all(np.isfinite(matrix.imag)):
            raise ValueError(f"Hamiltonian at t={time:g} contains non-finite entries.")
        if not np.allclose(matrix, matrix.conj().T, atol=1e-9):
            raise ValueError(f"Hamiltonian at t={time:g} must be Hermitian.")
        return matrix

    snapshots: list[dict[str, Any]] = []
    spaces: list[LaffitaSpace] = []
    states: list[np.ndarray] = []
    for index, time in enumerate(sample_times):
        if index:
            previous = sample_times[index - 1]
            midpoint = 0.5 * (previous + time)
            h_mid = checked_hamiltonian(midpoint)
            psi = expm((-1j / hbar) * h_mid * (time - previous)) @ psi
        h_now = checked_hamiltonian(time)
        space, diagnostics = build_laffita_fermionic_snapshot(
            psi, h_now, n_modes,
            x_observable=x_observable,
            y_observable=y_observable,
            observable_matrices=observable_matrices,
            mode_momenta=mode_momenta,
            units=units,
            name=f"Espacio de Laffita · t={time:g}",
        )
        payload = space.to_dict()
        spaces.append(space)
        states.append(psi.copy())
        snapshots.append({
            "time": time,
            "statevector": _serialize_statevector(psi),
            "nodes": payload["nodes"],
            "couplings": payload["couplings"],
            "chains": payload["chains"],
            "polygons": payload["polygons"],
            "metadata": payload["metadata"],
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
            "propagator": "midpoint_exponential",
            "hamiltonian_time_dependent": True,
        })
    from .laffita_quantum_geometry import natural_occupation_spectrum, fubini_study_distance
    for index, snapshot in enumerate(snapshots):
        spectrum = natural_occupation_spectrum(states[index], n_modes)
        snapshot["quantum_invariants"] = {
            "natural_occupation_spectrum": spectrum,
            "natural_occupation_purity": float(sum(value * value for value in spectrum)),
            "fubini_study_segment_distance": (
                fubini_study_distance(states[index - 1], states[index]) if index else None
            ),
        }
    if len(snapshots) > 1:
        from .laffita_reconfiguration import reconfigure_space
        for index in range(1, len(snapshots)):
            snapshots[index]["reconfiguration_from_previous"] = reconfigure_space(
                spaces[index - 1], spaces[index]
            ).to_dict()
    return snapshots
