# Embedded connector integration

This integration targets the two connectors actually used by Quantum App Nuclear Physics:

- HTML connector: loads the web microfrontend assets and exposes `window.QNP.py()`.
- Python connector: implements `qapi()` inside the ecosystem compiler and runs the pinned QCOL backend in-process.

The visualizer must not use the old Render URL or direct REST fetches. It consumes the result pack already returned by the embedded `pyq("POST", "/runs", request)` call.

## Files in this branch

- `visualizer-bridge.js`: wraps the existing `pyq` transport and transfers its completed result pack to a configured visualizer iframe.
- `qcol-app-studio-backend/qcol/visualization.py`: builds a read-only physical projection from the retained in-memory `RunRecord`.
- `visualizer-bridge.js`: optional adapter for the existing HTML transport when the host uses a separate visualizer iframe.
- `qcol-app-studio-backend/qcol/visualization.py`: backend projection.
- The existing ecosystem connectors are treated as already installed and connected. This branch does not replace or recreate them.

## Backend API contract

The backend now caches the physical projection once when the run completes and includes it in the ordinary `snapshot.visualization` field. Because the existing Python connector already returns the run snapshot in its result pack, it can deliver the projection without changing or reinstalling either connector. The accepted `POST /runs` response also includes `visualization_url`; a connector may use `GET /runs/{run_id}/visualization` if it prefers a dedicated endpoint. Both paths return the same cached projection from the same in-memory `RunRecord`; neither launches a second run or a separate server.

The projection reconstructs the optimized ansatz state using Cirq and the final VQE parameters. It does not label an exact classical reference eigenvector as the VQE state. If the run is not completed, the endpoint returns HTTP 409. If a required physical input is absent, the projection returns `available: false`.

The optional `python-connector-patch.py` is retained only as a reference for older connector builds whose result pack does not expose the backend projection. It is not an instruction to rebuild or reinstall the connectors.

## Optional iframe bridge

Only if the already-connected HTML connector renders the visualizer in a separate iframe, use `visualizer-bridge.js` after `transport.js` and before `finalcode.js` / `boot.js`. The bridge reads the projection from `pack.snapshot.visualization` (or the equivalent top-level `pack.visualization`) and transfers it. Preserve the connector's pinned base and SHA verification. The bridge file is pinned at the immutable URL documented below.

Add the iframe to the fetched `markup.html` with the deployed visualizer URL and the exact URL-encoded origin of the HTML connector:

```html
<iframe id="quantumStateVisualizerFrame"
  src="YOUR_DEPLOYED_VISUALIZER_URL?parentOrigin=URL_ENCODED_CONNECTOR_ORIGIN"
  title="Quantum State Visualizer"
  loading="lazy"
  style="width:100%;min-height:720px;border:0"></iframe>
```

The bridge auto-detects this iframe after `markup.html` is inserted. The visualizer iframe reads `parentOrigin` from its URL and uses it as the exact allowed sender origin. Do not use wildcard origin in production.

## Data integrity and multiple runs

The bridge transfers the exact `run_id` and refuses mismatched snapshots. It does not call `POST /runs` itself, so it cannot accidentally duplicate a physical execution. Each completed Python result is delivered through the existing transport; the visualizer stores it under its own run ID. Distinct runs stay separate and changed snapshots are appended as revisions.

Do not persist the full ZIP base64 evidence archive in localStorage. Store the compact visualization projection and run metadata. Keep the evidence archive in the connector's existing evidence flow.

## Scientific meaning and current boundaries

- The primary vertices are the (M) independent fermionic field modes. They are modes, not particles and not complete Fock configurations.
- The global Fock statevector remains the source of the one-body density matrix (D_{ij}=\langle a_j^\dagger a_i\rangle). Each mode has (Z_i=\sqrt{D_{ii}}), so (Z_i^2) is its occupation probability/expectation; in the one-particle sector this is (|c_i|).
- Complex relative phases and coherence are retained in the off-diagonal entries of (D), not fabricated as a phase of the real nonnegative mode coordinate.
- X and Y are independently selected physical observables. For a one-body mode matrix (O), the mode coordinate is (operatorname{Re}(OD)_{ii}); summing over modes recovers (operatorname{Tr}(OD)). Noncommuting X/Y operators define an embedding, not a joint probability distribution.
- Edges are generated only by nonzero off-diagonal one-body Hamiltonian couplings. Proximity never creates an edge. Higher-order interactions and relational constraints are represented by explicit typed hyperedges.
- The complete (2^M) Fock configuration lattice and basis amplitudes (C_n) remain available as an auxiliary diagnostic/inspection view, not as the primary geometric vertices.
- A unitary basis transformation acts on (D), the one-body Hamiltonian, the full Fock state and every declared observable consistently. The mode graph is reconstructed in the transformed basis.
- Total measured VQE energy and noiseless ansatz statevector energy are separate values.
- Momentum is computed only from explicitly declared mode momenta or a mapped Hermitian momentum operator. Angular-momentum projection (m) is not reinterpreted as linear momentum (p).
- The projection currently supports completed Jordan–Wigner ground-state VQE runs. It does not claim QAE or time evolution support for the embedded VQE projection; the standalone Laffita engine exposes separate evolution endpoints.
- The current validated JW execution composition remains 2–4 modes. The eight-mode visualization envelope does not promote the Python VQE cell to eight-mode physical execution.


## Operator transformation bridge

The visualizer's operator panel sends QSV_OPERATOR_REQUEST to its embedding page. The existing visualizer bridge validates that the message came from the configured iframe and forwards it through the already-installed window.pyq transport:

- POST /runs/{run_id}/visualization/operator
- JSON body: {"operations":[{"type":"transfer","source_mode":0,"target_mode":1}]}
- Response: the original run projection with a rebuilt fermionic_mode_geometry, operator_sequence, and operator_transition summary.

The connector does not create a second run or rerun VQE. It reconstructs the retained optimized ansatz state, applies the requested fermionic ladder operators with CAR signs, normalizes each nonzero result, and rebuilds the Fock occupation lattice, basis-resolved amplitudes, Hamiltonian edges and auxiliary mode geometry. The iframe receives QSV_OPERATOR_RESULT and updates the same run's append-only browser history. Resetting sends an empty operator sequence and restores the original VQE state.


## Immutable bridge asset for the existing HTML connector

Use this exact bridge revision when updating the existing HTML connector's pinned asset list:

- Raw URL: https://raw.githubusercontent.com/laffitacamargof-create/nuclear-physics/81f744719c6d77589f69edec2f733bf0d3221241/quantum-state-visualizer/visualizer-bridge.js
- SHA-256: `b6133fc397e52993a0df248a896d29d94a9b13eb3a5eb2e5574a0af6fa25c1d7`

The existing connector installation is not replaced. Only its immutable asset URL and integrity hash need to be refreshed if it is still pinned to an earlier bridge version; the new bridge adds the operator-request/response message flow. The optional legacy Python patch now points to the same backend commit.
