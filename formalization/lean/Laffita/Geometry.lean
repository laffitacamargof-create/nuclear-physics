import Laffita.Algebra

namespace Laffita

/-- Height of a single-particle basis amplitude: Zᵢ = |cᵢ|. -/
noncomputable def amplitudeHeight (A : ℂ) : ℝ :=
  Real.sqrt (probabilityAmplitude A)

theorem amplitudeHeight_nonnegative (A : ℂ) :
    0 ≤ amplitudeHeight A := by
  exact Real.sqrt_nonneg _

/-- Born probability is exactly the square of the representational height. -/
theorem born_probability_eq_height_sq (A : ℂ) :
    probabilityAmplitude A = amplitudeHeight A ^ 2 := by
  unfold amplitudeHeight
  symm
  exact Real.sq_sqrt (probabilityAmplitude_nonnegative A)

/-- The individual three-dimensional node position from the v1.0 definition. -/
noncomputable def nodePosition3D (node : LaffitaNode) : ℝ × ℝ × ℝ :=
  (node.O1, node.O2, amplitudeHeight node.A)

/-- Expected mode occupation for a global many-body state. -/
noncomputable def modeOccupationHeight (occupation : ℝ) : ℝ :=
  Real.sqrt occupation

theorem modeOccupationHeight_nonnegative (occupation : ℝ) :
    0 ≤ modeOccupationHeight occupation := by
  exact Real.sqrt_nonneg _

/-- A candidate amplitude-sensitive distance in the fixed complex basis gauge.
    Its status as a physical metric requires additional covariance and separation proofs. -/
noncomputable def candidateAmplitudeDistance
    (ell sx sy sa : ℝ) (left right : LaffitaNode) : ℝ :=
  ell * Real.sqrt (
    ((left.O1 - right.O1) / sx) ^ 2
      + ((left.O2 - right.O2) / sy) ^ 2
      + (‖left.A - right.A‖ / sa) ^ 2
  )

theorem candidateAmplitudeDistance_nonnegative
    (ell sx sy sa : ℝ) (left right : LaffitaNode)
    (hell : 0 ≤ ell) :
    0 ≤ candidateAmplitudeDistance ell sx sy sa left right := by
  unfold candidateAmplitudeDistance
  exact mul_nonneg hell (Real.sqrt_nonneg _)

/-- Complex-amplitude interference probabilities retain the full relative phase. -/
def constructiveInterferenceProbability (A B : ℂ) : ℝ :=
  probabilityAmplitude (A + B)

def destructiveInterferenceProbability (A B : ℂ) : ℝ :=
  probabilityAmplitude (A - B)

theorem constructiveInterference_nonnegative (A B : ℂ) :
    0 ≤ constructiveInterferenceProbability A B := by
  exact probabilityAmplitude_nonnegative (A + B)

theorem destructiveInterference_nonnegative (A B : ℂ) :
    0 ≤ destructiveInterferenceProbability A B := by
  exact probabilityAmplitude_nonnegative (A - B)

end Laffita
