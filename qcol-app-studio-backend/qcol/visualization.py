"""Physics-to-visualization projection for the embedded Quantum App connector.

This module is read-only: it consumes a completed in-memory RunRecord and
returns a JSON-safe projection. It does not alter VQE, optimize parameters,
diagonalize a reference Hamiltonian, or fabricate missing observables.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any, Dict, Mapping

import cirq
import numpy as np
from openfermion import get_sparse_operator

from qcol.laffita_space import LaffitaCoupling, LaffitaNode, LaffitaPolygon, LaffitaSpace
from qcol.fermionic_geometry import (
    apply_fermionic_operator_sequence,
    build_fermionic_mode_geometry,
    build_fermionic_occupation_lattice,
    expand_operator_request,
    _cycles,
)


SCHEMA_VERSION = "qsv-physics/1.1"
MAX_VISUAL_QUBITS = 8
MATRIX_TOLERANCE = 1e-10


def _cirq_statevector_index(occupied_modes: tuple[int, ...], n_modes: int) -> int:
    """Index a set of occupied modes in Cirq's explicit q[0]..q[n-1] order."""
    return int(sum(1 << (n_modes - 1 - int(mode)) for mode in occupied_modes))


def _openfermion_matrix_index(occupied_modes: tuple[int, ...], n_modes: int) -> int:
    """OpenFermion get_sparse_operator uses mode 0 as the most-significant bit."""
    return int(sum(1 << (n_modes - 1 - int(mode)) for mode in occupied_modes))


def _complex_json(value: complex) -> Dict[str, float]:
    return {"real": float(np.real(value)), "imag": float(np.imag(value))}

def _declared_mode_momenta(mapping_metadata: Mapping[str, Any], n_qubits: int):
    """Return mode momenta only when every mode explicitly declares one."""
    raw = mapping_metadata.get("mode_labels", ())
    if isinstance(raw, str):
        raw = [line.strip() for line in raw.splitlines() if line.strip()]
    if not isinstance(raw, (list, tuple)) or len(raw) != n_qubits:
        return None
    if all(isinstance(item, Mapping) and "index" in item for item in raw):
        try:
            raw = sorted(raw, key=lambda item: int(item["index"]))
        except (TypeError, ValueError):
            return None
        if [int(item["index"]) for item in raw] != list(range(n_qubits)):
            return None
    values = []
    for item in raw:
        if not isinstance(item, Mapping):
            return None
        metadata = item.get("metadata", {})
        if not isinstance(metadata, Mapping):
            return None
        value = metadata.get("momentum", metadata.get("p"))
        if value is None:
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if not np.isfinite(value):
            return None
        values.append(value)
    return tuple(values)


def _normalized_mode_labels(mapping_metadata: Mapping[str, Any], n_qubits: int):
    raw = mapping_metadata.get("mode_labels", ())
    if isinstance(raw, str):
        raw = [line.strip() for line in raw.splitlines() if line.strip()]
    if not isinstance(raw, (list, tuple)) or len(raw) != n_qubits:
        return raw
    if all(isinstance(item, Mapping) and "index" in item for item in raw):
        raw = sorted(raw, key=lambda item: int(item["index"]))
    normalized = []
    for index, item in enumerate(raw):
        if isinstance(item, Mapping):
            metadata = item.get("metadata", {})
            metadata = metadata if isinstance(metadata, Mapping) else {}
            normalized.append({**dict(item), **dict(metadata), "index": index})
        else:
            normalized.append({"index": index, "label": str(item)})
    return normalized


def _occupation_momentum(occupation: tuple[int, ...], mode_momenta):
    if mode_momenta is None:
        return None
    return float(sum(mode_momenta[index] for index in occupation))

def _declared_observable_matrices(artifact: Any, n_qubits: int):
    """Materialize optional model-supplied Hermitian observables for this basis.

    Plugins may expose artifact.visualization_observables as
    {id: operator} or {id: {operator, label, unit}}. Operators must be
    OpenFermion-compatible and act on the mapped qubit register.
    """
    declared = getattr(artifact, "visualization_observables", {}) or {}
    if not declared:
        crosschecks = getattr(artifact, "crosscheck_payloads", {}) or {}
        if isinstance(crosschecks, Mapping):
            declared = crosschecks.get("visualization_observables", {}) or {}
    if not isinstance(declared, Mapping):
        return {}
    matrices = {}
    for raw_id, raw_spec in declared.items():
        observable_id = str(raw_id).strip()
        if not observable_id or observable_id in {"energy", "basis_index"}:
            continue
        spec = raw_spec if isinstance(raw_spec, Mapping) and "operator" in raw_spec else {"operator": raw_spec}
        try:
            matrix = np.asarray(
                get_sparse_operator(spec["operator"], n_qubits=n_qubits).toarray(),
                dtype=np.complex128,
            )
        except Exception:
            continue
        if matrix.shape != (1 << n_qubits, 1 << n_qubits):
            continue
        if not np.allclose(matrix, matrix.conj().T, atol=1e-9):
            continue
        matrices[observable_id] = {
            "matrix": matrix,
            "label": str(spec.get("label", observable_id)),
            "unit": str(spec.get("unit", "unspecified")),
        }
    return matrices


