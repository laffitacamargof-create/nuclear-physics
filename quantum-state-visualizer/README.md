# Quantum State Visualizer — Representación Fermiónica de Laffita (microfrontend)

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

- In the canonical graph, `nodes[].id` identifies an independent fermionic mode, not a particle or a Fock configuration.
- `nodes[].o1` and `nodes[].o2` are the selected mode-resolved physical-observable coordinates.
- `nodes[].amplitude` is the nonnegative mode coordinate (Z_i=\sqrt{D_{ii}}); its square is the expected occupation (D_{ii}). In the one-particle sector it equals (|c_i|).
- Complex relative phases and coherence are stored in the one-body density matrix `D_ij` / `coherence_row`, not invented as a phase of (Z_i).
- `couplings[]` contains nonzero off-diagonal one-body Hamiltonian matrix elements. Edges are created from these values, never from geometric proximity.
- The full Fock statevector and `fock_occupation_lattice` remain available as auxiliary state/configuration data; their coefficients (C_n) are not the vertices of the canonical mode graph.
- `energy`: total expectation/optimized energy reported by the backend.
- `frames[]`: optional time-dependent node/coupling snapshots with `time` and `nodes`; used for temporal playback.
- `stationaryStates[]`: optional eigenstate records with eigenenergy and node amplitudes.

If momentum or energy is not a well-defined per-node coordinate for the chosen basis, omit it. The interface will indicate missing coordinates instead of fabricating values.

## Supported initial catalog

The selector includes the currently implemented bounded Jordan–Wigner ground-state cell and its two acceptance presets:
- `two_modes_one_particle`
- `four_modes_two_particles`

Selecting a preset configures the model context. The Python projection in `qcol.visualization` reconstructs the ideal Cirq state of the optimized JW ansatz and derives diagonal energies and off-diagonal couplings from the mapped Hamiltonian. The exact classical reference vector is not labelled as the VQE state. Momentum remains absent until supplied by the physical model. The RFL backend also exposes separate endpoints for closed-system evolution, open-system evolution, basis changes, reconfiguration, topology, geometry, quantum geometry, many-body analysis and invariant comparisons. QAE circuit preparation and execution remain the responsibility of the app's QAE workflow; the visualizer consumes supplied results and does not claim to execute QAE.

## Security

Only messages from the same origin are accepted by default. Configure `window.QuantumStateVisualizer.setAllowedOrigin(origin)` before sending data if your deployment requires an explicit origin. Do not send untrusted HTML or execute payload strings.

## Eight-qubit envelope

The browser engine accepts a declared `n_qubits` value from 1 to 8. The canonical Laffita graph contains one node per independent fermionic mode (at most 8 here). Its auxiliary Fock configuration lattice may contain up to 256 basis configurations; fixed-particle-number sectors may contain fewer (for example, 28 states for eight modes and two particles).

This is the visualizer's data envelope only. The current Python mapping-analysis route reaches eight modes, but the accepted Jordan–Wigner VQE execution cell remains bounded to 2–4 modes. The current model contract also declares a four-qubit simulator limit. See [8-qubit integration and reuse plan](./8-qubit-integration.md) before claiming eight-qubit physical execution.

Complex amplitudes serialized as `{real, imag}` are rendered by magnitude and phase. The backend must still supply physically valid values and provenance.

## Session preservation

Each backend `run_id` is stored as a separate browser session and appears in the session-history selector. Switching between stored runs replays the saved result without invoking Python again. Identical replayed snapshots are ignored; changed snapshots for the same run are appended as revisions. Loading a session does not append another revision. The prototype currently uses localStorage, so very long frame histories should migrate to IndexedDB before production. No old run is automatically evicted or replaced.


## Embedded Quantum App connector

The existing ecosystem connectors remain in place. On completion, the backend caches the projection in the normal run snapshot as `snapshot.visualization`, so the existing result pack can carry it without connector changes. A dedicated `GET /runs/{run_id}/visualization` endpoint is also available. The optional iframe bridge is only needed when the host renders the visualizer in a separate iframe. See [ecosystem-integration.md](./ecosystem-integration.md) for the API contract and optional iframe setup.


