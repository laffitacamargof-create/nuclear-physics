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

/-- Three components of an abstract Laffita node displacement:
    ΔO₁, ΔO₂ and the full complex-amplitude displacement ΔA. -/
abbrev NodeDelta (α : Type) := α × α × α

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
    composeReconfigurations (identityReconfiguration) transition = transition := by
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

/-- Basis identity is part of the configuration, not a display coordinate. -/
structure Configuration (n : ℕ) (α : Type) where
  basisId : String
  coordinates : Fin n → NodeDelta α

def BasisPreserving {n : ℕ} {α : Type}
    (source target : Configuration n α) : Prop :=
  source.basisId = target.basisId

theorem distinct_basis_is_not_basis_preserving {n : ℕ} {α : Type}
    (source target : Configuration n α)
    (h : source.basisId ≠ target.basisId) :
    ¬ BasisPreserving source target := by
  simpa [BasisPreserving] using h

end Laffita
