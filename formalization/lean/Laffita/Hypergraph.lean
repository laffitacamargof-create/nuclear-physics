import Mathlib

namespace Laffita

/-- A binary connection keeps incidence separate from arrow orientation. -/
structure BinaryConnection (V : Type) where
  source : V
  target : V

def BinaryConnection.reverse {V : Type} (edge : BinaryConnection V) : BinaryConnection V :=
  ⟨edge.target, edge.source⟩

def BinaryConnection.incidenceVertices {V : Type} [DecidableEq V]
    (edge : BinaryConnection V) : Finset V :=
  {edge.source, edge.target}

theorem reversing_arrow_preserves_incidence {V : Type} [DecidableEq V]
    (edge : BinaryConnection V) :
    edge.reverse.incidenceVertices = edge.incidenceVertices := by
  ext vertex
  simp [BinaryConnection.reverse, BinaryConnection.incidenceVertices, or_comm]

inductive PortSemantics where
  | bidirectional
  | inputOnly
  | outputOnly
  | directed
  deriving DecidableEq, Repr

/-- Hyperedge with independent input and output port sets.
    They are allowed to overlap; no disjointness axiom is imposed. -/
structure Hyperedge (V : Type) [DecidableEq V] where
  vertices : Finset V
  inputs : Finset V
  outputs : Finset V
  inputs_subset : inputs ⊆ vertices
  outputs_subset : outputs ⊆ vertices

def Hyperedge.portSemantics {V : Type} [DecidableEq V]
    (edge : Hyperedge V) : PortSemantics :=
  if edge.inputs = ∅ then
    if edge.outputs = ∅ then .bidirectional else .outputOnly
  else if edge.outputs = ∅ then .inputOnly else .directed

def Hyperedge.overlappingPorts {V : Type} [DecidableEq V]
    (edge : Hyperedge V) : Finset V :=
  edge.inputs ∩ edge.outputs

theorem no_ports_means_bidirectional {V : Type} [DecidableEq V]
    (edge : Hyperedge V) (hIn : edge.inputs = ∅) (hOut : edge.outputs = ∅) :
    edge.portSemantics = .bidirectional := by
  simp [Hyperedge.portSemantics, hIn, hOut]

theorem input_only_semantics {V : Type} [DecidableEq V]
    (edge : Hyperedge V) (hIn : edge.inputs ≠ ∅) (hOut : edge.outputs = ∅) :
    edge.portSemantics = .inputOnly := by
  simp [Hyperedge.portSemantics, hIn, hOut]

theorem output_only_semantics {V : Type} [DecidableEq V]
    (edge : Hyperedge V) (hIn : edge.inputs = ∅) (hOut : edge.outputs ≠ ∅) :
    edge.portSemantics = .outputOnly := by
  simp [Hyperedge.portSemantics, hIn, hOut]

theorem directed_semantics {V : Type} [DecidableEq V]
    (edge : Hyperedge V) (hIn : edge.inputs ≠ ∅) (hOut : edge.outputs ≠ ∅) :
    edge.portSemantics = .directed := by
  simp [Hyperedge.portSemantics, hIn, hOut]

/-- Concrete witness that a vertex may be both an input and an output. -/
def sharedPortExample : Hyperedge (Fin 2) where
  vertices := {0, 1}
  inputs := {0}
  outputs := {0, 1}
  inputs_subset := by decide
  outputs_subset := by decide

theorem input_output_overlap_is_permitted :
    sharedPortExample.overlappingPorts = {0} := by
  decide

end Laffita