## Observable spaces and axes (schema qsv-physics/1.1)

The canonical vertical coordinate is (Z_i=|c_i|) in a one-particle state and (Z_i=\sqrt{D_{ii}}=\sqrt{\langle n_i\rangle}) for a general many-body state. Thus (Z_i^2) is the mode occupation probability/expectation. The complex phase is not a vertical coordinate: relative phase and coherence remain in the off-diagonal entries (D_{ij}). X and Y are independently selected from the physical coordinate spaces declared by the backend.

The backend emits coordinate_spaces.x and coordinate_spaces.y. Each entry has an id, label, unit, and availability flag. Unavailable observables are not offered in the selectors. If no physical momentum is declared, X falls back to basis index and the UI says explicitly that this is not momentum.

For the general spin-orbital representation, a mode can carry explicit momentum metadata in its mode label, for example:

```json
{
  "index": 0,
  "species": "neutron",
  "orbital": "k0",
  "metadata": { "momentum": -1.0 }
}
```

The total momentum assigned to a fixed-occupation basis configuration is the sum of the momenta of its occupied modes. This is emitted only if every mode declares a finite numeric momentum. The shared unit can be supplied with the general spin-orbital model parameter momentum_unit (for example, MeV/c or fm^-1); mapping metadata is used as a fallback.

Model plugins may additionally expose artifact.visualization_observables as a mapping of observable id to an OpenFermion-compatible Hermitian operator, or to an object containing operator, label, and unit. The projection materializes the operator in the mapped register, checks its dimension and Hermiticity, and exports each basis state's diagonal matrix element as nodes[].observables[id]. These operators become selectable on either X or Y. They are coordinates ⟨i|O|i⟩ in the declared occupation basis, not eigenvalues unless that basis diagonalizes O.

This keeps the visualizer independent of particle species. A neutrino, electron, proton, or another fermion model can expose its own operators and units without hardcoding particle-specific axes in the renderer.


## Auxiliary Fock-basis representations

The state-representation selector also exposes the complete Fock-configuration lattice and optional basis expansions of the same optimized state. These are auxiliary views; they do not replace the canonical mode graph.

For a selected Hermitian basis operator O, the backend restricts O to the fixed-particle sector, verifies Hermiticity, diagonalizes it, and calculates Fock-sector coefficients (C_a=\langle o_a|\Psi\rangle). The auxiliary Fock view can display (|C_a|), (|C_a|^2), or relative phase. These coefficients describe the same state in a different basis, not a new physical simulation.

X and Y remain independently selectable observables. For each basis vector |oₐ⟩, the backend supplies the expectation values ⟨oₐ|A|oₐ⟩ and ⟨oₐ|B|oₐ⟩. Energy, momentum, and model-declared spin or other operators can therefore be chosen on either horizontal axis when defined. A missing operator is not fabricated. In a degenerate eigenspace, the numerical eigensolver chooses an orthonormal basis within that subspace; individual coefficients there depend on that convention, while total probability in the degenerate subspace is invariant.

The current fermionic computational basis is an occupation/configuration basis. It is called a physical position representation only when the model's mode definitions actually represent position modes. For a true continuous-space wavefunction, the model must provide the corresponding discretized position operator/basis.


The general spin-orbital mapping now promotes explicitly declared per-mode metadata into mapped number-weighted observables: `metadata.momentum` / `metadata.p`, `metadata.position` / `metadata.x`, and spin projection from explicit `metadata.spin_projection`, `metadata.m_s`, or `metadata.spin_z` values. Rational spin values such as `+1/2` and `-1/2` are accepted. The generic `projection` field is not assumed to mean spin, since it may represent another angular-momentum projection. Units are configured with `momentum_unit`, `position_unit`, and `spin_projection_unit`. The resulting operators are mapped through the selected fermion-to-qubit mapping and then used for the corresponding eigenbasis and X/Y expectation values. If a mode value is absent or nonnumeric, that derived observable is not advertised.


