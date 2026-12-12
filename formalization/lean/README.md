# Espacio de Laffita — Lean

This Lake project is the proof layer for the mathematical engine.

## Current modules

- `Laffita.Algebra`
  - A node stores (O_1,O_2,A\in\mathbb C) with the amplitude retained as a complex value.
  - The Born probability is defined as `re(A)^2 + im(A)^2` and proved nonnegative.
  - A node displacement stores `ΔO1, ΔO2, ΔRe(A), ΔIm(A)`.
  - Identity, composition, associativity and inverse laws are proved for additive reconfiguration maps.
  - Typed reconfigurations connect configurations only when their basis identities agree.
- `Laffita.Hypergraph`
  - Input and output port sets are independent subsets of the incident vertices.
  - The four port cases are classified.
  - A shared input/output vertex is exhibited, so disjointness is not an axiom.
  - Reversing a binary arrow is proved to preserve its underlying incidence set.
- `Laffita.PartialAndCollective`
  - Equality of partial configuration labels is proved to be an equivalence relation.
  - Equal partial labels induce equal positions under the declared partial geometric map.
  - The occupation of a partial configuration is the sum over its complete-mode fiber, and its square-root height is nonnegative.
  - Collective subsets may overlap and one mode may belong to multiple groups.
  - Individual and collective positions are stored as separate components.

## Build

From this directory:

```bash
lake update
lake build
```

The GitHub workflow `.github/workflows/laffita-lean.yml` runs this build on
changes to the formalization.

## Deliberately unproved at this stage

No theorem is asserted yet for conservation of polygon area/perimeter,
Fubini–Study metric invariance, or spectral invariants under all supported
transformations. Those are separate proof obligations. Numerical regression
tests in the Python engine are not substitutes for Lean proofs.