def _build_state_representations(
    statevector: np.ndarray,
    matrix_indices: tuple[int, ...],
    occupations: tuple[tuple[int, ...], ...],
    n_qubits: int,
    hamiltonian: np.ndarray,
    observable_matrices: Mapping[str, Any],
    mode_momenta,
    momentum_unit: str,
    energy_unit: str,
):
    """Expand the same physical state in computational, momentum, energy and declared observable bases.

    Each representation is an eigenbasis of its defining Hermitian operator.
    X/Y values are expectation values of observables in each basis vector;
    Z is the complex expansion coefficient of the state in that basis.
    """
    sector_h = hamiltonian[np.ix_(matrix_indices, matrix_indices)]
    psi = np.asarray([statevector[index] for index in matrix_indices], dtype=np.complex128)
    dim = len(matrix_indices)
    identity = np.eye(dim, dtype=np.complex128)
    position_spec = observable_matrices.get("position")
    position_matrix = (
        position_spec["matrix"][np.ix_(matrix_indices, matrix_indices)]
        if position_spec is not None else identity
    )
    bases = [{
        "id": "position" if position_spec is not None else "occupation",
        "label": (
            position_spec["label"] if position_spec is not None
            else "Configuración de Fock (base ocupacional; no se presupone posición)"
        ),
        "unit": position_spec["unit"] if position_spec is not None else "configuración",
        "matrix": position_matrix,
    }]
    if "momentum" in observable_matrices:
        momentum_spec = observable_matrices["momentum"]
        bases.append({
            "id": "momentum", "label": momentum_spec["label"], "unit": momentum_spec["unit"],
            "matrix": momentum_spec["matrix"][np.ix_(matrix_indices, matrix_indices)],
        })
    elif mode_momenta is not None:
        # matrix_indices follows the same combinations() order as the sector basis.
        particle_number = int(matrix_indices[0]).bit_count()
        occupations = tuple(combinations(range(len(mode_momenta)), particle_number))
        pdiag = np.asarray([_occupation_momentum(occ, mode_momenta) for occ in occupations], dtype=float)
        bases.append({"id": "momentum", "label": "Momento", "unit": momentum_unit, "matrix": np.diag(pdiag)})
    if np.allclose(sector_h, sector_h.conj().T, atol=1e-9):
        bases.append({"id": "energy", "label": "Energía", "unit": energy_unit, "matrix": sector_h})
    for key, spec in observable_matrices.items():
        if key in {"momentum", "energy", "position"}:
            continue
        full = spec["matrix"]
        restricted = full[np.ix_(matrix_indices, matrix_indices)]
        bases.append({"id": key, "label": spec["label"], "unit": spec["unit"], "matrix": restricted})

    observable_ops = {"energy": sector_h}
    observable_ops.update({
        key: spec["matrix"][np.ix_(matrix_indices, matrix_indices)]
        for key, spec in observable_matrices.items()
    })
    if mode_momenta is not None and "momentum" not in observable_ops:
        particle_number = int(matrix_indices[0]).bit_count()
        occupations = tuple(combinations(range(len(mode_momenta)), particle_number))
        observable_ops["momentum"] = np.diag([
            _occupation_momentum(occ, mode_momenta) for occ in occupations
        ])
    spaces = [
        {"id": "basis_index", "label": "Índice de base (auxiliar; no es observable físico)", "unit": "índice", "available": True},
        {"id": "energy", "label": "Energía", "unit": energy_unit, "available": True},
        *[
            {"id": key, "label": spec["label"], "unit": spec["unit"], "available": True}
            for key, spec in observable_matrices.items() if key != "energy"
        ],
    ]
    if mode_momenta is not None and "momentum" not in observable_ops:
        spaces.append({"id": "momentum", "label": "Momento", "unit": momentum_unit, "available": True})
    representations = []
    for basis in bases:
        operator = np.asarray(basis["matrix"], dtype=np.complex128)
        if operator.shape != (dim, dim) or not np.allclose(operator, operator.conj().T, atol=1e-9):
            continue
        if basis["id"] == "occupation":
            # The default occupation/configuration basis is canonical; do not
            # let a degenerate identity eigensolve rotate its basis vectors.
            eigenvalues = np.zeros(dim, dtype=float)
            eigenvectors = identity
        else:
            try:
                eigenvalues, eigenvectors = np.linalg.eigh(operator)
            except np.linalg.LinAlgError:
                continue
        coefficients = eigenvectors.conj().T @ psi
        reference_coefficient = next(
            (value for value in coefficients if abs(value) > MATRIX_TOLERANCE),
            1.0 + 0.0j,
        )
        reference_phase = float(np.angle(reference_coefficient))
        nodes = []
        for index, (eigenvalue, vector, coefficient) in enumerate(zip(eigenvalues, eigenvectors.T, coefficients)):
            values = {
                key: float(np.real(np.vdot(vector, obs @ vector)))
                for key, obs in observable_ops.items()
            }
            node = {
                "id": f"{basis['id']}:{index}",
                "label": f"{basis['id']} · {index}",
                "basis_index": index,
                "basis_eigenvalue": (
                    None if basis["id"] == "occupation"
                    else float(np.real(eigenvalue))
                ),
                "amplitude": _complex_json(complex(coefficient)),
                "probability": float(abs(coefficient) ** 2),
                "relative_phase": (
                    float(np.angle(np.exp(1j * (np.angle(coefficient) - reference_phase))))
                    if abs(coefficient) > MATRIX_TOLERANCE else None
                ),
                "observables": values,
                "energy": values.get("energy"),
                "momentum": values.get("momentum"),
            }
            if basis["id"] == "occupation":
                occupation = occupations[index]
                bitstring = "".join("1" if mode in occupation else "0" for mode in range(n_qubits))
                node.update({
                    "id": bitstring,
                    "label": "|" + bitstring + "⟩",
                    "bitstring": bitstring,
                    "occupation": list(occupation),
                    "particle_number": len(occupation),
                })
            nodes.append(node)
        transformed_hamiltonian = eigenvectors.conj().T @ sector_h @ eigenvectors
        adjacency = {i: set() for i in range(dim)}
        couplings = []
        for left in range(dim):
            for right in range(left + 1, dim):
                value = complex(transformed_hamiltonian[left, right])
                if abs(value) <= MATRIX_TOLERANCE:
                    continue
                adjacency[left].add(right)
                adjacency[right].add(left)
                couplings.append({
                    "source": nodes[left]["id"],
                    "target": nodes[right]["id"],
                    "source_index": left,
                    "target_index": right,
                    "value": _complex_json(value),
                    "magnitude": float(abs(value)),
                    "label": f"H({left},{right})",
                })
        representations.append({
            "id": basis["id"],
            "label": basis["label"],
            "unit": basis["unit"],
            "basis_dimension": dim,
            "nodes": nodes,
            "couplings": couplings,
            "cycles": [{"vertices": cycle} for cycle in _cycles(adjacency)],
        })
    return representations, spaces


