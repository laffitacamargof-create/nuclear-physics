# Quantum State Visualizer (microfrontend)

Standalone HTML/CSS/JS visualization module for Quantum App Nuclear Physics.

## Integration

Serve this directory from the same trusted origin as the host app where possible. Embed `index.html` in an iframe. The visualizer exposes `window.QuantumStateVisualizer` inside its own document and accepts data from the parent through `postMessage`.

Parent example when embedding index.html directly:

```js
const frame = document.querySelector("#quantum-state-visualizer");
frame.contentWindow.postMessage({
  type: "QCOL_STATE_DATA",
  payload: {
    modelId: "fermion.general_spin_orbital",
    taskId: "ground_state_energy",
    presetId: "two_modes_one_particle",
    energy: -0.08309518948453004,
    energyUnit: "MeV",
    stateKind: "ground",
    basisLabel: "Jordan–Wigner occupation basis",
    nodes: [
      { id: "10", label: "|10>", momentum: -1, energy: 0, amplitude: 0.98, phase: 0 },
      { id: "01", label: "|01>", momentum: 1, energy: 1, amplitude: 0.20, phase: 0 }
    ],
    couplings: [
      { source: "10", target: "01", value: 0.30, label: "H₁₂" }
    ]
  }
}, window.location.origin);
```

When embedding connector.html as the iframe URL instead, the parent can call `connectorFrame.contentWindow.QuantumAppVisualizer.send(result)` after the connector iframe has loaded.\n\nThe values in this example are illustrative except for the preset reference energy. The host must send actual measured/optimized results. The visualizer never claims to run VQE.

## Payload contract

- `nodes[].id`, `label`: stable basis-state identity.
- `nodes[].momentum`: X coordinate, only when the selected basis makes this value well-defined or the host has computed a declared per-node projection.
- `nodes[].energy`: Y coordinate, such as a diagonal Hamiltonian element in the declared basis. It is not automatically the total energy.
- `nodes[].amplitude`: nonnegative magnitude |cᵢ| for Z.
- `nodes[].phase`: optional phase in radians.
- `couplings[]`: off-diagonal Hamiltonian matrix elements. Edges are created from these values, never from geometric proximity.
- `energy`: total expectation/optimized energy reported by the backend.
- `frames[]`: optional time-dependent node/coupling snapshots with `time` and `nodes`; used for temporal playback.
- `stationaryStates[]`: optional eigenstate records with eigenenergy and node amplitudes.

If momentum or energy is not a well-defined per-node coordinate for the chosen basis, omit it. The interface will indicate missing coordinates instead of fabricating values.

## Supported initial catalog

The selector includes the currently implemented bounded Jordan–Wigner ground-state cell and its two acceptance presets:
- `two_modes_one_particle`
- `four_modes_two_particles`

Selecting a preset configures the model context. Actual state geometry appears when the host sends a compatible VQE result. Temporal evolution and arbitrary Hamiltonian catalogs are prepared as extension points, not represented as implemented backend capabilities.

## Security

Only messages from the same origin are accepted by default. Configure `window.QuantumStateVisualizer.setAllowedOrigin(origin)` before sending data if your deployment requires an explicit origin. Do not send untrusted HTML or execute payload strings.
