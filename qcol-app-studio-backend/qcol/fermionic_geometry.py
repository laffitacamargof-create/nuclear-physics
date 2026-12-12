"""Geometric projections for fermionic Fock configurations and field modes.

The primary visualization is the Fock occupation lattice whose vertices carry
complete complex configuration amplitudes. A separate mode-level projection
provides one-body density and coherence diagnostics.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any, Mapping
import numpy as np

TOL = 1e-10


def _occupied(index: int, n_modes: int) -> tuple[int, ...]:
    return tuple(i for i in range(n_modes) if index & (1 << (n_modes - 1 - i)))


def _index(occupied: set[int] | tuple[int, ...], n_modes: int) -> int:
    return int(sum(1 << (n_modes - 1 - i) for i in occupied))


def _apply_one_body(occupied: set[int], annihilate: int, create: int):
    """Apply a_create^† a_annihilate with the canonical fermionic sign."""
    if annihilate not in occupied:
        return None
    sign = -1 if sum(mode < annihilate for mode in occupied) % 2 else 1
    remaining = set(occupied)
    remaining.remove(annihilate)
    if create in remaining:
        return None
    if sum(mode < create for mode in remaining) % 2:
        sign = -sign
    remaining.add(create)
    return remaining, sign


def apply_fermionic_operator_sequence(
    statevector: np.ndarray,
    n_modes: int,
    operations: list[Mapping[str, Any]],
) -> tuple[np.ndarray, float]:
    """Apply an ordered product of fermionic ladder operators with CAR signs.

    Each operation is applied from left to right in execution order. Supported
    primitives are {"type": "create"|"annihilate", "mode": i}.
    """
    psi = np.asarray(statevector, dtype=np.complex128).reshape(-1)
    if psi.size != 1 << n_modes:
        raise ValueError("Statevector dimension does not match the fermion-mode register.")
    if not operations:
        return psi.copy(), 1.0
    output = np.zeros_like(psi)
    for source_index, source_amplitude in enumerate(psi):
        if abs(source_amplitude) <= TOL:
            continue
        occupied = set(_occupied(source_index, n_modes))
        coefficient = complex(source_amplitude)
        valid = True
        for operation in operations:
            kind = str(operation.get("type", "")).strip().lower()
            mode = int(operation.get("mode", -1))
            if mode < 0 or mode >= n_modes:
                raise ValueError(f"Mode index {mode} is outside the register.")
            if kind == "annihilate":
                if mode not in occupied:
                    valid = False
                    break
            elif kind == "create":
                if mode in occupied:
                    valid = False
                    break
            else:
                raise ValueError(f"Unsupported fermionic ladder operation: {kind}")
            if sum(item < mode for item in occupied) % 2:
                coefficient = -coefficient
            if kind == "annihilate":
                occupied.remove(mode)
            else:
                occupied.add(mode)
        if valid:
            output[_index(occupied, n_modes)] += coefficient
    norm = float(np.linalg.norm(output))
    if not np.isfinite(norm) or norm <= TOL:
        raise ValueError("The selected fermionic operator sequence annihilates this state.")
    return output / norm, norm


def expand_operator_request(request: Mapping[str, Any], n_modes: int) -> list[dict[str, Any]]:
    """Expand a compact physical operator request into CAR-ordered ladder steps."""
    kind = str(request.get("type", "")).strip().lower()
    if kind in {"create", "annihilate"}:
        mode = int(request.get("mode", -1))
        return [{"type": kind, "mode": mode}]
    if kind == "transfer":
        source = int(request.get("source_mode", -1))
        target = int(request.get("target_mode", -1))
        return [{"type": "annihilate", "mode": source}, {"type": "create", "mode": target}]
    if kind == "annihilate_create":
        first = int(request.get("first_mode", -1))
        second = int(request.get("second_mode", -1))
        return [{"type": "create", "mode": second}, {"type": "annihilate", "mode": first}]
    if kind == "pair_create":
        first = int(request.get("first_mode", -1))
        second = int(request.get("second_mode", -1))
        return [{"type": "create", "mode": second}, {"type": "create", "mode": first}]
    if kind == "pair_annihilate":
        first = int(request.get("first_mode", -1))
        second = int(request.get("second_mode", -1))
        return [{"type": "annihilate", "mode": first}, {"type": "annihilate", "mode": second}]
    raise ValueError(f"Unsupported fermionic operator request: {kind}")


def one_body_density_matrix(state: np.ndarray, n_modes: int) -> np.ndarray:
    """D[i,j] = Tr(rho a_j^† a_i); accepts pure vectors or mixed density matrices."""
    raw = np.asarray(state, dtype=np.complex128)
    dimension = 1 << n_modes
    if raw.ndim == 1:
        psi = raw.reshape(-1)
        if psi.size != dimension:
            raise ValueError("Statevector dimension does not match the fermion-mode register.")
        norm = float(np.vdot(psi, psi).real)
        if not np.isfinite(norm) or abs(norm - 1.0) > 1e-7:
            raise ValueError("The fermionic statevector must be normalized.")
        rho = np.outer(psi, np.conjugate(psi))
    elif raw.ndim == 2:
        rho = raw
        if rho.shape != (dimension, dimension):
            raise ValueError("Density matrix dimension does not match the fermion-mode register.")
        if not np.allclose(rho, rho.conj().T, atol=1e-9):
            raise ValueError("The fermionic density matrix must be Hermitian.")
        if not np.isclose(np.trace(rho).real, 1.0, atol=1e-7):
            raise ValueError("The fermionic density matrix must have unit trace.")
        if np.min(np.linalg.eigvalsh(rho)) < -1e-8:
            raise ValueError("The fermionic density matrix must be positive semidefinite.")
    else:
        raise ValueError("Provide a statevector or a square density matrix.")
    density = np.zeros((n_modes, n_modes), dtype=np.complex128)
    for source_index in range(dimension):
        occ = set(_occupied(source_index, n_modes))
        for annihilate in occ:
            for create in range(n_modes):
                applied = _apply_one_body(occ, annihilate, create)
                if applied is None:
                    continue
                target_occ, sign = applied
                target_index = _index(target_occ, n_modes)
                density[annihilate, create] += rho[source_index, target_index] * sign
    return density


def _is_free_quadratic(hamiltonian: np.ndarray, one_body: np.ndarray, atol: float = 1e-8) -> bool:
    """Check H = E_vac I + sum h_ij a_i†a_j over the complete Fock space."""
    n_modes = one_body.shape[0]
    dimension = 1 << n_modes
    vacuum_energy = complex(hamiltonian[0, 0])
    expected = np.eye(dimension, dtype=np.complex128) * vacuum_energy
    for source_index in range(dimension):
        occ = set(_occupied(source_index, n_modes))
        for annihilate in occ:
            for create in range(n_modes):
                applied = _apply_one_body(occ, annihilate, create)
                if applied is None:
                    continue
                target_occ, sign = applied
                target_index = _index(target_occ, n_modes)
                expected[target_index, source_index] += one_body[create, annihilate] * sign
    return bool(np.allclose(hamiltonian, expected, atol=atol, rtol=atol))


def _components(n_modes: int, density: np.ndarray):
    adjacency = {i: set() for i in range(n_modes)}
    for i in range(n_modes):
        for j in range(i + 1, n_modes):
            if abs(density[i, j]) > TOL:
                adjacency[i].add(j)
                adjacency[j].add(i)
    groups = {}
    group = 0
    for root in range(n_modes):
        if root in groups:
            continue
        stack = [root]
        groups[root] = group
        while stack:
            current = stack.pop()
            for neighbor in adjacency[current]:
                if neighbor not in groups:
                    groups[neighbor] = group
                    stack.append(neighbor)
        group += 1
    return groups, adjacency


def _cycles(adjacency):
    """Return a deterministic cycle basis without inventing proximity edges."""
    parent = {}
    visited = set()
    found = []
    for root in adjacency:
        if root in visited:
            continue
        stack = [(root, None, iter(sorted(adjacency[root])))]
        visited.add(root)
        parent[root] = None
        while stack:
            node, par, children = stack[-1]
            try:
                nxt = next(children)
            except StopIteration:
                stack.pop()
                continue
            if nxt == par:
                continue
            if nxt not in visited:
                visited.add(nxt)
                parent[nxt] = node
                stack.append((nxt, node, iter(sorted(adjacency[nxt]))))
            else:
                # A back edge closes a cycle. Reconstruct the tree path.
                left_path, right_path = [], []
                x, y = node, nxt
                ancestors = {}
                while x is not None:
                    ancestors[x] = len(left_path)
                    left_path.append(x)
                    x = parent.get(x)
                while y not in ancestors and y is not None:
                    right_path.append(y)
                    y = parent.get(y)
                if y is not None:
                    cycle = left_path[:ancestors[y] + 1] + list(reversed(right_path))
                    if len(cycle) >= 3:
                        canonical = min(
                            tuple(cycle[k:] + cycle[:k]) for k in range(len(cycle))
                        )
                        reverse = list(reversed(cycle))
                        canonical = min(canonical, min(
                            tuple(reverse[k:] + reverse[:k]) for k in range(len(reverse))
                        ))
                        if canonical not in found:
                            found.append(canonical)
    return [list(item) for item in found]


def build_fermionic_occupation_lattice(
    statevector: np.ndarray,
    hamiltonian: np.ndarray,
    n_modes: int,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: tuple[float, ...] | None = None,
    units: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build the primary Fock occupation graph: vertices carry full-state amplitudes.

    Only particle-number sectors with nonzero state support are included, but all
    configurations in each such sector are retained, including zero-amplitude nodes.
    Edges are nonzero Hamiltonian matrix elements between those configurations.
    """
    psi = np.asarray(statevector, dtype=np.complex128).reshape(-1)
    H = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << n_modes
    if psi.size != dimension or H.shape != (dimension, dimension):
        raise ValueError("Fock state and Hamiltonian dimensions do not agree.")
    norm = float(np.vdot(psi, psi).real)
    if not np.isfinite(norm) or abs(norm - 1.0) > 1e-7:
        raise ValueError("The Fock state must be normalized.")
    if not np.allclose(H, H.conj().T, atol=1e-9):
        raise ValueError("The Fock Hamiltonian must be Hermitian.")

    sector_weights = {number: 0.0 for number in range(n_modes + 1)}
    for index, amplitude in enumerate(psi):
        number = len(_occupied(index, n_modes))
        sector_weights[number] = sector_weights.get(number, 0.0) + float(abs(amplitude) ** 2)
    active_sectors = [number for number, weight in sector_weights.items() if weight > TOL]
    # The occupation lattice is the complete fermionic Fock space. Sectors
    # absent from the current state remain visible with zero amplitude.
    configurations = [
        occupied
        for number in range(n_modes + 1)
        for occupied in combinations(range(n_modes), number)
    ]
    indices = [_index(occupied, n_modes) for occupied in configurations]
    specs = dict(observable_matrices or {})
    reference_amplitude = next((psi[index] for index in indices if abs(psi[index]) > TOL), 1.0 + 0.0j)
    reference_phase = float(np.angle(reference_amplitude))
    nodes = []
    for position, (occupied, basis_index) in enumerate(zip(configurations, indices)):
        bitstring = "".join("1" if mode in occupied else "0" for mode in range(n_modes))
        observables = {
            key: float(np.real(np.asarray(spec["matrix"])[basis_index, basis_index]))
            for key, spec in specs.items()
            if np.asarray(spec["matrix"]).shape == (dimension, dimension)
        }
        if mode_momenta is not None and len(mode_momenta) == n_modes and "momentum" not in observables:
            observables["momentum"] = float(sum(mode_momenta[mode] for mode in occupied))
        energy = float(np.real(H[basis_index, basis_index]))
        observables["energy"] = energy
        amplitude = complex(psi[basis_index])
        nodes.append({
            "id": bitstring,
            "vertex_index": position,
            "label": "|" + bitstring + "⟩",
            "bitstring": bitstring,
            "occupation": list(occupied),
            "particle_number": len(occupied),
            "basis_index": basis_index,
            "amplitude": {"real": float(amplitude.real), "imag": float(amplitude.imag)},
            "probability": float(abs(amplitude) ** 2),
            "observables": observables,
            "energy": energy,
            "momentum": observables.get("momentum"),
            "relative_phase": (
                float(np.angle(np.exp(1j * (np.angle(amplitude) - reference_phase))))
                if abs(amplitude) > TOL else None
            ),
        })

    couplings = []
    adjacency = {i: set() for i in range(len(nodes))}
    for left in range(len(nodes)):
        for right in range(left + 1, len(nodes)):
            value = complex(H[indices[left], indices[right]])
            if abs(value) <= TOL:
                continue
            adjacency[left].add(right)
            adjacency[right].add(left)
            couplings.append({
                "source": nodes[left]["id"],
                "target": nodes[right]["id"],
                "source_index": left,
                "target_index": right,
                "value": {"real": float(value.real), "imag": float(value.imag)},
                "magnitude": float(abs(value)),
                "label": f"H({nodes[left]['bitstring']},{nodes[right]['bitstring']})",
            })

    cycles = _cycles(adjacency)
    default_x = "momentum" if any("momentum" in node["observables"] for node in nodes) else "basis_index"
    available = [
        {"id": default_x, "label": "Momento total" if default_x == "momentum" else "Índice de configuración",
         "unit": (units or {}).get("momentum", "unspecified") if default_x == "momentum" else "índice",
         "available": True},
        {"id": "energy", "label": "Energía diagonal ⟨n|H|n⟩",
         "unit": (units or {}).get("energy", "unspecified"), "available": True},
    ]
    for key, spec in specs.items():
        if key in {"momentum", "energy"}:
            continue
        if any(key in node["observables"] for node in nodes):
            available.append({"id": "observable:" + key,
                              "label": str(spec.get("label", key)) + " · ⟨n|O|n⟩",
                              "unit": spec.get("unit", "unspecified"), "available": True})
    particle_number = sum(number * weight for number, weight in sector_weights.items())
    parity_expectation = sum(((-1) ** number) * weight for number, weight in sector_weights.items())
    energy_expectation = float(np.vdot(psi, H @ psi).real)
    return {
        "schema_version": "qsv-fock-lattice-1.0",
        "vertex_semantics": "complete_fermionic_fock_configurations",
        "z_semantics": "complex_fock_probability_amplitude_magnitude",
        "nodes": nodes,
        "couplings": couplings,
        "cycles": [{"vertices": cycle} for cycle in cycles],
        "coordinate_spaces": {"x": available, "y": available,
                              "default_x": default_x, "default_y": "energy"},
        "active_particle_sectors": active_sectors,
        "sector_probabilities": {str(k): v for k, v in sorted(sector_weights.items())},
        "physical_invariants": {
            "state_norm": norm,
            "particle_number_expectation": float(particle_number),
            "fermion_parity_expectation": float(parity_expectation),
            "energy_expectation": energy_expectation,
            "configuration_probability_sum": float(sum(node["probability"] for node in nodes)),
        },
        "geometry_warning": (
            "X and Y are diagonal expectation values on each Fock configuration, not a joint "
            "measurement distribution. If their operators do not commute, the plotted pair is "
            "a coordinate embedding only; no joint probability is implied."
        ),
    }


