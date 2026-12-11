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


SCHEMA_VERSION = "qsv-physics/1.0"
MAX_VISUAL_QUBITS = 8
MATRIX_TOLERANCE = 1e-10


def _occupation_index(occupation: tuple[int, ...]) -> int:
    """QCOL's JW convention: mode 0 is the most-significant basis bit."""
    n_modes = len(occupation)
    return int(sum(int(value) << (n_modes - 1 - mode) for mode, value in enumerate(occupation)))


def _complex_json(value: complex) -> Dict[str, float]:
    return {"real": float(np.real(value)), "imag": float(np.imag(value))}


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
    if str(getattr(artifact, "mapping", "")).lower() not in {"jordan_wigner", "jordan_wigner.v1", "jw"}:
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

    params = dict(getattr(artifact, "parameters", {}) or {})
    occupied_raw = params.get("initial_occupied_modes")
    if occupied_raw is None:
        occupied_raw = (getattr(artifact, "target_sector", None) or {}).get("initial_occupied_modes")
    if occupied_raw is None:
        return _unavailable(run_id, "The initial occupation is not explicitly retained; refusing to guess the prepared state.")
    occupied = tuple(sorted(int(index) for index in occupied_raw))
    if len(set(occupied)) != len(occupied) or any(i < 0 or i >= n_qubits for i in occupied):
        return _unavailable(run_id, "The declared initial occupation is invalid for the mapped qubit order.")

    circuit = getattr(artifact, "ansatz_template", None)
    if not isinstance(circuit, cirq.Circuit):
        return _unavailable(run_id, "The retained ansatz template is not a Cirq circuit.")
    resolver = cirq.ParamResolver({str(symbol): float(value) for symbol, value in zip(symbols, values)})
    qubits = tuple(cirq.LineQubit.range(n_qubits))

    # The accepted model may retain preparation X gates in the full template.
    # If present, the template is already prepared; otherwise seed the declared
    # determinant explicitly. This avoids applying occupation preparation twice.
    has_explicit_x = any(
        isinstance(operation.gate, cirq.XPowGate)
        and operation.gate.exponent % 2 == 1
        for operation in circuit.all_operations()
        if operation.gate is not None
    )
    initial_index = 0 if has_explicit_x else _occupation_index(tuple(int(i in occupied) for i in range(n_qubits)))
    try:
        simulation = cirq.Simulator(dtype=np.complex128).simulate(
            circuit,
            param_resolver=resolver,
            qubit_order=qubits,
            initial_state=initial_index,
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
    occupations = tuple(combinations(range(n_qubits), particle_number))
    indices = tuple(_occupation_index(item) for item in occupations)
    sector_norm = float(sum(abs(statevector[index]) ** 2 for index in indices))
    nodes = []
    for occupation, index in zip(occupations, indices):
        amplitude = complex(statevector[index])
        nodes.append({
            "id": "".join(str(bit) for bit in occupation),
            "label": "|" + "".join(str(bit) for bit in occupation) + "⟩",
            "bitstring": "".join(str(bit) for bit in occupation),
            "occupation": list(occupation),
            "momentum": None,
            "energy": float(np.real(hamiltonian[index, index])),
            "amplitude": _complex_json(amplitude),
        })

    couplings = []
    for left_pos, left_index in enumerate(indices):
        for right_pos in range(left_pos + 1, len(indices)):
            right_index = indices[right_pos]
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
    statevector_energy = complex(np.vdot(statevector, hamiltonian @ statevector))
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "available": True,
        "task_id": str(result.task_id),
        "model_id": str(getattr(artifact, "model_id", "")),
        "mapping_id": "jordan_wigner.v1",
        "n_qubits": n_qubits,
        "qubit_order": "mode_0_is_most_significant_bit",
        "basis_id": f"jw_fixed_particle_number_{particle_number}",
        "sector": {"particle_number": particle_number, "basis_dimension": len(indices)},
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
        "modelLabel": "General spin-orbital · Jordan–Wigner",
        "nodes": nodes,
        "couplings": couplings,
        "provenance": {
            "run_id": run_id,
            "artifact_id": str(getattr(artifact, "artifact_id", "")),
            "task_id": str(result.task_id),
            "state_is_exact_reference": False,
            "state_is_ideal_simulation_of_optimized_ansatz": True,
            "momentum_available": False,
            "diagonal_energy_definition": "Re(<i|H_JW|i>)",
            "coupling_definition": "<i|H_JW|j>",
        },
    }
