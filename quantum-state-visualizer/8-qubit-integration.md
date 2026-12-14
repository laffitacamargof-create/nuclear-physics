# 8-qubit visual engine and physics integration boundary

## Scope

This branch raises the browser visualizer's declared representation envelope to at most eight qubits. It does **not** claim that the existing Python JW VQE execution cell has been expanded to eight qubits. The visualizer consumes backend results; it does not construct or solve the Hamiltonian.

For eight qubits, the full computational basis contains 256 bitstrings. A declared fixed-particle-number sector contains only C(8,N) configurations. The payload may send the full basis or a symmetry-restricted sector, but must declare the basis and sector explicitly.

## Existing Python components to reuse

- `ProblemArtifact`: canonical model output, including the mapped Hamiltonian, qubit count/order, symmetry declarations, parameterized circuit, measurement plan, units, and provenance.
- `RunResult`: canonical execution/optimization result. Keep the original run identity and task identity.
- `run_pipeline_stream` and `RunManager`: run lifecycle, cancellation, replayable events, evidence archive, and unique run IDs.
- `JWMappingPlugin`: OpenFermion Jordan–Wigner transformation, observable mapping, direct occupation-bit encoding, and particle-number interpretation.
- `jw_fermionic_ansatz.py`: FSWAP-routed mapped fermionic single excitations, local number phases, density-density phases, and generator conformance checks.
- General spin-orbital representation and particle-sector construction: one-/two-body fermionic Hamiltonian input and exact sector diagnostics.

Do not duplicate these implementations in JavaScript. The browser receives their declared outputs.

## Current scientific limits observed in main

- General spin-orbital mapping analysis and exact mapping diagnostics: up to 8 modes/qubits.
- Current accepted JW ground-state execution composition: 2–4 modes, fixed particle number, single species, one or two ansatz layers.
- The model resource envelope declares a 4-qubit simulator limit and 8-qubit exact semantic-check limit.
- Bravyi–Kitaev is currently exposed for mapping analysis, not as the accepted ground-state execution composition.
- No QAE or time-evolution task was found in the inspected task registry.

Raising a numeric maximum alone is not a valid promotion. An 8-qubit JW execution requires new acceptance evidence for ansatz composition, circuit correctness, particle-number conservation, resource use, measurement, and verification.

## Proposed task separation

1. `ground_state_energy`: retain the existing VQE pipeline and extend its validated envelope incrementally (5, 6, then 8 qubits).
2. `stationary_spectrum`: diagonalize or otherwise estimate a declared spectrum and return eigenvalues/eigenvectors in a separately versioned task. Do not relabel VQE output as a full spectrum.
3. `time_evolution`: accept an initial state, Hamiltonian, time grid, propagation method, and error controls. Return frames with complex amplitudes and observable values. Reuse the mapped Hamiltonian and JW mode order.
4. `amplitude_estimation`: implement a genuine QAE workflow with a state-preparation operator, a good/bad-state predicate, a coherent Grover/amplitude-amplification operator, and an explicit estimation protocol and confidence/error result. A statevector readout or probability measurement alone is not QAE.

## Visual payload contract

Required metadata:
- `schema_version: "qsv-physics/1.0"`
- `run_id`, `task_id`, `model_id`, `mapping_id`
- `n_qubits` (integer 1–8), `qubit_order`, `basis_id`
- `sector` and `energy_unit`, when applicable
- `state_kind`: `ground`, `stationary`, `temporal`, or `qae_estimate`

Each node represents one explicitly identified basis configuration, not a qubit:
- `id`, `bitstring` / `occupation`
- `amplitude`: complex value encoded as `{real, imag}`, or a real magnitude with an explicit phase
- `momentum`: only when defined in the chosen basis or computed as a declared projection
- `energy`: diagonal matrix element or a separately identified energy observable; never silently equate it with total energy

Each coupling represents an actual matrix element `H_ij`, with source, target, real/imaginary components, and units. It must not be generated from visual proximity.

For time evolution, each frame includes its time, amplitudes, and any observables. For a stationary spectrum, each eigenstate includes its eigenvalue and eigenvector amplitudes. For QAE, the result includes the estimated probability/amplitude, uncertainty or confidence interval, query/iteration information, and the protocol identifier.

## Multi-run preservation

The visualizer uses the backend `run_id` as the session identity. Repeated delivery of an identical snapshot is idempotent; later snapshots of the same run are appended as revisions; distinct run IDs are kept separately. Loading a stored session must not create another revision.

The current browser prototype uses localStorage and is suitable only for bounded prototype payloads. Long time series or many large runs should move to IndexedDB with per-run records and immutable revision keys before production. Never silently evict old sessions or replace one run with another.

## API integration boundary

The existing `GET /runs/{run_id}` returns a public run snapshot. The run manager deliberately strips exact-state arrays from its public artifact view, and the full evidence archive is available separately through `GET /runs/{run_id}/evidence`. The current visual bridge fetches the public snapshot, so it cannot yet obtain a complete vector of complex amplitudes from that endpoint alone.

Add a purpose-built, validated visualization projection (for example `GET /runs/{run_id}/visualization`) that exports only the explicitly approved physical data from the retained result/evidence. It must preserve run identity, include provenance and schema version, and never fabricate momentum, diagonal energies, phases, couplings, or time frames. Do not parse private evidence files in the browser or weaken the public snapshot's withholding rules.

## Verification plan

- Unit-test JW occupation ordering and FSWAP generator signs for nonadjacent modes.
- Check mapped Hamiltonian Hermiticity and equivalence against the fermionic operator.
- Check particle-number conservation for every ansatz layer.
- Test 5-, 6-, and 8-qubit configurations, including fixed-N sector dimensions.
- Test complex amplitude serialization round-trip and norm conservation.
- For evolution, test norm conservation and energy conservation for time-independent H, within declared numerical tolerances.
- For QAE, test known probabilities, confidence intervals, and query-count/error scaling against a classical reference.
- Browser tests: ingest several unique run IDs, replay identical events, append a later revision, reload a saved run, and verify that no earlier run/revision is changed.
