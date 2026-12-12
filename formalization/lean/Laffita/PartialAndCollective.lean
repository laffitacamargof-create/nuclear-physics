import Mathlib

namespace Laffita

/-- A partial configuration map forgets selected labels but not mode identity. -/
def samePartialConfiguration {M C : Type} (partial : M → C)
    (left right : M) : Prop :=
  partial left = partial right

theorem partial_configuration_reflexive {M C : Type} (partial : M → C)
    (mode : M) :
    samePartialConfiguration partial mode mode := by
  rfl

theorem partial_configuration_symmetric {M C : Type} (partial : M → C)
    {left right : M}
    (h : samePartialConfiguration partial left right) :
    samePartialConfiguration partial right left := by
  exact h.symm

theorem partial_configuration_transitive {M C : Type} (partial : M → C)
    {left middle right : M}
    (h₁ : samePartialConfiguration partial left middle)
    (h₂ : samePartialConfiguration partial middle right) :
    samePartialConfiguration partial left right := by
  exact h₁.trans h₂

/-- Equal partial labels induce equal positions under the declared partial map. -/
theorem partial_configuration_geometric_coincidence
    {M C X : Type} (partial : M → C) (geometry : C → X)
    {left right : M}
    (h : samePartialConfiguration partial left right) :
    geometry (partial left) = geometry (partial right) := by
  exact congrArg geometry h

/-- The complete modes lying over one partial configuration. -/
def partialFiber {M C : Type} [Fintype M] [DecidableEq C]
    (partial : M → C) (configuration : C) : Finset M :=
  Finset.univ.filter fun mode => partial mode = configuration

/-- Expected occupation assigned to a partial configuration. -/
def partialOccupation {M C : Type} [Fintype M] [DecidableEq C]
    (partial : M → C) (occupations : M → ℝ) (configuration : C) : ℝ :=
  ∑ mode ∈ partialFiber partial configuration, occupations mode

theorem partialOccupation_nonnegative {M C : Type} [Fintype M] [DecidableEq C]
    (partial : M → C) (occupations : M → ℝ) (configuration : C)
    (h : ∀ mode ∈ partialFiber partial configuration, 0 ≤ occupations mode) :
    0 ≤ partialOccupation partial occupations configuration := by
  unfold partialOccupation
  apply Finset.sum_nonneg
  intro mode hmem
  exact h mode hmem

/-- The generalized partial-configuration height sqrt(N_kappa). -/
def partialOccupationHeight {M C : Type} [Fintype M] [DecidableEq C]
    (partial : M → C) (occupations : M → ℝ) (configuration : C) : ℝ :=
  Real.sqrt (partialOccupation partial occupations configuration)

theorem partialOccupationHeight_nonnegative {M C : Type} [Fintype M] [DecidableEq C]
    (partial : M → C) (occupations : M → ℝ) (configuration : C)
    (h : ∀ mode ∈ partialFiber partial configuration, 0 ≤ occupations mode) :
    0 ≤ partialOccupationHeight partial occupations configuration := by
  exact Real.sqrt_nonneg _

/-- A family of collective subsets; members are not required to be disjoint. -/
abbrev CollectiveFamily (V : Type) := Finset (Finset V)

def collectiveMembership {V : Type} [DecidableEq V]
    (family : CollectiveFamily V) (vertex : V) : Finset (Finset V) :=
  family.filter fun group => vertex ∈ group

/-- Two distinct collective sets may share a common mode. -/
def overlappingCollectiveExample : CollectiveFamily (Fin 3) :=
  {{0, 1}, {0, 2}}

theorem collective_sets_can_overlap :
    ({0, 1} : Finset (Fin 3)) ∩ {0, 2} = {0} := by
  decide

theorem shared_mode_has_multiple_collective_memberships :
    (collectiveMembership overlappingCollectiveExample 0).card = 2 := by
  decide

/-- Collective coordinates are attached to subsets, not substituted for
    the individual coordinate attached to each mode. -/
structure CollectiveGeometry (V : Type) where
  individualPosition : V → ℝ × ℝ × ℝ
  collectivePosition : Finset V → ℝ × ℝ × ℝ

def extendedPosition {V : Type} (geometry : CollectiveGeometry V)
    (vertex : V) (groups : Finset (Finset V)) :
    (ℝ × ℝ × ℝ) × List (ℝ × ℝ × ℝ) :=
  (geometry.individualPosition vertex,
    groups.toList.map geometry.collectivePosition)

end Laffita