def _serialize_laffita_mode_representations(mode_geometry: Mapping[str, Any]) -> Dict[str, Any]:
    """Materialize every mode-basis view as a proper LaffitaSpace node graph.

    The raw mode solver stores observables in a dictionary. The visual/API
    contract needs explicit (O1,O2,A) nodes so geometry and topology endpoints
    can consume the same objects that the renderer displays.
    """
    coordinate_spaces = dict(mode_geometry.get("coordinate_spaces", {}))
    x_name = coordinate_spaces.get("default_x")
    y_name = coordinate_spaces.get("default_y")
    if not x_name or not y_name:
        raise ValueError("The mode geometry has no declared default physical X/Y observables.")

    converted = []
    for representation in mode_geometry.get("representations", []):
        raw_nodes = representation.get("nodes", [])
        nodes = []
        ids = [str(item["id"]) for item in raw_nodes]
        for index, raw in enumerate(raw_nodes):
            observables = raw.get("observables", {})
            if x_name not in observables or y_name not in observables:
                raise ValueError(
                    f"Mode representation {representation.get('id')} lacks {x_name!r}/{y_name!r}."
                )
            occupation = float(raw.get("occupation_probability", 0.0))
            metadata = {
                "mode_index": int(raw.get("mode_index") if raw.get("mode_index") is not None else raw.get("basis_index", index)),
                "basis_index": int(raw.get("basis_index", index)),
                "amplitude_kind": "sqrt_mode_occupation",
                "amplitude_phase_known": False,
                "amplitude_phase_gauge": "not_applicable_to_nonnegative_occupation_coordinate",
                "amplitude_phase_semantics": "relative phases belong to the one-body coherence matrix, not to the real nonnegative mode coordinate",
                "occupation_probability": occupation,
                "relative_phase": raw.get("relative_phase"),
                "coherence_row": raw.get("coherence_row", []),
                "superposition_group": raw.get("superposition_group"),
                "vertex_semantics": "independent_fermionic_field_mode",
                "x_observable": x_name,
                "y_observable": y_name,
                "observables": dict(observables),
            }
            nodes.append(LaffitaNode(
                id=str(raw["id"]),
                o1=float(observables[x_name]),
                o2=float(observables[y_name]),
                amplitude_real=float(np.sqrt(max(0.0, occupation))),
                amplitude_imag=0.0,
                metadata=metadata,
            ))

        couplings = []
        for edge in representation.get("couplings", []):
            value = edge.get("value", {})
            weight = complex(float(value.get("real", 0.0)), float(value.get("imag", 0.0)))
            couplings.append(LaffitaCoupling(
                source=str(edge["source"]),
                target=str(edge["target"]),
                weight_real=float(weight.real),
                weight_imag=float(weight.imag),
                label=str(edge.get("label", "one-body mode coupling")),
                directed=bool(edge.get("directed", False)),
                structural=True,
                active=bool(edge.get("active", abs(weight) > MATRIX_TOLERANCE)),
                metadata={
                    "physical_origin": "one-body Hamiltonian",
                    "coherence": edge.get("coherence"),
                    **dict(edge.get("metadata", {})),
                },
            ))

        polygons = []
        for cycle_index, cycle in enumerate(representation.get("cycles", [])):
            vertices = []
            for vertex in cycle.get("vertices", []):
                if isinstance(vertex, int):
                    if vertex < 0 or vertex >= len(ids):
                        raise ValueError("A mode cycle references an invalid vertex index.")
                    vertices.append(ids[vertex])
                else:
                    value = str(vertex)
                    if value not in ids:
                        raise ValueError(f"A mode cycle references unknown vertex {value!r}.")
                    vertices.append(value)
            if len(vertices) >= 3:
                polygons.append(LaffitaPolygon(
                    id=str(cycle.get("id", f"{representation.get('id', 'mode')}_cycle_{cycle_index+1}")),
                    vertices=tuple(vertices),
                ))

        space = LaffitaSpace(
            nodes=tuple(nodes),
            couplings=tuple(couplings),
            polygons=tuple(polygons),
            name="Espacio de Laffita · " + str(representation.get("label", representation.get("id", "modos"))),
            metadata={
                "representation": "independent_fermionic_field_modes",
                "basis_id": str(representation.get("id", "mode")),
                "x_observable": x_name,
                "y_observable": y_name,
                "amplitude_semantics": "sqrt_mode_occupation_with_coherences_stored_separately",
            },
        )
        serialized = space.to_dict()
        edge_lengths = [
            float(np.linalg.norm(space.rendered_edge_vector(edge.source, edge.target)))
            for edge in space.couplings
        ]
        converted.append({
            **dict(representation),
            "nodes": serialized["nodes"],
            "couplings": serialized["couplings"],
            "cycles": serialized["polygons"],
            "space": serialized,
            "geometric_invariants": {
                "edge_count": len(space.couplings),
                "cycle_count": len(space.polygons),
                "total_edge_length": float(sum(edge_lengths)),
                "reference_cycle_perimeters": [item["perimeter"] for item in serialized["polygons"]],
                "reference_cycle_area_vector_norms": [
                    float(np.linalg.norm(item["area_vector"])) if item.get("area_vector") is not None else None
                    for item in serialized["polygons"]
                ],
                "universally_conserved": False,
                "coordinate_axes": {"x": x_name, "y": y_name, "z": "sqrt_mode_occupation"},
            },
        })
    return {
        **dict(mode_geometry),
        "representations": converted,
        "coordinate_spaces": coordinate_spaces,
        "default_representation": mode_geometry.get("default_representation", "mode"),
        "vertex_semantics": "independent_fermionic_field_modes",
    }