## Mode-level fermionic geometry (qsv-fermion/2.0)

The geometric vertices are the independent fermionic field modes, not particles and not Fock configurations. The Fock statevector remains the source data used to compute the one-body density matrix

\[
D_{ij}=\langle a_j^\dagger a_i\rangle,
\qquad 0\leq D_{ii}\leq1.
\]

The Z height is the mode-amplitude magnitude \(\sqrt{D_{ii}}\); its square is the mode occupation probability. Relative phase and coherence are retained in the complex off-diagonal entries of \(D\), rather than inventing a phase for a single mode. In the one-particle sector this reduces to the familiar magnitude of the mode wavefunction coefficient.

For a one-body observable with mode matrix \(O\), the coordinate assigned to mode \(i\) is the real mode-resolved contribution \(\operatorname{Re}(OD)_{ii}\). Summing over modes recovers \(\operatorname{Tr}(OD)\). The Hamiltonian energy coordinate is exposed only when the mapped Hamiltonian passes the explicit free-quadratic check \(H=E_{vac}I+\sum_{ij}h_{ij}a_i^\dagger a_j\).

Edges are generated only by nonzero off-diagonal mode couplings of the one-body Hamiltonian. Their geometric vector is computed from the endpoint coordinates; proximity alone never creates an edge. Coherent components are separately identified from nonzero off-diagonal entries of the one-body density matrix and share a node color.

The vacuum state has \(D=0\): all mode nodes have zero X, Y, and Z coordinates and therefore coincide at the origin. A basis transformation \(U\) transforms \(D\), \(h\), and every declared observable as \(U^\dagger (\cdot)U\), after which the geometry is reconstructed from the transformed matrices. No area or perimeter conservation is assumed universally; those quantities are recomputed for actual graph cycles and tested separately against physical invariants.

Fock configurations remain available as an internal diagnostic (fock_configuration_nodes), but they are not the vertices of the mode-level geometric model.


## Fermionic operator actions

The operator panel submits ordered transformations to POST /runs/{run_id}/visualization/operator through the existing pyq connector transport. Supported actions are single-mode creation and annihilation, mode transfer \(a_j^\dagger a_i\), reversed order \(a_i a_j^\dagger\), pair creation \(a_i^\dagger a_j^\dagger\), and pair annihilation \(a_j a_i\).

