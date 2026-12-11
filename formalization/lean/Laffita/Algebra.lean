import Mathlib

namespace Laffita

/-- Complex coefficient attached to one selected basis state. -/
def probabilityAmplitude (A : ℂ) : ℝ := A.re ^ 2 + A.im ^ 2

/-- Born probability associated with a complex basis amplitude. -/
theorem probabilityAmplitude_nonnegative (A : ℂ) :
    0 ≤ probabilityAmplitude A := by
  unfold probabilityAmplitude
  positivity

/-- A normalized expansion in a finite orthonormal basis. -/
def IsNormalizedBasisExpansion {n : ℕ} (amplitudes : Fin n → ℂ) : Prop :=
  ∑ i : Fin n, probabilityAmplitude (amplitudes i) = 1

/-- One Laffita node stores two real observables and one full complex amplitude. -/
structure LaffitaNode where
  id : Nat
  O1 : ℝ
  O2 : ℝ
  A : ℂ

def LaffitaNode.probability (node : LaffitaNode) : ℝ :=
  probabilityAmplitude node.A

theorem node_probability_nonnegative (node : LaffitaNode) :
    0 ≤ node.probability := by
  exact probabilityAmplitude_nonnegative node.A

/-- Four real components encode O₁, O₂, Re(A), Im(A) without losing phase. -/
abbrev NodeDelta (α : Type) := α × α × α × α

def nodeCoordinates (node : LaffitaNode) : NodeDelta ℝ :=
  (node.O1, node.O2, node.A.re, node.A.im)

/-- A reconfiguration is a node-wise displacement over a fixed indexed basis. -/
abbrev Reconfiguration (n : ℕ) (α : Type) [AddCommGroup α] :=
  Fin n → NodeDelta α

def identityReconfiguration {n : ℕ} {α : Type} [AddCommGroup α] :
    Reconfiguration n α := fun _ => 0

def composeReconfigurations {n : ℕ} {α : Type} [AddCommGroup α]
    (first second : Reconfiguration n α) : Reconfiguration n α :=
  fun i => first i + second i

def inverseReconfiguration {n : ℕ} {α : Type} [AddCommGroup α]
    (transition : Reconfiguration n α) : Reconfiguration n α :=
  fun i => -transition i

theorem reconfiguration_left_identity {n : ℕ} {α : Type} [AddCommGroup α]
    (transition : Reconfiguration n α) :
    composeReconfigurations identityReconfiguration transition = transition := by
  funext i
  simp [composeReconfigurations, identityReconfiguration]

theorem reconfiguration_right_identity {n : ℕ} {α : Type} [AddCommGroup α]
    (transition : Reconfiguration n α) :
    composeReconfigurations transition identityReconfiguration = transition := by
  funext i
  simp [composeReconfigurations, identityReconfiguration]

theorem reconfiguration_associative {n : ℕ} {α : Type} [AddCommGroup α]
    (first second third : Reconfiguration n α) :
    composeReconfigurations (composeReconfigurations first second) third =
      composeReconfigurations first (composeReconfigurations second third) := by
  funext i
  simp [composeReconfigurations, add_assoc]

theorem reconfiguration_inverse_right {n : ℕ} {α : Type} [AddCommGroup α]
    (transition : Reconfiguration n α) :
    composeReconfigurations transition (inverseReconfiguration transition) =
      identityReconfiguration := by
  funext i
  simp [composeReconfigurations, inverseReconfiguration, identityReconfiguration]

theorem reconfiguration_inverse_left {n : ℕ} {α : Type} [AddCommGroup α]
    (transition : Reconfiguration n α) :
    composeReconfigurations (inverseReconfiguration transition) transition =
      identityReconfiguration := by
  funext i
  simp [composeReconfigurations, inverseReconfiguration, identityReconfiguration]

/-- A configuration carries an explicit basis identity and indexed Laffita nodes. -/
structure Configuration (n : ℕ) where
  basisId : String
  nodes : Fin n → LaffitaNode

/-- A typed transition may only connect configurations in the same basis. -/
structure LaffitaReconfigurationBetween {n : ℕ}
    (source target : Configuration n) where
  displacement : Reconfiguration n ℝ
  basis_preserved : source.basisId = target.basisId
  node_displacements : ∀ i,
    nodeCoordinates (target.nodes i) =
      nodeCoordinates (source.nodes i) + displacement i

def identityBetween {n : ℕ} (source : Configuration n) :
    LaffitaReconfigurationBetween source source where
  displacement := identityReconfiguration
  basis_preserved := rfl
  node_displacements := by
    intro i
    simp [nodeCoordinates, identityReconfiguration]

def composeBetween {n : ℕ} {source middle target : Configuration n}
    (first : LaffitaReconfigurationBetween source middle)
    (second : LaffitaReconfigurationBetween middle target) :
    LaffitaReconfigurationBetween source target where
  displacement := composeReconfigurations first.displacement second.displacement
  basis_preserved := first.basis_preserved.trans second.basis_preserved
  node_displacements := by
    intro i
    calc
      nodeCoordinates (target.nodes i) =
          nodeCoordinates (middle.nodes i) + second.displacement i :=
        second.node_displacements i
      _ = (nodeCoordinates (source.nodes i) + first.displacement i) +
          second.displacement i := by rw [first.node_displacements i]
      _ = nodeCoordinates (source.nodes i) +
          composeReconfigurations first.displacement second.displacement i := by
        simp [composeReconfigurations, add_assoc]

def inverseBetween {n : ℕ} {source target : Configuration n}
    (transition : LaffitaReconfigurationBetween source target) :
    LaffitaReconfigurationBetween target source where
  displacement := inverseReconfiguration transition.displacement
  basis_preserved := transition.basis_preserved.symm
  node_displacements := by
    intro i
    calc
      nodeCoordinates (source.nodes i) =
          nodeCoordinates (source.nodes i) +
            (transition.displacement i + -transition.displacement i) := by simp
      _ = (nodeCoordinates (source.nodes i) + transition.displacement i) +
            -transition.displacement i := by simp [add_assoc]
      _ = nodeCoordinates (target.nodes i) +
            inverseReconfiguration transition.displacement i := by
        rw [← transition.node_displacements i]
        rfl

theorem distinct_basis_excludes_reconfiguration {n : ℕ}
    (source target : Configuration n)
    (h : source.basisId ≠ target.basisId) :
    ¬ Nonempty (LaffitaReconfigurationBetween source target) := by
  intro transition
  exact h transition.some.basis_preserved

end Laffita