def _unavailable(run_id: str, reason: str) -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "available": False,
        "reason": reason,
        "nodes": [],
        "couplings": [],
    }


def build_visualization_payload(record: Any) -> Dict[str, Any]:
    """Build an honest VQE-state projection from one completed JW RunRecord.

    The vector is the noiseless Cirq simulation of the *optimized ansatz circuit*
    at VQE's final parameters, not the independently diagonalized exact reference.
    """
    run_id = str(getattr(record, "run_id", "") or "")
    if getattr(record, "status", None) != "completed":
        return _unavailable(run_id, "A completed run is required.")
    artifact = getattr(record, "artifact", None)
    result = getattr(record, "result", None)
    if artifact is None or result is None:
        return _unavailable(run_id, "The in-memory scientific artifact/result is unavailable.")
    if str(getattr(artifact, "mapping", "")).strip().lower() not in {"jordan_wigner", "jordan_wigner.v1", "jordan-wigner", "jordan–wigner", "jw"}:
        return _unavailable(run_id, "This first visual projection supports Jordan–Wigner runs only.")
    if str(getattr(result, "task_id", "")) != "ground_state_energy":
        return _unavailable(run_id, "This projection currently supports VQE ground-state runs only.")

    n_qubits = int(getattr(artifact, "n_qubits", 0) or 0)
    if not 1 <= n_qubits <= MAX_VISUAL_QUBITS:
        return _unavailable(run_id, "The visualization projection supports 1–8 qubits.")
    symbols = tuple(getattr(artifact, "parameter_symbols", ()) or ())
    values = tuple(getattr(result, "final_parameters", ()) or ())
    if len(symbols) != len(values):
        return _unavailable(run_id, "Final VQE parameters do not match the ansatz parameter schema.")

    realization = (getattr(artifact, "provenance", {}) or {}).get("quantum_realization", {})
    initial_meta = realization.get("initial_state", {}) if isinstance(realization, Mapping) else {}
    occupied_raw = initial_meta.get("occupied_indices") if isinstance(initial_meta, Mapping) else None
    if occupied_raw is None:
        return _unavailable(run_id, "The realization does not retain its initial-state occupation metadata.")
    occupied = tuple(sorted(int(index) for index in occupied_raw))
    if len(set(occupied)) != len(occupied) or any(i < 0 or i >= n_qubits for i in occupied):
        return _unavailable(run_id, "The declared initial occupation is invalid for the mapped qubit order.")

    circuit = getattr(artifact, "ansatz_template", None)
    if not isinstance(circuit, cirq.Circuit):
        return _unavailable(run_id, "The retained ansatz template is not a Cirq circuit.")
    resolver = cirq.ParamResolver({str(symbol): float(value) for symbol, value in zip(symbols, values)})
    qubits = tuple(cirq.LineQubit.range(n_qubits))

    # realization.py composes initial_state.circuit + ansatz. The template is
    # already prepared, so simulation must start from the all-zero register.
    try:
        simulation = cirq.Simulator(dtype=np.complex128).simulate(
            circuit,
            param_resolver=resolver,
            qubit_order=qubits,
            initial_state=0,
        )
        statevector = np.asarray(simulation.final_state_vector, dtype=np.complex128)
    except Exception as exc:
        return _unavailable(run_id, "Cirq could not reconstruct the optimized ansatz state: " + str(exc)[:240])

    norm = float(np.vdot(statevector, statevector).real)
    if not np.isfinite(norm) or abs(norm - 1.0) > 1e-7:
        return _unavailable(run_id, "The reconstructed ansatz state failed the unit-norm check.")

    try:
        hamiltonian = get_sparse_operator(artifact.hamiltonian_payload, n_qubits=n_qubits).toarray()
        hamiltonian = np.asarray(hamiltonian, dtype=np.complex128)
    except Exception as exc:
        return _unavailable(run_id, "Could not materialize the retained mapped Hamiltonian: " + str(exc)[:240])
    if hamiltonian.shape != (1 << n_qubits, 1 << n_qubits):
        return _unavailable(run_id, "Mapped Hamiltonian dimension does not match the declared qubit count.")
    if not np.allclose(hamiltonian, hamiltonian.conj().T, atol=1e-9):
        return _unavailable(run_id, "Mapped Hamiltonian is not Hermitian within tolerance.")

    particle_number = len(occupied)
    mapping_metadata = realization.get("mapping_metadata", {})
    if not isinstance(mapping_metadata, Mapping):
        mapping_metadata = {}
    mode_momenta = _declared_mode_momenta(mapping_metadata, n_qubits)
    mode_labels = _normalized_mode_labels(mapping_metadata, n_qubits)
    observable_matrices = _declared_observable_matrices(artifact, n_qubits)
    occupations = tuple(combinations(range(n_qubits), particle_number))
    cirq_indices = tuple(_cirq_statevector_index(item, n_qubits) for item in occupations)
    matrix_indices = tuple(_openfermion_matrix_index(item, n_qubits) for item in occupations)
    statevector_openfermion_order = np.zeros_like(statevector)
    for cirq_index, matrix_index in zip(cirq_indices, matrix_indices):
        statevector_openfermion_order[matrix_index] = statevector[cirq_index]
    sector_norm = float(sum(abs(statevector_openfermion_order[index]) ** 2 for index in matrix_indices))
    if abs(sector_norm - 1.0) > 1e-7:
        return _unavailable(run_id, "The optimized circuit does not remain inside the declared fixed-particle sector.")
    nodes = []
    for occupation, cirq_index, matrix_index in zip(occupations, cirq_indices, matrix_indices):
        amplitude = complex(statevector[cirq_index])
        bitstring = "".join("1" if mode in occupation else "0" for mode in range(n_qubits))
        nodes.append({
            "id": bitstring,
            "label": "|" + bitstring + "⟩",
            "bitstring": bitstring,
            "occupation": list(occupation),
            "momentum": (
                float(np.real(observable_matrices["momentum"]["matrix"][matrix_index, matrix_index]))
                if "momentum" in observable_matrices
                else _occupation_momentum(occupation, mode_momenta)
            ),
            "energy": float(np.real(hamiltonian[matrix_index, matrix_index])),
            "amplitude": _complex_json(amplitude),
            "observables": {
                key: float(np.real(spec["matrix"][matrix_index, matrix_index]))
                for key, spec in observable_matrices.items()
            },
        })

    couplings = []
    for left_pos, left_index in enumerate(matrix_indices):
        for right_pos in range(left_pos + 1, len(matrix_indices)):
            right_index = matrix_indices[right_pos]
            value = complex(hamiltonian[left_index, right_index])
            if abs(value) <= MATRIX_TOLERANCE:
                continue
            couplings.append({
                "source": nodes[left_pos]["id"],
                "target": nodes[right_pos]["id"],
                "value": _complex_json(value),
                "magnitude": float(abs(value)),
                "label": f"{value.real:.5g}{value.imag:+.5g}i",
            })

    measured_energy = getattr(result, "reconstructed_energy", None)
    statevector_energy = complex(np.vdot(statevector_openfermion_order, hamiltonian @ statevector_openfermion_order))
    momentum_unit = str(mapping_metadata.get("momentum_unit", "unidad de momento"))
    state_representations, state_observable_spaces = _build_state_representations(
        statevector_openfermion_order, matrix_indices, occupations, n_qubits, hamiltonian,
        observable_matrices, mode_momenta, momentum_unit,
        (getattr(artifact, "units", {}) or {}).get("energy", "unspecified"),
    )
    mode_geometry = build_fermionic_mode_geometry(
        statevector_openfermion_order,
        hamiltonian,
        n_qubits,
        observable_matrices=observable_matrices,
        mode_momenta=mode_momenta,
        mode_labels=mode_labels,
        units={
            "energy": (getattr(artifact, "units", {}) or {}).get("energy", "unspecified"),
            "momentum": momentum_unit,
        },
        structural_edges=mapping_metadata.get("structural_edges", mapping_metadata.get("mode_edges", [])),
    )
    mode_geometry = _serialize_laffita_mode_representations(mode_geometry)
    occupation_lattice = build_fermionic_occupation_lattice(
        statevector_openfermion_order, hamiltonian, n_qubits,
        observable_matrices=observable_matrices, mode_momenta=mode_momenta,
        units={
            "energy": (getattr(artifact, "units", {}) or {}).get("energy", "unspecified"),
            "momentum": momentum_unit,
        },
    )
    occupation_representation = {
        "id": "occupation",
        "label": "Configuraciones completas de Fock",
        "nodes": occupation_lattice["nodes"],
        "couplings": occupation_lattice["couplings"],
        "cycles": occupation_lattice["cycles"],
    }
    occupation_lattice["representations"] = [
        occupation_representation,
        *[item for item in state_representations if item["id"] != "occupation"],
    ]
    occupation_lattice["default_representation"] = (
        "position" if "position" in observable_matrices else "occupation"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "available": True,
        "task_id": str(result.task_id),
        "model_id": str(getattr(artifact, "model_id", "")),
        "mapping_id": "jordan_wigner.v1",
        "n_qubits": n_qubits,
        "n_modes": n_qubits,
        "mode_count": n_qubits,
        "statevector": [_complex_json(value) for value in statevector_openfermion_order],
        "hamiltonian": [
            [_complex_json(value) for value in row] for row in hamiltonian
        ],
        "mode_labels": mode_labels,
        "mode_momenta": mode_momenta,
        "observable_matrices": {
            key: {
                "label": spec.get("label", key),
                "unit": spec.get("unit", "unspecified"),
                "matrix": [
                    [_complex_json(value) for value in row] for row in spec["matrix"]
                ],
            }
            for key, spec in observable_matrices.items()
        },
        "units": getattr(artifact, "units", {}) or {},
        "qubit_order": "mode_0_is_most_significant_bit",
        "basis_id": f"jw_fixed_particle_number_{particle_number}",
        "sector": {"particle_number": particle_number, "basis_dimension": len(matrix_indices)},
        "stateKind": "ground",
        "state_source": "optimized_vqe_ansatz_ideal_cirq_reconstruction",
        "reference_state_included": False,
        "energy": None if measured_energy is None else float(measured_energy),
        "energyUnit": (getattr(artifact, "units", {}) or {}).get("energy", "unspecified"),
        "statevector_energy": float(statevector_energy.real),
        "statevector_energy_imaginary_residual": float(statevector_energy.imag),
        "state_norm": norm,
        "sector_probability": sector_norm,
        "basisLabel": f"Base JW de ocupación · N={particle_number} · {n_qubits} qubits",
        "coordinate_spaces": {
            "x": [
                {"id": "momentum", "label": "Momento total p", "unit": mapping_metadata.get("momentum_unit", "unidad de momento"), "available": mode_momenta is not None or "momentum" in observable_matrices},
                {"id": "basis_index", "label": "Índice de base", "unit": "índice", "available": True},
                *[
                    {"id": "observable:" + key, "label": spec["label"] + " · ⟨i|O|i⟩", "unit": spec["unit"], "available": True}
                    for key, spec in observable_matrices.items() if key != "momentum"
                ],
            ],
            "y": [
                {"id": "energy", "label": "Energía diagonal ⟨i|H|i⟩", "unit": (getattr(artifact, "units", {}) or {}).get("energy", "unspecified"), "available": True},
                *[
                    {"id": "observable:" + key, "label": spec["label"] + " · ⟨i|O|i⟩", "unit": spec["unit"], "available": True}
                    for key, spec in observable_matrices.items() if key != "momentum"
                ],
            ],
            "z": {"id": "amplitude", "label": "Amplitud de probabilidad", "available": True},
            "default_x": "momentum" if (mode_momenta is not None or "momentum" in observable_matrices) else "basis_index",
            "default_y": "energy",
        },
        "modelLabel": "General spin-orbital · Jordan–Wigner",
        "nodes": occupation_lattice["nodes"],
        "fock_configuration_nodes": occupation_lattice["nodes"],
        "state_representations": occupation_lattice["representations"],
        "fermionic_mode_geometry": mode_geometry,
        "fock_occupation_lattice": occupation_lattice,
        "state_observable_spaces": state_observable_spaces,
        "default_state_space": "mode:" + str(mode_geometry.get("default_representation", "mode")),
        "couplings": occupation_lattice["couplings"],
        "provenance": {
            "run_id": run_id,
            "artifact_id": str(getattr(artifact, "artifact_id", "")),
            "task_id": str(result.task_id),
            "state_is_exact_reference": False,
            "state_is_ideal_simulation_of_optimized_ansatz": True,
            "momentum_available": mode_momenta is not None or "momentum" in observable_matrices,
            "diagonal_energy_definition": "Re(<i|H_JW|i>)",
            "coupling_definition": "<i|H_JW|j>",
            "momentum_definition": ("diagonal matrix element of the declared momentum operator" if "momentum" in observable_matrices else "sum of explicitly declared occupied-mode momenta") if (mode_momenta is not None or "momentum" in observable_matrices) else None,
        },
    }


