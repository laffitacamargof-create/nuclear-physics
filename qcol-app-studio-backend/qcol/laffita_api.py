"""HTTP endpoints for the Representación Fermiónica de Laffita (RFL) engine."""
from __future__ import annotations

from typing import Any

import hashlib

import numpy as np
from fastapi import APIRouter, Body, HTTPException

router = APIRouter(prefix="/laffita", tags=["Representación Fermiónica de Laffita"])


def _complex_value(value: Any) -> complex:
    if isinstance(value, bool):
        raise ValueError("Boolean values are not valid complex amplitudes.")
    if isinstance(value, (int, float)):
        return complex(value)
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return complex(float(value[0]), float(value[1]))
    if isinstance(value, dict) and "real" in value:
        return complex(float(value["real"]), float(value.get("imag", 0.0)))
    raise ValueError("Complex entries must be numbers, [real, imag], or {real, imag}.")


def _complex_array(value: Any, *, name: str, matrix: bool = False) -> np.ndarray:
    try:
        if not isinstance(value, list):
            raise ValueError(f"{name} must be a JSON array.")
        if matrix:
            return np.asarray([[_complex_value(item) for item in row] for row in value], dtype=np.complex128)
        return np.asarray([_complex_value(item) for item in value], dtype=np.complex128)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid {name}: {exc}") from exc


def _hyperedges_from_payload(items: Any, known_ids: set[str]):
    from .laffita_space import LaffitaHyperedge

    hyperedges = []
    for index, item in enumerate(items or []):
        weight = _complex_value(item.get("weight", 1))
        edge = LaffitaHyperedge(
            id=str(item.get("id", f"hyperedge_{index+1}")),
            vertices=tuple(map(str, item["vertices"])),
            inputs=tuple(map(str, item.get("inputs", []))),
            outputs=tuple(map(str, item.get("outputs", []))),
            weight_real=weight.real,
            weight_imag=weight.imag,
            label=str(item.get("label", "hyperconnection")),
            structural=bool(item.get("structural", True)),
            active=bool(item.get("active", abs(weight) > 1e-12)),
            metadata=dict(item.get("metadata", {})),
        )
        if not set(edge.vertices).issubset(known_ids):
            raise ValueError(f"Hyperedge {edge.id!r} references an unknown basis-state node.")
        hyperedges.append({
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
        })
    return hyperedges


def _hyperedges_from_interaction_terms(
    items: Any, n_modes: int, known_mode_ids: set[str]
) -> list[dict[str, Any]]:
    """Map explicit normal-ordered fermionic interaction terms to mode hyperedges."""
    hyperedges = []
    for index, item in enumerate(items or []):
        if not isinstance(item, dict):
            raise ValueError("Each interaction term must be an object.")
        creation = tuple(int(mode) for mode in item.get("creation_modes", []))
        annihilation = tuple(int(mode) for mode in item.get("annihilation_modes", []))
        if not creation and not annihilation:
            continue
        if len(set(creation)) != len(creation) or len(set(annihilation)) != len(annihilation):
            raise ValueError("Creation and annihilation mode lists cannot contain duplicates.")
        modes = tuple(dict.fromkeys((*creation, *annihilation)))
        if any(mode < 0 or mode >= n_modes for mode in modes):
            raise ValueError("Interaction term references a mode outside n_modes.")
        vertices = [f"mode:{mode}" for mode in modes]
        if len(vertices) < 2:
            continue
        missing = set(vertices) - known_mode_ids
        if missing:
            raise ValueError(f"Interaction term references unavailable mode vertices: {sorted(missing)}.")
        coefficient = _complex_value(item.get("coefficient", 1))
        body_order = max(len(creation), len(annihilation))
        if body_order < 2:
            continue
        hyperedges.append({
            "id": str(item.get("id", f"interaction_{index+1}")),
            "vertices": vertices,
            "inputs": [f"mode:{mode}" for mode in annihilation],
            "outputs": [f"mode:{mode}" for mode in creation],
            "port_semantics": (
                "bidirectional" if not annihilation and not creation else
                "output_only" if creation and not annihilation else
                "input_only" if annihilation and not creation else "directed"
            ),
            "overlapping_ports": sorted(set(f"mode:{mode}" for mode in creation)
                                        & set(f"mode:{mode}" for mode in annihilation)),
            "weight": {"real": float(coefficient.real), "imag": float(coefficient.imag)},
            "label": str(item.get("label", f"{body_order}-body fermionic interaction")),
            "structural": True,
            "active": bool(abs(coefficient) > 1e-12),
            "metadata": {
                "physical_origin": "explicit_normal_ordered_fermionic_interaction_term",
                "creation_modes": list(creation),
                "annihilation_modes": list(annihilation),
                "body_order": body_order,
                "operator_convention": "a†_{i1}...a†_{ip} a_{jq}...a_{j1}",
            },
        })
    return hyperedges


def _hyperedges_by_frame(
    base_edges: list[dict[str, Any]],
    samples: Any,
    frame_count: int,
) -> list[list[dict[str, Any]]]:
    """Apply time-indexed coefficients without deleting structural hyperedges.

    Each sample is a list of {id, weight} updates. Omitted IDs retain their
    previous coefficient; every frame carries the full structural hypergraph.
    """
    current = {str(edge["id"]): dict(edge) for edge in base_edges}
    if samples is None:
        return [[dict(edge) for edge in current.values()] for _ in range(frame_count)]
    if not isinstance(samples, list) or len(samples) != frame_count:
        raise ValueError("hyperedge_samples must contain one update list per time frame.")
    frames = []
    for frame_index, updates in enumerate(samples):
        if not isinstance(updates, list):
            raise ValueError(f"hyperedge_samples[{frame_index}] must be an array.")
        for update in updates:
            if not isinstance(update, dict) or not update.get("id"):
                raise ValueError("Each hyperedge sample update requires an id.")
            edge_id = str(update["id"])
            if edge_id not in current:
                raise ValueError(f"Hyperedge sample references unknown structural id {edge_id!r}.")
            if update.get("structural") is False:
                raise ValueError("Time samples may change activation, not erase structural relations.")
            weight = _complex_value(update.get("weight", current[edge_id]["weight"]))
            current[edge_id] = {
                **current[edge_id],
                "weight": {"real": float(weight.real), "imag": float(weight.imag)},
                "structural": True,
                "active": bool(abs(weight) > 1e-12),
            }
        frames.append([dict(edge) for edge in current.values()])
    return frames