Every ladder step applies the canonical sign \((-1)^{\#\text{ occupied modes below }i}\). Pauli-forbidden actions produce a clear zero-state error. Each nonzero operator result is normalized before the next requested operator; the product of the squared action norms is reported as the cumulative success probability. The geometry is rebuilt from the transformed state, not moved by hand. The operator sequence can be reset to the original optimized VQE state. The returned primary geometry remains the independent-mode graph; the complete Fock configuration lattice is retained as an auxiliary diagnostic.


## Auxiliary representation: fermionic Fock configuration lattice

The auxiliary vertices are complete Fock configurations \(|\mathbf n\rangle\), with \(n_i\in\{0,1\}\), not individual particles and not one-body mode occupations. For the optimized state
\[
|\Psi\rangle=\sum_{\mathbf n} C_{\mathbf n}|\mathbf n\rangle,
\]
each vertex carries the complex coefficient \(C_{\mathbf n}\), its plotted height is \(Z_{\mathbf n}=|C_{\mathbf n}|\), and its probability is \(P_{\mathbf n}=|C_{\mathbf n}|^2\). The phase \(\arg C_{\mathbf n}\) is retained in the complex amplitude and shown in the vertex details. The sum of probabilities is checked against state normalization.

The auxiliary graph can include the complete Fock space of all (2^M) occupation configurations across every particle-number sector, including zero-amplitude configurations and sectors not occupied by the current state. An edge exists only when the mapped Hamiltonian has a nonzero matrix element between its endpoint configurations. The edge stores the complex matrix element, including its phase; it is not created by spatial proximity. Creation, annihilation, pair operations, and transfers act on the global state with canonical anticommutation signs; the canonical mode geometry is then rebuilt from the transformed state.

The X and Y selectors use declared physical observables. Their values at a Fock configuration are diagonal matrix elements in that configuration. These two coordinate values define an auxiliary embedding; if the corresponding operators do not commute, the pair must not be interpreted as a joint measurement or joint probability distribution. The vacuum is the unique zero-particle Fock configuration; its amplitude is one for the vacuum state. The primary geometry is the independent-mode graph built from (D_{ij}=\langle a_j^\dagger a_i\rangle), not this configuration-amplitude lattice.

The Euclidean perimeter and area of a polygon in this embedding are geometric descriptors, not universal fermionic invariants. The invariant checks are kept separate: state norm, particle-number-sector weights and expectation, and energy expectation where the Hamiltonian is available. A basis change must transform the state and operators together; it preserves the physical quantities implied by the unitary transformation, but need not preserve the graph's visual connectivity or its Euclidean polygon measures.


The interface renders graph cycles as filled polygons. Their perimeter and vector-area magnitude are computed in the same per-axis normalized coordinates used by the canvas, so they describe the displayed embedding rather than a universal physical invariant. The separate invariant panel reports state norm, particle-number expectation and sector probabilities, fermion-parity expectation, energy expectation, probability normalization, and the one-body natural-occupation spectrum when available. Under a unitary basis change, compare the physical invariants separately from graph connectivity and normalized polygon measures.

## Many-body entanglement and parity

The many-body analysis computes the fermionic correlation hierarchy with the public convention `Gamma[i,j] = <a_i† a_j>`, CAR-reordered reduced density matrices, and collective-mode diagnostics. Local parity superselection is enabled by default: for a pure state with definite global parity, the reported accessible entanglement is resolved into local parity sectors. If the global state mixes parity sectors, that accessible measure is marked unavailable rather than guessed. The control can be disabled explicitly when the physical model does not impose that restriction.

For mixed states, the engine applies a PPT witness after CAR-signed mode reordering and local parity twirling. NPT produces a criterion-backed entanglement relation; PPT proves separability only for 2×2 cuts and remains inconclusive for larger dimensions. Reduced-state entropy alone is never labeled entanglement. Pure- and mixed-state entanglement hyperedges carry the partition, criterion and parity scope in their metadata.


## Exportación de informe PDF

El control **Exportar informe PDF** abre el diálogo de impresión del navegador; selecciona «Guardar como PDF». La hoja de impresión usa A4 apaisado, márgenes de 10 mm, dos columnas para el informe, separación de 4 mm entre áreas principales y de 3 mm entre fichas. Las fichas y grupos de métricas evitan partirse entre páginas cuando el navegador puede mantenerlos juntos. El lienzo conserva el fondo oscuro de la gráfica y las fichas pasan a un estilo claro de alto contraste. Activa la impresión de gráficos/fondos en el diálogo del navegador para conservar los colores del lienzo. La exportación captura el estado ya renderizado en el navegador: no vuelve a ejecutar el backend ni inventa resultados ausentes.


## Criterios de impresión PDF y fichas

La impresión se organiza en A4 apaisado con márgenes de 10 mm. El lienzo ocupa la primera página como figura principal; los paneles de datos se disponen después en dos columnas con separación de 3 mm. Las fichas de detalle, acoplamiento, ciclo y geometría tienen separación interna vertical de 2 mm y no se parten entre páginas cuando el navegador puede mantenerlas juntas. Los paneles extensos de análisis pueden continuar en otra página. Los controles de entrada y ejecución se excluyen del informe; se conservan los resultados calculados y diagnósticos visibles. El informe se titula como **Representación Fermiónica de Laffita (RFL)**. La exportación no convierte las magnitudes geométricas en invariantes físicos ni ejecuta de nuevo el backend.