def build_operator_visualization_payload(record: Any, operations: list[Mapping[str, Any]]) -> Dict[str, Any]:
    """Apply CAR-correct ladder operators to the optimized VQE state and rebuild its geometry."""
    if not isinstance(operations, list) or len(operations) > 32:
        raise ValueError("Provide an operator sequence containing at most 32 operations.")
    base = build_visualization_payload(record)
    if not base.get("available"):
        raise ValueError(base.get("reason", "The source run has no available fermionic state."))
    parity_before = base["fock_occupation_lattice"]["physical_invariants"]["fermion_parity_expectation"]
    artifact = getattr(record, "artifact", None)
    result = getattr(record, "result", None)
    n_modes = int(getattr(artifact, "n_qubits", 0) or 0)
    symbols = tuple(getattr(artifact, "parameter_symbols", ()) or ())
    values = tuple(getattr(result, "final_parameters", ()) or ())
    circuit = getattr(artifact, "ansatz_template", None)
    if not isinstance(circuit, cirq.Circuit):
        raise ValueError("The retained optimized ansatz circuit is unavailable.")
    resolver = cirq.ParamResolver({str(symbol): float(value) for symbol, value in zip(symbols, values)})
    qubits = tuple(cirq.LineQubit.range(n_modes))
    simulation = cirq.Simulator(dtype=np.complex128).simulate(
        circuit, param_resolver=resolver, qubit_order=qubits, initial_state=0,
    )
    cirq_state = np.asarray(simulation.final_state_vector, dtype=np.complex128)
    statevector = np.zeros_like(cirq_state)
    for particle_number in range(n_modes + 1):
        for occupation in combinations(range(n_modes), particle_number):
            ci = _cirq_statevector_index(occupation, n_modes)
            oi = _openfermion_matrix_index(occupation, n_modes)
            statevector[oi] = cirq_state[ci]
    hamiltonian = np.asarray(
        get_sparse_operator(artifact.hamiltonian_payload, n_qubits=n_modes).toarray(),
        dtype=np.complex128,
    )
    realization = (getattr(artifact, "provenance", {}) or {}).get("quantum_realization", {})
    mapping_metadata = realization.get("mapping_metadata", {}) if isinstance(realization, Mapping) else {}
    if not isinstance(mapping_metadata, Mapping):
        mapping_metadata = {}
    mode_momenta = _declared_mode_momenta(mapping_metadata, n_modes)
    mode_labels = _normalized_mode_labels(mapping_metadata, n_modes)
    observable_matrices = _declared_observable_matrices(artifact, n_modes)
    units = getattr(artifact, "units", {}) or {}
    before_geometry = build_fermionic_mode_geometry(
        statevector, hamiltonian, n_modes, observable_matrices=observable_matrices,
        mode_momenta=mode_momenta, mode_labels=mode_labels,
        units={"energy": units.get("energy", "unspecified"),
               "momentum": mapping_metadata.get("momentum_unit", "unspecified")},
    )
    state_norm_before = float(np.linalg.norm(statevector))
    particle_number_before = before_geometry["particle_number_expectation"]
    success_probability = 1.0
    applied_sequence = []
    for request in operations:
        if not isinstance(request, Mapping):
            raise ValueError("Each operator request must be an object.")
        steps = expand_operator_request(request, n_modes)
        statevector, action_norm = apply_fermionic_operator_sequence(statevector, n_modes, steps)
        success_probability *= float(action_norm ** 2)
        applied_sequence.append(dict(request))
    geometry = build_fermionic_mode_geometry(
        statevector, hamiltonian, n_modes, observable_matrices=observable_matrices,
        mode_momenta=mode_momenta, mode_labels=mapping_metadata.get("mode_labels", ()),
        units={"energy": units.get("energy", "unspecified"),
               "momentum": mapping_metadata.get("momentum_unit", "unspecified")},
        structural_edges=mapping_metadata.get("structural_edges", mapping_metadata.get("mode_edges", [])),
    )
    geometry = _serialize_laffita_mode_representations(geometry)
    base["fermionic_mode_geometry"] = geometry
    occupation_lattice = build_fermionic_occupation_lattice(
        statevector, hamiltonian, n_modes,
        observable_matrices=observable_matrices, mode_momenta=mode_momenta,
        units={
            "energy": units.get("energy", "unspecified"),
            "momentum": mapping_metadata.get("momentum_unit", "unspecified"),
        },
    )
    active_sectors = occupation_lattice["active_particle_sectors"]
    transformed_representations = []
    transformed_spaces = occupation_lattice["coordinate_spaces"]["x"]
    if len(active_sectors) == 1:
        transformed_number = int(active_sectors[0])
        transformed_occupations = tuple(combinations(range(n_modes), transformed_number))
        transformed_indices = tuple(_openfermion_matrix_index(item, n_modes) for item in transformed_occupations)
        transformed_representations, transformed_spaces = _build_state_representations(
            statevector, transformed_indices, transformed_occupations, n_modes,
            hamiltonian, observable_matrices, mode_momenta,
            str(mapping_metadata.get("momentum_unit", "unidad de momento")),
            str(units.get("energy", "unspecified")),
        )
    else:
        transformed_representations = [{
            "id": "occupation",
            "label": "Retículo de ocupaciones fermiónicas",
            "nodes": occupation_lattice["nodes"],
            "couplings": occupation_lattice["couplings"],
            "cycles": occupation_lattice["cycles"],
        }]
    occupation_representation = {
        "id": "occupation",
        "label": "Configuraciones completas de Fock",
        "nodes": occupation_lattice["nodes"],
        "couplings": occupation_lattice["couplings"],
        "cycles": occupation_lattice["cycles"],
    }
    occupation_lattice["representations"] = [
        occupation_representation,
        *[item for item in transformed_representations if item["id"] != "occupation"],
    ]
    occupation_lattice["default_representation"] = (
        "position" if "position" in observable_matrices
        and any(item["id"] == "position" for item in transformed_representations)
        else "occupation"
    )
    base["fock_occupation_lattice"] = occupation_lattice
    base["fock_configuration_nodes"] = occupation_lattice["nodes"]
    default_mode_representation = next(
        (item for item in geometry.get("representations", [])
         if item.get("id") == geometry.get("default_representation")),
        geometry.get("representations", [{}])[0],
    )
    base["nodes"] = default_mode_representation.get("nodes", [])
    base["couplings"] = default_mode_representation.get("couplings", [])
    base["polygons"] = default_mode_representation.get("cycles", [])
    base["geometryCycles"] = base["polygons"]
    base["graph_type"] = "mode"
    base["vertex_semantics"] = "independent_fermionic_field_modes"
    base["coordinate_spaces"] = geometry.get("coordinate_spaces", {})
    base["sector"] = {
        "particle_number": active_sectors[0] if len(active_sectors) == 1 else None,
        "active_particle_sectors": active_sectors,
        "basis_dimension": len(occupation_lattice["nodes"]),
    }
    base["state_representations"] = occupation_lattice["representations"]
    base["default_state_space"] = "mode:" + str(geometry.get("default_representation", "mode"))
    base["state_observable_spaces"] = transformed_spaces
    base["operator_sequence"] = applied_sequence
    base["statevector"] = [_complex_json(value) for value in statevector]
    base["n_modes"] = n_modes
    base["mode_count"] = n_modes
    base["mode_momenta"] = mode_momenta
    base["mode_labels"] = mode_labels
    base["hamiltonian"] = [
        [_complex_json(value) for value in row] for row in hamiltonian
    ]
    base["operator_transition"] = {
        "source": "optimized_vqe_ansatz_ideal_cirq_reconstruction",
        "state_norm_before": state_norm_before,
        "state_norm_after_normalization": float(np.linalg.norm(statevector)),
        "success_probability": success_probability,
        "particle_number_before": particle_number_before,
        "particle_number_after": geometry["particle_number_expectation"],
        "particle_number_change": geometry["particle_number_expectation"] - particle_number_before,
        "fermion_parity_before": parity_before,
        "fermion_parity_after": occupation_lattice["physical_invariants"]["fermion_parity_expectation"],
        "fermion_parity_change": (
            occupation_lattice["physical_invariants"]["fermion_parity_expectation"]
            - parity_before
        ),
        "operators_applied": len(applied_sequence),
        "normalization": "Each nonzero operator result is normalized before the next operator.",
    }
    base["stateKind"] = "operator_transformed" if applied_sequence else "ground"
    base["statevector_energy"] = occupation_lattice["physical_invariants"]["energy_expectation"]
    base["energy"] = occupation_lattice["physical_invariants"]["energy_expectation"]
    base["sector_probability"] = 1.0
    base["basisLabel"] = "Retículo de ocupaciones · estado transformado por operadores fermiónicos"
    return base