@router.post("/evolve")
def evolve(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Generate a time series of basis-resolved Laffita-space configurations.

    Static input: hamiltonian = complex matrix.
    Time-dependent input: hamiltonian_samples = [{time, matrix}, ...], linearly
    interpolated at the midpoint of each integration interval.
    """
    try:
        from .laffita_dynamics import (
            evolve_laffita_fermionic_state,
            evolve_laffita_mode_state,
            evolve_laffita_time_dependent_mode_state,
            evolve_laffita_time_dependent_state,
        )

        n_modes = int(payload["n_modes"])
        initial = _complex_array(payload["initial_state"], name="initial_state")
        times = payload["times"]
        if not isinstance(times, list) or not times:
            raise ValueError("times must be a non-empty JSON array.")
        x_observable = str(payload["x_observable"])
        y_observable = str(payload["y_observable"])
        hbar = float(payload.get("hbar", 1.0))
        graph_type = str(payload.get("graph_type", "mode"))
        if graph_type not in {"fock", "mode"}:
            raise ValueError("graph_type must be 'fock' or 'mode'.")
        common = {
            "x_observable": x_observable,
            "y_observable": y_observable,
            "hbar": hbar,
            "mode_momenta": payload.get("mode_momenta"),
            "units": payload.get("units"),
        }
        if graph_type == "mode":
            common["mode_labels"] = payload.get("mode_labels")
            common["structural_edges"] = payload.get("structural_edges", [])
            common["basis_id"] = str(payload.get("basis_id", "independent_fermionic_modes"))
        observable_matrices = payload.get("observable_matrices")
        if observable_matrices:
            common["observable_matrices"] = {
                key: {
                    **{k: v for k, v in spec.items() if k != "matrix"},
                    "matrix": _complex_array(spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True),
                }
                for key, spec in observable_matrices.items()
            }

        samples = payload.get("hamiltonian_samples")
        if samples:
            parsed = sorted(
                [(float(item["time"]), _complex_array(item["matrix"], name="hamiltonian_samples.matrix", matrix=True))
                 for item in samples],
                key=lambda item: item[0],
            )
            if len(parsed) < 2:
                raise ValueError("Time-dependent evolution requires at least two Hamiltonian samples.")
            sample_times = [item[0] for item in parsed]
            if any(b <= a for a, b in zip(sample_times, sample_times[1:])):
                raise ValueError("Hamiltonian sample times must be strictly increasing.")
            if float(times[0]) < sample_times[0] or float(times[-1]) > sample_times[-1]:
                raise ValueError("Hamiltonian samples must cover the complete requested time interval.")

            def hamiltonian_at(t: float) -> np.ndarray:
                for index in range(len(parsed) - 1):
                    t0, h0 = parsed[index]
                    t1, h1 = parsed[index + 1]
                    if t0 <= t <= t1:
                        alpha = (t - t0) / (t1 - t0)
                        return (1.0 - alpha) * h0 + alpha * h1
                return parsed[-1][1]

            evolve = (
                evolve_laffita_time_dependent_mode_state
                if graph_type == "mode" else evolve_laffita_time_dependent_state
            )
            frames = evolve(initial, hamiltonian_at, n_modes, times, **common)
            method = "midpoint_exponential_with_linear_H_interpolation"
        else:
            hamiltonian = _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
            evolve = evolve_laffita_mode_state if graph_type == "mode" else evolve_laffita_fermionic_state
            frames = evolve(initial, hamiltonian, n_modes, times, **common)
            method = "exact_exponential_for_static_H"
            hamiltonian_reference = hamiltonian

        if samples:
            hamiltonian_reference = hamiltonian_at(float(times[0]))

        first = frames[0]
        known_vertices = {str(node["id"]) for node in first["nodes"]}
        hyperedges = _hyperedges_from_payload(payload.get("hyperedges", []), known_vertices)
        if payload.get("interaction_terms"):
            if graph_type != "mode":
                raise ValueError("Explicit interaction_terms map to mode hyperedges; request graph_type='mode'.")
            hyperedges.extend(_hyperedges_from_interaction_terms(
                payload.get("interaction_terms"), n_modes, known_vertices
            ))
        hyperedges_by_frame = _hyperedges_by_frame(
            hyperedges, payload.get("hyperedge_samples"), len(frames)
        )
        for frame, frame_hyperedges in zip(frames, hyperedges_by_frame):
            frame["hyperedges"] = frame_hyperedges
        if len(frames) > 1:
            from .laffita_reconfiguration import reconfigure_space
            for index in range(1, len(frames)):
                previous_space = _space_from_payload({
                    "nodes": frames[index - 1]["nodes"],
                    "couplings": frames[index - 1]["couplings"],
                    "chains": frames[index - 1]["chains"],
                    "polygons": frames[index - 1]["polygons"],
                    "hyperedges": frames[index - 1]["hyperedges"],
                    "metadata": frames[index - 1].get("metadata", {}),
                })
                current_space = _space_from_payload({
                    "nodes": frames[index]["nodes"],
                    "couplings": frames[index]["couplings"],
                    "chains": frames[index]["chains"],
                    "polygons": frames[index]["polygons"],
                    "hyperedges": frames[index]["hyperedges"],
                    "metadata": frames[index].get("metadata", {}),
                })
                frames[index]["reconfiguration_from_previous"] = reconfigure_space(
                    previous_space, current_space
                ).to_dict()
        return {
            "schema_version": "laffita-evolution/1.0",
            "run_id": str(payload.get("run_id") or hashlib.sha256(repr(payload).encode("utf-8")).hexdigest()[:24]),
            "engine": "Representación Fermiónica de Laffita",
            "frame_count": len(frames),
            "dynamics_method": method,
            "stateKind": "temporal",
            "vertex_semantics": first.get(
                "vertex_semantics",
                "independent_fermionic_field_modes" if graph_type == "mode"
                else "complete_fermionic_fock_configurations",
            ),
            "graph_type": graph_type,
            "basis_id": first.get("metadata", {}).get("basis_id"),
            "n_modes": n_modes,
            "mode_count": n_modes,
            "statevector": [
                {"real": float(value.real), "imag": float(value.imag)}
                for value in initial
            ],
            "hamiltonian": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in hamiltonian_reference
            ],
            "mode_momenta": payload.get("mode_momenta"),
            "mode_labels": payload.get("mode_labels"),
            "units": payload.get("units"),
            "coordinate_spaces": first.get("coordinate_spaces", {}),
            "observable_matrices": {
                key: {
                    **{k: v for k, v in spec.items() if k != "matrix"},
                    "matrix": [
                        [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                        for row in np.asarray(spec["matrix"], dtype=np.complex128)
                    ],
                }
                for key, spec in (observable_matrices or {}).items()
            },
            "amplitude_semantics": (
                "sqrt_mode_occupation_with_coherences_stored_separately"
                if graph_type == "mode"
                else "complex_probability_amplitude_in_selected_basis"
            ),
            "nodes": first["nodes"],
            "couplings": first["couplings"],
            "chains": first["chains"],
            "polygons": first["polygons"],
            "geometryCycles": first["polygons"],
            "basisLabel": "Representación Fermiónica de Laffita · " + ("modos fermiónicos" if graph_type == "mode" else "configuraciones de Fock"),
            "current_state_space": "mode:mode" if graph_type == "mode" else "occupation",
            "hyperedges": hyperedges,
            "default_state_space": "mode:mode" if graph_type == "mode" else "occupation",
            "state_representations": (
                [] if graph_type == "mode" else [{
                    "id": "occupation",
                    "label": "Configuraciones completas de Fock",
                    "nodes": first["nodes"],
                    "couplings": first["couplings"],
                    "cycles": first["polygons"],
                }]
            ),
            "fermionic_mode_geometry": (
                {"default_representation": "mode", "representations": [{
                    "id": "mode",
                    "label": "Modos fermiónicos independientes",
                    "nodes": first["nodes"],
                    "couplings": first["couplings"],
                    "cycles": first["polygons"],
                }]} if graph_type == "mode" else {}
            ),
            "frames": frames,
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_laffita_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_laffita_input", "message": str(exc)}) from exc


def _space_from_payload(data: dict[str, Any]):
    from .laffita_space import (
        LaffitaChain, LaffitaCoupling, LaffitaHyperedge, LaffitaNode, LaffitaPolygon, LaffitaSpace,
    )

    nodes = []
    for item in data.get("nodes", []):
        amplitude = item.get("amplitude", {})
        amp = _complex_value(amplitude)
        nodes.append(LaffitaNode(
            id=str(item["id"]),
            o1=float(item.get("o1", item.get("O1", item.get("R_components", {}).get("O1")))),
            o2=float(item.get("o2", item.get("O2", item.get("R_components", {}).get("O2")))),
            amplitude_real=amp.real,
            amplitude_imag=amp.imag,
            metadata=dict(item.get("metadata", {})),
        ))
    couplings = []
    for item in data.get("couplings", []):
        weight = _complex_value(item.get("weight", item.get("value", 1)))
        couplings.append(LaffitaCoupling(
            source=str(item["source"]),
            target=str(item["target"]),
            weight_real=weight.real,
            weight_imag=weight.imag,
            label=str(item.get("label", "coupling")),
            directed=bool(item.get("directed", False)),
            structural=bool(item.get("structural", True)),
            active=bool(item.get("active", abs(weight) > 1e-12)),
            metadata=dict(item.get("metadata", {})),
        ))
    chains = tuple(
        LaffitaChain(str(item.get("id", f"chain_{i+1}")), tuple(map(str, item["nodes"])))
        for i, item in enumerate(data.get("chains", []))
    )
    polygons = tuple(
        LaffitaPolygon(str(item.get("id", f"polygon_{i+1}")), tuple(map(str, item["vertices"])))
        for i, item in enumerate(data.get("polygons", []))
    )
    hyperedges = []
    for i, item in enumerate(data.get("hyperedges", [])):
        weight = _complex_value(item.get("weight", 1))
        hyperedges.append(LaffitaHyperedge(
            id=str(item.get("id", f"hyperedge_{i+1}")),
            vertices=tuple(map(str, item["vertices"])),
            inputs=tuple(map(str, item.get("inputs", []))),
            outputs=tuple(map(str, item.get("outputs", []))),
            weight_real=weight.real,
            weight_imag=weight.imag,
            label=str(item.get("label", "hyperconnection")),
            structural=bool(item.get("structural", True)),
            active=bool(item.get("active", abs(weight) > 1e-12)),
            metadata=dict(item.get("metadata", {})),
        ))
    space = LaffitaSpace(
        nodes=tuple(nodes), couplings=tuple(couplings),
        chains=chains, polygons=polygons,
        name=str(data.get("name", "Representación Fermiónica de Laffita")),
        metadata=dict(data.get("metadata", {})),
        hyperedges=tuple(hyperedges),
    )
    for chain in space.chains:
        if not space.chain_is_supported_by_graph(chain):
            raise ValueError(f"Declared chain {chain.id!r} is not supported by structural directed edges.")
    for polygon in space.polygons:
        if not space.polygon_is_supported_by_graph(polygon):
            raise ValueError(f"Declared polygon {polygon.id!r} is not supported by structural edges.")
    return space


@router.post("/reconfigure")
def reconfigure(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Return the algebraic transition between two configurations."""
    try:
        from .laffita_reconfiguration import reconfigure_space
        source = _space_from_payload(payload["source"])
        target = _space_from_payload(payload["target"])
        return reconfigure_space(source, target).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_reconfiguration_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_reconfiguration", "message": str(exc)}) from exc


@router.post("/invariants/compare")
def compare_invariants(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Compare physical, topological and geometric invariants across frames."""
    try:
        from .laffita_invariants import compare_laffita_snapshots
        return compare_laffita_snapshots(
            payload["snapshots"],
            atol=float(payload.get("atol", 1e-9)),
            rtol=float(payload.get("rtol", 1e-7)),
        )
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_invariant_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_invariant_input", "message": str(exc)}) from exc


@router.post("/equivalence/compare")
def compare_equivalence(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Classify topological, geometric and physical equivalence separately."""
    try:
        from .laffita_invariants import compare_laffita_equivalence

        source = _space_from_payload(payload["source"])
        target = _space_from_payload(payload["target"])
        return compare_laffita_equivalence(
            source,
            target,
            source_physical=payload.get("source_physical"),
            target_physical=payload.get("target_physical"),
            atol=float(payload.get("atol", 1e-9)),
            rtol=float(payload.get("rtol", 1e-7)),
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=422, detail={"code": "missing_equivalence_input", "field": str(exc)}
        ) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_equivalence_input", "message": str(exc)}
        ) from exc


@router.post("/change-basis")
def change_basis(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Transform a Fock state and operators into a declared new one-particle basis."""
    try:
        from .laffita_basis import (
            energy_eigenbasis_matrix,
            fourier_basis_matrix,
            transform_fock_operator_basis,
            transform_fock_state_basis,
            transform_one_body_operator_basis,
        )
        from .laffita_dynamics import (
            build_laffita_fermionic_snapshot,
            build_laffita_mode_snapshot,
        )

        n_modes = int(payload["n_modes"])
        basis_kind = str(payload.get("basis_kind", "custom"))
        basis_energies = None
        if payload.get("one_particle_basis_matrix") is not None:
            U = _complex_array(payload["one_particle_basis_matrix"], name="one_particle_basis_matrix", matrix=True)
        elif basis_kind == "position":
            U = np.eye(n_modes, dtype=np.complex128)
        elif basis_kind == "momentum":
            U = fourier_basis_matrix(n_modes)
        elif basis_kind == "energy":
            if payload.get("one_body_hamiltonian") is None:
                raise ValueError("Energy basis requires one_body_hamiltonian.")
            basis_energies, U = energy_eigenbasis_matrix(
                _complex_array(payload["one_body_hamiltonian"], name="one_body_hamiltonian", matrix=True)
            )
        else:
            raise ValueError("Provide one_particle_basis_matrix or choose position, momentum, or energy basis.")
        state = _complex_array(payload["statevector"], name="statevector")
        hamiltonian = _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
        transformed_state = transform_fock_state_basis(state, U, n_modes)
        transformed_hamiltonian = transform_fock_operator_basis(hamiltonian, U, n_modes)
        from .laffita_quantum_geometry import (
            natural_occupation_spectrum,
            one_body_correlation_matrix,
        )
        source_correlation = one_body_correlation_matrix(state, n_modes)
        target_correlation = one_body_correlation_matrix(transformed_state, n_modes)
        expected_correlation = U.T @ source_correlation @ U.conj()
        correlation_covariance_residual = float(
            np.linalg.norm(target_correlation - expected_correlation, ord="fro")
        )
        source_energy = float(np.vdot(state, hamiltonian @ state).real)
        target_energy = float(np.vdot(transformed_state, transformed_hamiltonian @ transformed_state).real)
        source_spectrum = natural_occupation_spectrum(state, n_modes)
        target_spectrum = natural_occupation_spectrum(transformed_state, n_modes)
        raw_observables = payload["observable_matrices"]
        transformed_observables = {
            key: {
                **{k: v for k, v in spec.items() if k != "matrix"},
                "matrix": transform_fock_operator_basis(
                    _complex_array(spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True),
                    U, n_modes,
                ),
            }
            for key, spec in raw_observables.items()
        }
        x_name, y_name = str(payload["x_observable"]), str(payload["y_observable"])
        basis_id = str(payload.get("basis_id") or (
            basis_kind + ":" + hashlib.sha256(U.tobytes()).hexdigest()[:16]
        ))
        fock_space, fock_diagnostics = build_laffita_fermionic_snapshot(
            transformed_state,
            transformed_hamiltonian,
            n_modes,
            x_observable=x_name,
            y_observable=y_name,
            observable_matrices=transformed_observables,
            units=payload.get("units"),
            basis_id=basis_id,
        )
        serialized_fock_space = fock_space.to_dict()
        mode_space, mode_diagnostics = build_laffita_mode_snapshot(
            transformed_state,
            transformed_hamiltonian,
            n_modes,
            x_observable=x_name,
            y_observable=y_name,
            observable_matrices=transformed_observables,
            mode_labels=payload.get("new_mode_labels", payload.get("mode_labels")),
            units=payload.get("units"),
            structural_edges=payload.get("structural_edges", []),
            basis_id=basis_id,
            name="Representación Fermiónica de Laffita · modos · " + basis_kind,
        )
        serialized_mode_space = mode_space.to_dict()
        return {
            "schema_version": "laffita-basis-transform/1.0",
            "engine": "Representación Fermiónica de Laffita",
            "stateKind": "basis_transformed",
            "vertex_semantics": "independent_fermionic_field_modes",
            "basis_convention": "c_new=U†c_old; O_new=U†OU",
            "basis_kind": basis_kind,
            "x_observable": x_name,
            "y_observable": y_name,
            "default_x_observable": x_name,
            "default_y_observable": y_name,
            "state_observable_spaces": [
                {"id": key, "label": spec.get("label", key), "unit": spec.get("unit", "unspecified")}
                for key, spec in transformed_observables.items()
            ],
            "n_modes": n_modes,
            "mode_count": n_modes,
            "mode_momenta": payload.get("mode_momenta"),
            "mode_labels": payload.get("mode_labels"),
            "basis_id": basis_id,
            "basis_matrix": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in U
            ],
            "basis_energies": None if basis_energies is None else [float(value) for value in basis_energies],
            "nodes": serialized_mode_space["nodes"],
            "couplings": serialized_mode_space["couplings"],
            "geometryCycles": serialized_mode_space["polygons"],
            "default_state_space": "mode:mode",
            "state_representations": [{
                "id": "occupation",
                "label": "Configuraciones completas de Fock · vista auxiliar",
                "nodes": serialized_fock_space["nodes"],
                "couplings": serialized_fock_space["couplings"],
                "cycles": serialized_fock_space["polygons"],
            }],
            "space": serialized_mode_space,
            "fock_configuration_space": serialized_fock_space,
            "statevector": [
                {"real": float(value.real), "imag": float(value.imag)}
                for value in transformed_state
            ],
            "hamiltonian": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in transformed_hamiltonian
            ],
            "observable_matrices": {
                key: [
                    [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                    for row in spec["matrix"]
                ]
                for key, spec in transformed_observables.items()
            },
            "fermionic_mode_geometry": ({
                "default_representation": "mode",
                "mode_count": n_modes,
                "physical_invariants": mode_diagnostics["physical_invariants"],
                "coordinate_spaces": mode_diagnostics["coordinate_spaces"],
                "representations": [{
                    "id": "mode",
                    "label": "Modos independientes · " + basis_kind,
                    "nodes": serialized_mode_space["nodes"],
                    "couplings": serialized_mode_space["couplings"],
                    "cycles": serialized_mode_space["polygons"],
                }],
            } if serialized_mode_space is not None else None),
            "mode_graph": serialized_mode_space,
            "coordinate_spaces": mode_diagnostics["coordinate_spaces"],
            "mode_graph_unavailable_reason": None,
            "physical_invariants": mode_diagnostics["physical_invariants"],
            "geometric_invariants": mode_diagnostics["geometric_invariants"],
            "fock_physical_invariants": fock_diagnostics["physical_invariants"],
            "fock_geometric_invariants": fock_diagnostics["geometric_invariants"],
            "basis_covariance": {
                "one_body_correlation_frobenius_residual": correlation_covariance_residual,
                "source_energy_expectation": source_energy,
                "target_energy_expectation": target_energy,
                "energy_expectation_difference": target_energy - source_energy,
                "source_natural_occupation_spectrum": source_spectrum,
                "target_natural_occupation_spectrum": target_spectrum,
                "natural_occupation_spectrum_preserved": bool(np.allclose(
                    source_spectrum, target_spectrum, atol=1e-8, rtol=1e-7
                )),
                "fock_hamiltonian_spectrum_preserved": bool(np.allclose(
                    np.linalg.eigvalsh(hamiltonian),
                    np.linalg.eigvalsh(transformed_hamiltonian),
                    atol=1e-8, rtol=1e-7,
                )),
            },
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_basis_transform_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_basis_transform", "message": str(exc)}) from exc


@router.post("/geometry")
def geometry(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Compute Euclidean geometry and optional complex-amplitude metric diagnostics."""
    try:
        from .laffita_geometry import analyze_laffita_geometry
        space = _space_from_payload(payload["space"])
        result = analyze_laffita_geometry(
            space,
            metric_scales=payload.get("metric_scales"),
            correlation_metric_scales=payload.get("correlation_metric_scales"),
        )
        return {
            "schema_version": "laffita-geometry/1.0",
            "engine": "Representación Fermiónica de Laffita",
            "geometry": result,
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_geometry_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_geometry_input", "message": str(exc)}) from exc


@router.post("/topology")
def topology(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Validate and return binary-graph and hypergraph topology diagnostics."""
    try:
        from .laffita_topology import cycle_phase_invariants, enumerate_simple_cycles, topology_invariants
        space = _space_from_payload(payload["space"])
        polygons = enumerate_simple_cycles(
            space,
            max_cycles=int(payload.get("max_cycles", 1000)),
            max_length=payload.get("max_cycle_length"),
        )
        return {
            "schema_version": "laffita-topology/1.0",
            "invariants": topology_invariants(space),
            "cycle_phase_invariants": cycle_phase_invariants(space),
            "declared_chains": [
                {"id": item.id, "nodes": list(item.nodes)} for item in space.chains
            ],
            "declared_polygons": [
                {"id": item.id, "vertices": list(item.vertices)} for item in space.polygons
            ],
            "generated_cycles": [
                {"id": item.id, "vertices": list(item.vertices)}
                for item in polygons
            ],
            "cycle_enumeration_limit": int(payload.get("max_cycles", 1000)),
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_topology_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_topology_input", "message": str(exc)}) from exc


@router.post("/quantum-geometry")
def quantum_geometry(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Compute projective-state geometry and fermionic correlation invariants."""
    try:
        from .laffita_quantum_geometry import (
            analyze_quantum_path,
            hermitian_spectral_invariants,
        )
        n_modes = int(payload["n_modes"])
        states = [
            _complex_array(state, name=f"states[{index}]")
            for index, state in enumerate(payload["states"])
        ]
        result = analyze_quantum_path(states, n_modes)
        spectral = None
        if payload.get("hamiltonian") is not None:
            hamiltonian = _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
            spectral = hermitian_spectral_invariants(hamiltonian)
        return {
            "schema_version": "laffita-quantum-geometry/1.0",
            "quantum_geometry": result,
            "hamiltonian_spectral_invariants": spectral,
            "interpretation": (
                "Fubini–Study distances and Berry phase are projective quantum "
                "quantities; they are not Euclidean polygon area or perimeter."
            ),
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_quantum_geometry_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_quantum_geometry_input", "message": str(exc)}) from exc


@router.post("/evolve-open")
def evolve_open(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Evolve a fermionic density matrix under a Lindblad master equation."""
    try:
        from .laffita_open_systems import evolve_laffita_lindblad

        n_modes = int(payload["n_modes"])
        if n_modes < 1 or n_modes > 12:
            raise ValueError("The dense open-system engine supports 1 to 12 fermionic modes.")
        if ("statevector" in payload) == ("density_matrix" in payload):
            raise ValueError("Provide exactly one of statevector or density_matrix.")
        initial = _complex_array(
            payload["statevector"] if "statevector" in payload else payload["density_matrix"],
            name="initial_state",
            matrix="density_matrix" in payload,
        )
        dimension = 1 << n_modes
        hamiltonian = _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
        if hamiltonian.shape != (dimension, dimension):
            raise ValueError("Hamiltonian dimension does not match n_modes.")
        hamiltonian_samples = payload.get("hamiltonian_samples")
        if hamiltonian_samples is not None:
            hamiltonian_samples = [
                _complex_array(item, name=f"hamiltonian_samples[{index}]", matrix=True)
                for index, item in enumerate(hamiltonian_samples)
            ]
        observable_matrices = payload.get("observable_matrices")
        if observable_matrices:
            observable_matrices = {
                key: {
                    **{k: v for k, v in spec.items() if k != "matrix"},
                    "matrix": _complex_array(
                        spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True
                    ),
                }
                for key, spec in observable_matrices.items()
            }
        jumps = []
        for index, spec in enumerate(payload.get("jump_operators", [])):
            if not isinstance(spec, dict):
                raise ValueError("Each Lindblad jump operator must be an object.")
            item = dict(spec)
            if "matrix" in item:
                item["matrix"] = _complex_array(
                    item["matrix"], name=f"jump_operators[{index}].matrix", matrix=True
                )
            jumps.append(item)
        times = [float(value) for value in payload["times"]]
        frames = evolve_laffita_lindblad(
            initial, hamiltonian, n_modes, times, jumps,
            hbar=float(payload.get("hbar", 1.0)),
            hamiltonian_samples=hamiltonian_samples,
            x_observable=payload.get("x_observable"),
            y_observable=payload.get("y_observable"),
            observable_matrices=observable_matrices,
            mode_momenta=payload.get("mode_momenta"),
            mode_labels=payload.get("mode_labels"),
            units=payload.get("units"),
            structural_edges=payload.get("structural_edges", []),
            method=str(payload.get("method", "DOP853")),
            rtol=float(payload.get("rtol", 1e-9)),
            atol=float(payload.get("atol", 1e-11)),
        )
        known_mode_ids = {f"mode:{mode}" for mode in range(n_modes)}
        known_mode_ids.update(
            str(node["id"]) for node in frames[0].get("nodes", []) if "id" in node
        )
        hyperedges = _hyperedges_from_payload(payload.get("hyperedges", []), known_mode_ids)
        hyperedges.extend(_hyperedges_from_interaction_terms(
            payload.get("interaction_terms", []), n_modes, known_mode_ids
        ))
        hyperedges_by_frame = _hyperedges_by_frame(
            hyperedges, payload.get("hyperedge_samples"), len(frames)
        )
        for frame, frame_hyperedges in zip(frames, hyperedges_by_frame):
            frame["hyperedges"] = frame_hyperedges
        first = frames[0]
        return {
            "schema_version": "laffita-open-system/1.0",
            "engine": "Representación Fermiónica de Laffita",
            "stateKind": "temporal",
            "state_kind": "mixed",
            "graph_type": "mode" if first.get("nodes") else "density_matrix",
            "n_modes": n_modes,
            "mode_count": n_modes,
            "times": times,
            "frames": frames,
            "density_matrix": first["density_matrix"],
            "nodes": first.get("nodes", []),
            "couplings": first.get("couplings", []),
            "polygons": first.get("polygons", []),
            "hyperedges": hyperedges,
            "physical_invariants": first["physical_invariants"],
            "geometric_invariants": first.get("geometric_invariants"),
            "coordinate_spaces": first.get("coordinate_spaces", {}),
            "hamiltonian": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in hamiltonian
            ],
            "mode_labels": payload.get("mode_labels"),
            "mode_momenta": payload.get("mode_momenta"),
            "x_observable": payload.get("x_observable"),
            "y_observable": payload.get("y_observable"),
            "jump_operator_count": len(jumps),
            "dynamics": "Lindblad_master_equation",
            "default_state_space": "mode:mode",
        }
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_open_system_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_open_system_input", "message": str(exc)}) from exc


@router.post("/many-body")
def many_body(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Compute fermionic correlators and geometry for pure or mixed global states."""
    try:
        from .laffita_dynamics import build_laffita_mode_snapshot
        from .laffita_many_body import analyze_many_body_laffita

        n_modes = int(payload["n_modes"])
        if n_modes < 1 or n_modes > 12:
            raise ValueError("The dense many-body engine supports 1 to 12 fermionic modes per request.")
        pure = "statevector" in payload
        mixed = "density_matrix" in payload
        if pure == mixed:
            raise ValueError("Provide exactly one of statevector or density_matrix.")
        state = _complex_array(
            payload["statevector"] if pure else payload["density_matrix"],
            name="statevector" if pure else "density_matrix",
            matrix=mixed,
        )
        dimension = 1 << n_modes
        hamiltonian = (
            _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
            if payload.get("hamiltonian") is not None
            else np.zeros((dimension, dimension), dtype=np.complex128)
        )
        if hamiltonian.shape != (dimension, dimension):
            raise ValueError("Hamiltonian dimension does not match n_modes.")
        mode_labels = payload.get("mode_labels")
        diagnostics: dict[str, Any] = {}
        coordinate_spaces: dict[str, Any] = dict(payload.get("coordinate_spaces", {}))
        if pure:
            x_observable = str(payload["x_observable"])
            y_observable = str(payload["y_observable"])
            observable_matrices = payload.get("observable_matrices")
            if observable_matrices:
                observable_matrices = {
                    key: {
                        **{k: v for k, v in spec.items() if k != "matrix"},
                        "matrix": _complex_array(
                            spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True
                        ),
                    }
                    for key, spec in observable_matrices.items()
                }
            mode_space, diagnostics = build_laffita_mode_snapshot(
                state, hamiltonian, n_modes,
                x_observable=x_observable,
                y_observable=y_observable,
                observable_matrices=observable_matrices,
                mode_momenta=payload.get("mode_momenta"),
                mode_labels=mode_labels,
                units=payload.get("units"),
                structural_edges=payload.get("structural_edges", []),
                basis_id=str(payload.get("basis_id", "independent_fermionic_modes")),
            )
            serialized = mode_space.to_dict()
            coordinate_spaces = dict(diagnostics.get("coordinate_spaces", {}))
        else:
            x_observable = payload.get("x_observable")
            y_observable = payload.get("y_observable")
            supplied_space = payload.get("space")
            supplied_mode_nodes = payload.get("mode_nodes")
            if not isinstance(supplied_space, dict) and not supplied_mode_nodes and x_observable and y_observable:
                observable_matrices = payload.get("observable_matrices")
                if observable_matrices:
                    observable_matrices = {
                        key: {
                            **{k: v for k, v in spec.items() if k != "matrix"},
                            "matrix": _complex_array(
                                spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True
                            ),
                        }
                        for key, spec in observable_matrices.items()
                    }
                mode_space, diagnostics = build_laffita_mode_snapshot(
                    state, hamiltonian, n_modes,
                    x_observable=str(x_observable),
                    y_observable=str(y_observable),
                    observable_matrices=observable_matrices,
                    mode_momenta=payload.get("mode_momenta"),
                    mode_labels=mode_labels,
                    units=payload.get("units"),
                    basis_id=str(payload.get("basis_id", "independent_fermionic_modes")),
                )
                serialized = mode_space.to_dict()
                coordinate_spaces = dict(diagnostics.get("coordinate_spaces", {}))
            elif isinstance(supplied_space, dict):
                serialized = dict(supplied_space)
            else:
                serialized = {
                    "nodes": list(supplied_mode_nodes or []),
                    "couplings": list(payload.get("couplings", [])),
                    "polygons": list(payload.get("polygons", [])),
                    "hyperedges": [],
                    "metadata": {"representation": "mixed_state_mode_geometry_if_supplied"},
                }
            serialized.setdefault("nodes", [])
            serialized.setdefault("couplings", [])
            serialized.setdefault("polygons", [])
            serialized.setdefault("hyperedges", [])
            serialized.setdefault("metadata", {})
            gamma = None
            if "statevector" not in payload:
                preliminary = analyze_many_body_laffita(
                    state, n_modes, correlation_max_order=1
                )
                gamma = np.asarray([
                    [complex(value["real"], value["imag"]) for value in row]
                    for row in preliminary["one_body_correlation_matrix"]
                ], dtype=np.complex128)
            diagnostics = {
                "physical_invariants": {
                    "state_norm": float(np.trace(state).real),
                    "particle_number_expectation": float(np.trace(gamma).real) if gamma is not None else None,
                    "natural_occupation_spectrum": (
                        [float(value) for value in np.linalg.eigvalsh(gamma)]
                        if gamma is not None else None
                    ),
                    "energy_expectation": float(np.trace(state @ hamiltonian).real),
                    "fermion_parity_expectation": float(sum(
                        ((-1) ** index.bit_count()) * float(np.real(state[index, index]))
                        for index in range(dimension)
                    )),
                },
                "geometric_invariants": {
                    "topology": None,
                    "polygons": serialized["polygons"],
                    "status": "mode_geometry_supplied_by_caller" if serialized["nodes"] else "geometry_not_supplied_for_mixed_state",
                },
                "coordinate_spaces": coordinate_spaces,
            }

        known_mode_ids = {f"mode:{mode}" for mode in range(n_modes)}
        known_mode_ids.update(str(node["id"]) for node in serialized["nodes"] if "id" in node)
        interaction_hyperedges = _hyperedges_from_payload(
            payload.get("hyperedges", []), known_mode_ids
        )
        interaction_hyperedges.extend(_hyperedges_from_interaction_terms(
            payload.get("interaction_terms", []), n_modes, known_mode_ids
        ))
        serialized["hyperedges"] = interaction_hyperedges

        mode_nodes = []
        for node in serialized["nodes"]:
            metadata = node.get("metadata", {})
            mode_index = metadata.get("mode_index", node.get("mode_index"))
            if mode_index is None:
                continue
            if "R_components" in node:
                o1, o2 = node["R_components"]["O1"], node["R_components"]["O2"]
            else:
                observables = node.get("observables", {})
                o1 = node.get("o1", observables.get(x_observable, 0.0))
                o2 = node.get("o2", observables.get(y_observable, 0.0))
            amplitude = node.get("amplitude", {})
            if "modulus" not in amplitude and "real" not in amplitude:
                occupation = node.get("occupation_probability", metadata.get("occupation_probability", 0.0))
                amplitude = {"real": float(np.sqrt(max(0.0, float(occupation)))), "imag": 0.0}
            mode_nodes.append({
                "mode_index": int(mode_index),
                "o1": float(o1),
                "o2": float(o2),
                "amplitude": amplitude,
            })

        maximum_order = payload.get("correlation_max_order")
        if maximum_order is None and n_modes > 8:
            maximum_order = 2
        analysis = analyze_many_body_laffita(
            state, n_modes,
            mode_labels=mode_labels,
            partial_keys=payload.get("partial_keys"),
            collective_sets=payload.get("collective_sets", []),
            mode_nodes=mode_nodes,
            entanglement_tolerance=float(payload.get("entanglement_tolerance", 1e-10)),
            collective_scale=float(payload.get("collective_scale", 1.0)),
            correlation_max_order=None if maximum_order is None else int(maximum_order),
            parity_superselection=bool(payload.get("parity_superselection", True)),
        )
        interaction_hyperedges.extend(analysis.get("entanglement_hyperedges", []))
        # The returned hypergraph contains two explicitly typed layers:
        # Hamiltonian/interactions and criterion-backed entanglement relations.
        serialized["hyperedges"] = interaction_hyperedges
        partial_memberships = {}
        for group in analysis["partial_configuration_groups"]:
            for mode in group["mode_indices"]:
                partial_memberships.setdefault(str(mode), []).append(group["id"])
        for node in serialized["nodes"]:
            metadata = node.get("metadata", {})
            mode_index = metadata.get("mode_index", node.get("mode_index"))
            node["partial_configuration_groups"] = partial_memberships.get(str(mode_index), [])
            node["collective_groups"] = analysis["node_collective_memberships"].get(str(mode_index), [])
        analysis["correlation_hierarchy"]["truncated_by_complexity_policy"] = bool(
            n_modes > 8 and maximum_order == 2
        )
        partial_group_by_mode = {
            int(mode): group
            for group in analysis["partial_configuration_groups"]
            for mode in group["mode_indices"]
        }
        partial_projection_nodes = []
        for original in serialized["nodes"]:
            projected = dict(original)
            metadata = projected.get("metadata", {})
            mode_index = metadata.get("mode_index", projected.get("mode_index"))
            group = partial_group_by_mode.get(int(mode_index)) if mode_index is not None else None
            if group and group.get("coincident_position") is not None and "position3d" in projected:
                projected["individual_position3d"] = list(projected["position3d"])
                projected["partial_position"] = dict(group["coincident_position"])
                projected["projected_position3d"] = [
                    group["coincident_position"]["x"],
                    group["coincident_position"]["y"],
                    group["coincident_position"]["z"],
                ]
                projected["partial_projection_id"] = group["id"]
                projected["partial_occupation_expectation"] = group.get("partial_occupation_expectation")
            partial_projection_nodes.append(projected)
        partial_projection = {
            "id": "partial:configuration",
            "label": "Coincidencia geométrica por configuración parcial",
            "vertex_semantics": "distinct_complete_modes_projected_by_partial_configuration",
            "nodes": partial_projection_nodes,
            "couplings": serialized["couplings"],
            "polygons": serialized["polygons"],
            "hyperedges": serialized["hyperedges"],
            "preserves_individual_positions": True,
            "partial_map": "pi: complete fermionic mode -> selected partial quantum numbers",
        }
        state_fields = (
            {"statevector": [
                {"real": float(value.real), "imag": float(value.imag)} for value in state
            ]}
            if pure else
            {"density_matrix": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in state
            ]}
        )
        response = {
            "schema_version": "laffita-many-body/1.0",
            "engine": "Representación Fermiónica de Laffita",
            "graph_type": "mode",
            "state_kind": "pure" if pure else "mixed",
            "stateKind": "many_body",
            "x_observable": x_observable,
            "y_observable": y_observable,
            "coordinate_spaces": coordinate_spaces,
            "n_modes": n_modes,
            "mode_count": n_modes,
            "hamiltonian": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in hamiltonian
            ],
            "mode_momenta": payload.get("mode_momenta"),
            "mode_labels": mode_labels,
            "vertex_semantics": "independent_fermionic_field_modes",
            "amplitude_semantics": (
                "complex_basis_amplitudes_retained; mode_embedding_uses_sqrt_occupation_and_relative_coherence"
                if pure else "mixed_density_matrix; mode_occupation_is_not_a_pure_state_amplitude"
            ),
            "space": serialized,
            "partial_configuration_projection": partial_projection,
            "default_state_space": "mode:mode",
            "nodes": serialized["nodes"],
            "couplings": serialized["couplings"],
            "polygons": serialized["polygons"],
            "hyperedges": serialized["hyperedges"],
            "interaction_hyperedges": [
                edge for edge in interaction_hyperedges
                if edge.get("metadata", {}).get("relationship_type") != "entanglement_candidate"
            ],
            "entanglement_hyperedges": analysis.get("entanglement_hyperedges", []),
            "physical_invariants": diagnostics.get("physical_invariants"),
            "geometric_invariants": diagnostics.get("geometric_invariants"),
            **analysis,
            **state_fields,
        }
        return response
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_many_body_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_many_body_input", "message": str(exc)}) from exc


@router.post("/apply-operators")
def apply_operators(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Apply CAR-ordered creation/annihilation processes and return new Laffita geometry."""
    try:
        from .fermionic_geometry import (
            apply_fermionic_operator_sequence,
            expand_operator_request,
        )
        from .laffita_dynamics import (
            build_laffita_fermionic_snapshot,
            build_laffita_mode_snapshot,
        )
        from .laffita_reconfiguration import reconfigure_space

        n_modes = int(payload["n_modes"])
        graph_type = str(payload.get("graph_type", "mode"))
        if graph_type not in {"fock", "mode"}:
            raise ValueError("graph_type must be 'fock' or 'mode'.")
        initial = _complex_array(payload["statevector"], name="statevector")
        dimension = 1 << n_modes
        if initial.size != dimension:
            raise ValueError("Statevector dimension does not match n_modes.")
        hamiltonian = (
            _complex_array(payload["hamiltonian"], name="hamiltonian", matrix=True)
            if payload.get("hamiltonian") is not None
            else np.zeros((dimension, dimension), dtype=np.complex128)
        )
        x_name, y_name = str(payload["x_observable"]), str(payload["y_observable"])
        observable_matrices = payload.get("observable_matrices")
        if observable_matrices:
            observable_matrices = {
                key: {
                    **{k: v for k, v in spec.items() if k != "matrix"},
                    "matrix": _complex_array(
                        spec["matrix"], name=f"observable_matrices.{key}.matrix", matrix=True
                    ),
                }
                for key, spec in observable_matrices.items()
            }
        common = {
            "x_observable": x_name,
            "y_observable": y_name,
            "observable_matrices": observable_matrices,
            "mode_momenta": payload.get("mode_momenta"),
            "units": payload.get("units"),
        }
        if graph_type == "mode":
            common["mode_labels"] = payload.get("mode_labels")
            common["structural_edges"] = payload.get("structural_edges", [])
            common["basis_id"] = str(payload.get("basis_id", "independent_fermionic_modes"))
            build_snapshot = build_laffita_mode_snapshot
        else:
            common["basis_id"] = str(payload.get("basis_id", "occupation"))
            build_snapshot = build_laffita_fermionic_snapshot

        source_space, source_diagnostics = build_snapshot(initial, hamiltonian, n_modes, **common)
        current = initial.copy()
        expanded_operations = []
        norm_factors = []
        requests = payload.get("operations", [])
        if not isinstance(requests, list):
            raise ValueError("operations must be a JSON array.")
        for request in requests:
            if not isinstance(request, dict):
                raise ValueError("Each fermionic operator request must be an object.")
            expanded = expand_operator_request(request, n_modes)
            current, factor = apply_fermionic_operator_sequence(current, n_modes, expanded)
            expanded_operations.append({"request": request, "ladder_steps": expanded})
            norm_factors.append(float(factor))
        target_space, diagnostics = build_snapshot(current, hamiltonian, n_modes, **common)
        transition = reconfigure_space(source_space, target_space).to_dict()
        serialized = target_space.to_dict()
        known_vertices = {str(node["id"]) for node in serialized["nodes"]}
        interaction_hyperedges = _hyperedges_from_payload(
            payload.get("hyperedges", []), known_vertices
        )
        if payload.get("interaction_terms"):
            if graph_type != "mode":
                raise ValueError("Explicit interaction_terms map to mode hyperedges; request graph_type='mode'.")
            interaction_hyperedges.extend(_hyperedges_from_interaction_terms(
                payload.get("interaction_terms"), n_modes, known_vertices
            ))
        serialized["hyperedges"] = interaction_hyperedges
        response = {
            "schema_version": "laffita-operator-state/1.0",
            "engine": "Representación Fermiónica de Laffita",
            "stateKind": "operator_transformed",
            "graph_type": graph_type,
            "n_modes": n_modes,
            "mode_count": n_modes,
            "hamiltonian": [
                [{"real": float(value.real), "imag": float(value.imag)} for value in row]
                for row in hamiltonian
            ],
            "mode_momenta": payload.get("mode_momenta"),
            "mode_labels": payload.get("mode_labels"),
            "units": payload.get("units"),
            "coordinate_spaces": diagnostics.get("coordinate_spaces", {}),
            "vertex_semantics": (
                "independent_fermionic_field_modes" if graph_type == "mode"
                else "complete_fermionic_fock_configurations"
            ),
            "basis_id": serialized["metadata"].get("basis_id"),
            "amplitude_semantics": (
                "sqrt_mode_occupation_with_coherences_stored_separately" if graph_type == "mode"
                else "complex_probability_amplitude_in_selected_basis"
            ),
            "nodes": serialized["nodes"],
            "couplings": serialized["couplings"],
            "polygons": serialized["polygons"],
            "geometryCycles": serialized["polygons"],
            "hyperedges": serialized["hyperedges"],
            "space": serialized,
            "statevector": [
                {"real": float(value.real), "imag": float(value.imag)}
                for value in current
            ],
            "expanded_operations": expanded_operations,
            "operator_norm_factors": norm_factors,
            "total_operator_norm_factor": float(np.prod(norm_factors)) if norm_factors else 1.0,
            "reconfiguration": transition,
            "source_physical_invariants": source_diagnostics["physical_invariants"],
            "source_geometric_invariants": source_diagnostics["geometric_invariants"],
            "physical_invariants": diagnostics["physical_invariants"],
            "geometric_invariants": diagnostics["geometric_invariants"],
        }
        from .laffita_invariants import compare_laffita_snapshots
        response["before_after_invariant_comparison"] = compare_laffita_snapshots([
            {
                "physical_invariants": source_diagnostics["physical_invariants"],
                "geometric_invariants": source_diagnostics["geometric_invariants"],
            },
            {
                "physical_invariants": diagnostics["physical_invariants"],
                "geometric_invariants": diagnostics["geometric_invariants"],
            },
        ])
        if graph_type == "mode":
            response["default_state_space"] = "mode:mode"
            response["fermionic_mode_geometry"] = {
                "default_representation": "mode",
                "coordinate_spaces": diagnostics.get("coordinate_spaces", {}),
                "representations": [{
                    "id": "mode", "label": "Modos fermiónicos independientes",
                    "nodes": serialized["nodes"], "couplings": serialized["couplings"],
                    "cycles": serialized["polygons"],
                }],
            }
            response["state_representations"] = []
        else:
            response["default_state_space"] = "occupation"
            response["state_representations"] = [{
                "id": "occupation", "label": "Configuraciones completas de Fock",
                "nodes": serialized["nodes"], "couplings": serialized["couplings"],
                "cycles": serialized["polygons"],
            }]
            response["fermionic_mode_geometry"] = {}
        return response
    except KeyError as exc:
        raise HTTPException(status_code=422, detail={"code": "missing_operator_input", "field": str(exc)}) from exc
    except (TypeError, ValueError, OverflowError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_operator_sequence", "message": str(exc)}) from exc