def build_fermionic_mode_geometry(
    statevector: np.ndarray,
    hamiltonian: np.ndarray,
    n_modes: int,
    observable_matrices: Mapping[str, Any] | None = None,
    mode_momenta: tuple[float, ...] | None = None,
    mode_labels: list[Any] | tuple[Any, ...] | None = None,
    units: Mapping[str, str] | None = None,
    structural_edges: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build mode vertices, physical couplings, and geometry for a free fermion field.

    Z is the mode-amplitude magnitude sqrt(<n_i>); its square is the mode
    occupation probability. Relative phase/coherence is retained in D[i,j].
    X/Y coordinates are mode-resolved contributions to one-body observables.
    """
    raw_state = np.asarray(statevector, dtype=np.complex128)
    hamiltonian = np.asarray(hamiltonian, dtype=np.complex128)
    dimension = 1 << n_modes
    if raw_state.ndim == 1:
        psi = raw_state.reshape(-1)
        if psi.size != dimension:
            raise ValueError("Statevector dimension does not match the fermion-mode register.")
        global_density = np.outer(psi, np.conjugate(psi))
        state_norm = float(np.vdot(psi, psi).real)
        if abs(state_norm - 1.0) > 1e-7:
            raise ValueError("The fermionic statevector must be normalized.")
        state_kind = "pure"
    elif raw_state.ndim == 2:
        global_density = raw_state
        if global_density.shape != (dimension, dimension):
            raise ValueError("Density matrix dimension does not match the fermion-mode register.")
        state_norm = float(np.trace(global_density).real)
        if not np.allclose(global_density, global_density.conj().T, atol=1e-9):
            raise ValueError("The fermionic density matrix must be Hermitian.")
        if abs(state_norm - 1.0) > 1e-7 or np.min(np.linalg.eigvalsh(global_density)) < -1e-8:
            raise ValueError("The fermionic density matrix must be positive with unit trace.")
        state_kind = "mixed"
    else:
        raise ValueError("Provide a statevector or a square density matrix.")
    if hamiltonian.shape != (dimension, dimension):
        raise ValueError("Fermionic register and Hamiltonian dimensions do not agree.")
    if not np.allclose(hamiltonian, hamiltonian.conj().T, atol=1e-9):
        raise ValueError("The mapped Hamiltonian must be Hermitian.")

    one_indices = [_index({i}, n_modes) for i in range(n_modes)]
    vacuum_energy = complex(hamiltonian[0, 0])
    one_body = hamiltonian[np.ix_(one_indices, one_indices)] - vacuum_energy * np.eye(n_modes)
    density = one_body_density_matrix(global_density, n_modes)
    free_verified = _is_free_quadratic(hamiltonian, one_body)
    specs = dict(observable_matrices or {})
    if isinstance(mode_labels, str):
        mode_labels = [line.strip() for line in mode_labels.splitlines() if line.strip()]
    if isinstance(mode_labels, (list, tuple)) and len(mode_labels) == n_modes and all(
        isinstance(item, Mapping) and "index" in item for item in mode_labels
    ):
        try:
            mode_labels = sorted(mode_labels, key=lambda item: int(item["index"]))
        except (TypeError, ValueError):
            mode_labels = ()
    operators: dict[str, dict[str, Any]] = {
        "energy": {"matrix": one_body, "label": "Contribución energética por modo",
                   "unit": (units or {}).get("energy", "unspecified")}
    }
    if mode_momenta is not None and len(mode_momenta) == n_modes:
        operators["momentum"] = {
            "matrix": np.diag(np.asarray(mode_momenta, dtype=float)),
            "label": "Momento lineal por modo",
            "unit": (units or {}).get("momentum", "unspecified"),
        }
    for key, spec in specs.items():
        if key in {"energy", "basis_index"}:
            continue
        matrix = np.asarray(spec["matrix"], dtype=np.complex128)
        if matrix.shape != (dimension, dimension):
            continue
        vacuum_value = complex(matrix[0, 0])
        mode_matrix = matrix[np.ix_(one_indices, one_indices)] - vacuum_value * np.eye(n_modes)
        if not np.allclose(mode_matrix, mode_matrix.conj().T, atol=1e-9):
            continue
        operators[key] = {
            "matrix": mode_matrix,
            "label": spec.get("label", key),
            "unit": spec.get("unit", "unspecified"),
        }

    bases = [{"id": "mode", "label": "Base original de modos", "unit": "modo",
              "matrix": np.eye(n_modes, dtype=np.complex128), "canonical": True}]
    for key, spec in operators.items():
        if key == "energy" and not free_verified:
            continue
        try:
            vals, vecs = np.linalg.eigh(spec["matrix"])
        except np.linalg.LinAlgError:
            continue
        bases.append({"id": key, "label": spec["label"], "unit": spec["unit"],
                      "matrix": vecs, "eigenvalues": vals, "canonical": False})

    representations = []
    for basis in bases:
        U = basis["matrix"]
        D = U.conj().T @ density @ U
        transformed = {key: U.conj().T @ spec["matrix"] @ U
                       for key, spec in operators.items()}
        groups, coherence_adjacency = _components(n_modes, D)
        H = transformed.get("energy", U.conj().T @ one_body @ U)
        coupling_adjacency = {i: set() for i in range(n_modes)}
        reference_mode = int(np.argmax(np.real(np.diag(D)))) if n_modes else 0
        nodes = []
        for i in range(n_modes):
            q = float(np.clip(np.real(D[i, i]), 0.0, 1.0))
            contributions = {
                key: float(np.real((matrix @ D)[i, i]))
                for key, matrix in transformed.items()
            }
            original_index = i if basis["canonical"] else None
            label = None
            if original_index is not None and mode_labels and original_index < len(mode_labels):
                item = mode_labels[original_index]
                if isinstance(item, Mapping):
                    label = item.get("label") or " · ".join(
                        str(item[key]) for key in ("species", "orbital", "spin")
                        if item.get(key) not in (None, "")
                    )
                else:
                    label = str(item)
            nodes.append({
                "id": f"{basis['id']}:{i}",
                "label": label or (f"Modo {i}" if original_index is not None else f"{basis['id']} · {i}"),
                "mode_index": original_index,
                "basis_index": i,
                "occupation_probability": q,
                "amplitude": {"real": float(np.sqrt(q)), "imag": 0.0},
                "amplitude_kind": "sqrt_mode_occupation",
                "relative_phase": (
                    float(np.angle(D[i, reference_mode]))
                    if abs(D[i, reference_mode]) > TOL else (0.0 if i == reference_mode else None)
                ),
                "phase_information": "Fase relativa extraída de la coherencia compleja respecto al modo de referencia.",
                "observables": contributions,
                "energy": contributions.get("energy"),
                "momentum": contributions.get("momentum"),
                "superposition_group": groups[i],
                "coherence_row": [
                    {"mode": j, "real": float(np.real(D[j, i])), "imag": float(np.imag(D[j, i]))}
                    for j in range(n_modes) if j != i and abs(D[j, i]) > TOL
                ],
            })
        # A structural edge may exist even when its instantaneous Hamiltonian
        # coefficient is zero. Active nonzero one-body couplings are included
        # automatically; declared structural relations are retained independently.
        id_to_index = {str(node["id"]): index for index, node in enumerate(nodes)}

        def mode_index(value: Any) -> int:
            if isinstance(value, (int, np.integer)):
                index = int(value)
            else:
                token = str(value)
                if token in id_to_index:
                    index = id_to_index[token]
                else:
                    try:
                        index = int(token.rsplit(":", 1)[-1])
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"Invalid structural mode endpoint {value!r}.") from exc
            if index < 0 or index >= n_modes:
                raise ValueError(f"Structural mode endpoint {value!r} is outside the register.")
            return index

        declared_specs = []
        declared_keys = set()
        for raw_edge in structural_edges or ():
            if not isinstance(raw_edge, Mapping):
                raise ValueError("Each structural edge must be an object.")
            source_raw = raw_edge.get("source_index", raw_edge.get("source_mode", raw_edge.get("source")))
            target_raw = raw_edge.get("target_index", raw_edge.get("target_mode", raw_edge.get("target")))
            if source_raw is None or target_raw is None:
                raise ValueError("Each structural edge requires source and target mode indices.")
            source_index, target_index = mode_index(source_raw), mode_index(target_raw)
            if source_index == target_index:
                raise ValueError("Self-relations are not accepted in the binary mode graph.")
            directed = bool(raw_edge.get("directed", False))
            key = (source_index, target_index, True) if directed else (min(source_index, target_index), max(source_index, target_index), False)
            if key in declared_keys:
                raise ValueError("Structural mode edges must be unique.")
            declared_keys.add(key)
            declared_specs.append({
                "source_index": source_index if directed else min(source_index, target_index),
                "target_index": target_index if directed else max(source_index, target_index),
                "directed": directed,
                "label": str(raw_edge.get("label", "structural mode relation")),
                "metadata": dict(raw_edge.get("metadata", {})),
            })

        edge_specs = list(declared_specs)
        for i in range(n_modes):
            for j in range(i + 1, n_modes):
                if abs(H[i, j]) > TOL and (i, j, False) not in declared_keys:
                    # Do not silently add an undirected edge over an explicitly
                    # declared directed relation for this same pair.
                    if not any({item["source_index"], item["target_index"]} == {i, j} for item in declared_specs):
                        edge_specs.append({
                            "source_index": i, "target_index": j,
                            "directed": False,
                            "label": f"H({i},{j})",
                            "metadata": {},
                        })

        couplings = []
        for spec in edge_specs:
            i, j = spec["source_index"], spec["target_index"]
            coupling = complex(H[i, j])
            coherence = complex(D[i, j])
            coupling_adjacency[i].add(j)
            coupling_adjacency[j].add(i)
            left_point = np.asarray([
                nodes[i]["observables"].get("momentum", 0.0),
                nodes[i]["observables"].get("energy", 0.0),
                nodes[i]["amplitude"]["real"],
            ], dtype=float)
            right_point = np.asarray([
                nodes[j]["observables"].get("momentum", 0.0),
                nodes[j]["observables"].get("energy", 0.0),
                nodes[j]["amplitude"]["real"],
            ], dtype=float)
            edge_vector = right_point - left_point
            couplings.append({
                "source": nodes[i]["id"], "target": nodes[j]["id"],
                "value": {"real": float(coupling.real), "imag": float(coupling.imag)},
                "magnitude": float(abs(coupling)),
                "coherence": {"real": float(coherence.real), "imag": float(coherence.imag)},
                "geometric_vector": [float(value) for value in edge_vector],
                "directed": spec["directed"],
                "structural": True,
                "active": bool(abs(coupling) > TOL),
                "label": spec["label"],
                "metadata": {
                    "relation_kind": "structural_mode_relation",
                    "active_coefficient": bool(abs(coupling) > TOL),
                    **spec["metadata"],
                },
            })
        node_by_id = {node["id"]: node for node in nodes}
        cycles = _cycles(coupling_adjacency)
        cycle_metrics = []
        for cycle in cycles:
            points = []
            for idx in cycle:
                node = nodes[idx]
                x = node["observables"].get("momentum", 0.0)
                y = node["observables"].get("energy", 0.0)
                z = float(node["amplitude"]["real"])
                points.append(np.asarray([x, y, z], dtype=float))
            perimeter = sum(float(np.linalg.norm(points[(k + 1) % len(points)] - points[k]))
                             for k in range(len(points)))
            area_vector = 0.5 * sum(
                (np.cross(points[k], points[(k + 1) % len(points)]) for k in range(len(points))),
                np.zeros(3),
            )
            cycle_metrics.append({
                "vertices": cycle, "reference_perimeter": perimeter,
                "reference_area_vector_norm": float(np.linalg.norm(area_vector)),
            })
        edge_lengths = []
        for edge in couplings:
            left = nodes[int(edge["source"].split(":")[-1])]
            right = nodes[int(edge["target"].split(":")[-1])]
            left_point = np.asarray([
                left["observables"].get("momentum", 0.0),
                left["observables"].get("energy", 0.0),
                left["amplitude"]["real"],
            ])
            right_point = np.asarray([
                right["observables"].get("momentum", 0.0),
                right["observables"].get("energy", 0.0),
                right["amplitude"]["real"],
            ])
            edge_lengths.append(float(np.linalg.norm(right_point - left_point)))
        representations.append({
            "id": basis["id"], "label": basis["label"], "unit": basis["unit"],
            "nodes": nodes, "couplings": couplings, "cycles": cycle_metrics,
            "geometric_invariants": {
                "edge_count": len(couplings),
                "cycle_count": len(cycle_metrics),
                "total_edge_length": float(sum(edge_lengths)),
                "reference_cycle_perimeters": [item["reference_perimeter"] for item in cycle_metrics],
                "reference_cycle_area_vector_norms": [item["reference_area_vector_norm"] for item in cycle_metrics],
                "universally_conserved": False,
            },
            # Internal D[i,j]=<a_j^† a_i>; the public PDF convention is
            # Gamma[i,j]=<a_i^† a_j>=D[j,i].
            "one_body_density_matrix": [
                [{"real": float(v.real), "imag": float(v.imag)} for v in row] for row in D
            ],
            "one_body_correlation_matrix": [
                [{"real": float(v.real), "imag": float(v.imag)} for v in row] for row in D.T
            ],
            "coherence_components": groups,
            "basis_transform": [
                [{"real": float(v.real), "imag": float(v.imag)} for v in row] for row in U
            ],
        })

    available = [
        {"id": key, "label": spec["label"], "unit": spec["unit"], "available": True}
        for key, spec in operators.items()
        if key != "energy" or free_verified
    ]
    particle_number = float(np.trace(density).real)
    density_spectrum = [float(value) for value in np.linalg.eigvalsh(density)]
    energy_expectation = float(np.trace(global_density @ hamiltonian).real)
    one_body_spectrum = None
    if free_verified:
        one_body_spectrum = [float(value) for value in np.linalg.eigvalsh(one_body)]

    available_ids = [item["id"] for item in available]
    default_x = next((key for key in ("momentum", "position", "spin_projection")
                      if key in available_ids), available_ids[0] if available_ids else None)
    default_y = "energy" if "energy" in available_ids else next(
        (key for key in available_ids if key != default_x), default_x
    )
    return {
        "schema_version": "qsv-fermion-2.0",
        "available": True,
        "vertex_semantics": "independent_fermionic_field_modes",
        "z_semantics": "mode_amplitude_magnitude_sqrt_occupation",
        "one_body_correlation_convention": "Gamma[i,j]=<a_i^dagger a_j>; internal density D[i,j]=<a_j^dagger a_i>=Gamma[j,i]",
        "fermionic_signs": "canonical_anticommutation_relations",
        "free_hamiltonian_verified": free_verified,
        "particle_number_expectation": particle_number,
        "physical_invariants": {
            "state_norm": state_norm,
            "state_kind": state_kind,
            "particle_number_expectation": particle_number,
            "natural_occupation_spectrum": density_spectrum,
            "energy_expectation": energy_expectation,
            "one_body_hamiltonian_spectrum": one_body_spectrum,
            "basis_unitary_invariants": ["state_norm", "particle_number_expectation", "natural_occupation_spectrum", "energy_expectation", "one_body_hamiltonian_spectrum"],
        },
        "mode_count": n_modes,
        "coordinate_spaces": {"x": available, "y": available,
                              "default_x": default_x, "default_y": default_y},
        "representations": representations,
        "default_representation": "position" if "position" in operators else "mode",
    }
