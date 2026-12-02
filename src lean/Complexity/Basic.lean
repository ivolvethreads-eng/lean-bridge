import Complexitylib.Classes.NP.Reduction

/-!
PRJ_199 formal complexity surface.

This module aliases the real Complexitylib definitions used by the project;
it does not redefine complexity classes or reductions.
-/

namespace PRJ199
namespace Complexity

abbrev Language := _root_.Complexity.Language
abbrev P := _root_.Complexity.P
abbrev NP := _root_.Complexity.NP

/-- A project-level reduction claim over real Complexitylib languages. -/
structure ReductionClaim where
  source : Language
  target : Language

/-- A reduction claim is verified exactly when its polynomial-time many-one
reduction proposition is available to Lean. -/
def ReductionClaim.Verified (c : ReductionClaim) : Prop :=
  c.source ≤ₚ c.target

/-- Complexitylib's P ⊆ NP theorem exposed by PRJ_199. -/
theorem p_subset_np {L : Language} (hP : L ∈ P) : L ∈ NP :=
  _root_.Complexity.P_subset_NP hP

end Complexity
end PRJ199
