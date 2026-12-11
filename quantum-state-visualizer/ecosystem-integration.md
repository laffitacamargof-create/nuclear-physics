# Embedded connector integration

This integration targets the two connectors actually used by Quantum App Nuclear Physics:

- HTML connector: loads the web microfrontend assets and exposes `window.QNP.py()`.
- Python connector: implements `qapi()` inside the ecosystem compiler and runs the pinned QCOL backend in-process.

The visualizer must not use the old Render URL or direct REST fetches. It consumes the result pack already returned by the embedded `pyq("POST", "/runs", request)` call.

## Files in this branch

- `visualizer-bridge.js`: wraps the existing `pyq` transport and transfers its completed result pack to a configured visualizer iframe.
- `qcol-app-studio-backend/qcol/visualization.py`: builds a read-only physical projection from the retained in-memory `RunRecord`.
- `python-connector-patch.py`: exact minimal change to the supplied Python connector.

## Required Python connector change

The current `_pack()` includes `snapshot`, `evidence_b64`, `export`, and execution metadata, but no complex state amplitudes. Add `"visualization": _visualization(rec)` to its returned dictionary and update `BACKEND_COMMIT` to:

`0c796c65ce10d0c684923730d09a7df977008d40`

That pinned backend commit contains `qcol.visualization`. The helper reconstructs the ideal statevector of the optimized ansatz using Cirq, the retained final VQE parameters, and the declared initial occupation. It does not use the exact classical reference eigenvector as a VQE output.

If required state preparation metadata or circuit data is missing, it returns `available: false`; it does not guess.

## Required HTML connector change

Load `visualizer-bridge.js` after `transport.js` and before `finalcode.js` / `boot.js`. Because the existing HTML connector pins all its original assets to commit `7acf95261e099e1a2f179b5991bfad01a29c9b79`, fetch this new bridge from its own immutable commit URL rather than changing the existing `BASE` and breaking those assets.

Bridge SHA-256: `2dfe643aff4bd554713658611e4bfb1e33c28ba38a56fdebdb14760c976d429a`.

Add this immutable URL and hash to the HTML connector:

```js
const BRIDGE_URL = "https://raw.githubusercontent.com/laffitacamargof-create/nuclear-physics/7a0cb4a1aabb950959564f3a4513c1b00258654e/quantum-state-visualizer/visualizer-bridge.js";
H["visualizer-bridge.js"] = "2dfe643aff4bd554713658611e4bfb1e33c28ba38a56fdebdb14760c976d429a";
```

In `getSrc(f)`, use `BRIDGE_URL` instead of `BASE+f` only when `f === "visualizer-bridge.js"`; keep the existing SHA-256 verification unchanged. Insert `"visualizer-bridge"` into `ORDER` immediately after `"transport"`. Leave the existing `BASE` and all original `H` entries unchanged.

Add the iframe to the fetched `markup.html` with the deployed visualizer URL and the exact URL-encoded origin of the HTML connector:

```html
<iframe id="quantumStateVisualizerFrame"
  src="YOUR_DEPLOYED_VISUALIZER_URL?parentOrigin=URL_ENCODED_CONNECTOR_ORIGIN"
  title="Quantum State Visualizer"
  loading="lazy"
  style="width:100%;min-height:720px;border:0"></iframe>
```

The bridge auto-detects this iframe after `markup.html` is inserted. No separate bridge initialization call is required.

Add an iframe in the microfrontend markup where the visualizer should appear:

```html
<iframe id="quantumStateVisualizerFrame"
  src="YOUR_DEPLOYED_VISUALIZER_URL?parentOrigin=URL_ENCODED_CONNECTOR_ORIGIN"
  title="Quantum State Visualizer"
  loading="lazy"
  style="width:100%;min-height:720px;border:0"></iframe>
```

After the iframe exists, configure the bridge:

```js
window.QuantumAppVisualBridge.configure({
  frame: document.getElementById("quantumStateVisualizerFrame")
});
window.QuantumAppVisualBridge.hookTransport();
```

The visualizer iframe reads `parentOrigin` from its URL and uses it as the exact allowed sender origin. Set it to the HTML connector's origin, URL-encoded; do not use wildcard origin in production. The bridge sends to the iframe's own origin.

## Data integrity and multiple runs

The bridge transfers the exact `run_id` and refuses mismatched snapshots. It does not call `POST /runs` itself, so it cannot accidentally duplicate a physical execution. Each completed Python result is delivered through the existing transport; the visualizer stores it under its own run ID. Distinct runs stay separate and changed snapshots are appended as revisions.

Do not persist the full ZIP base64 evidence archive in localStorage. Store the compact visualization projection and run metadata. Keep the evidence archive in the connector's existing evidence flow.

## Scientific meaning and current boundaries

- Nodes are fixed-particle JW occupation basis configurations.
- Complex amplitudes are from an ideal Cirq simulation of the optimized VQE ansatz at its final parameters.
- Diagonal node energies are `Re(<i|H_JW|i>)`.
- Edges are actual non-zero `<i|H_JW|j>` matrix elements.
- Total measured VQE energy and noiseless ansatz statevector energy are separate values.
- Momentum remains `null` until the physical model supplies a declared momentum value for each basis state. Angular-momentum projection `m` is not reinterpreted as linear momentum `p`.
- The projection currently supports completed Jordan–Wigner ground-state VQE runs. It does not claim QAE or time evolution support.
- The current validated JW execution composition remains 2–4 modes. The eight-qubit visualization envelope does not promote the Python VQE cell to eight qubits.
