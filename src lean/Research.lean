import Complexitylib.Classes.NP.Reduction
import Complexitylib.Classes.Containments
import Complexitylib.SAT.ThreeSAT.Completeness
import PRJ199.Complexity.Basic
import PRJ199.Complexity.Reductions
import PRJ199.Complexity.NPComplete
import PRJ199.Complexity.SAT

/-!
PRJ_199 research adapter.

The project consumes real Complexitylib definitions/theorems; it does not
introduce a substitute reduction relation or proof axioms.
-/

namespace PRJ199
namespace Research

open _root_.Complexity

/-- SAT is NP-complete in the selected formal complexity library. -/
theorem sat_is_np_complete :
    _root_.Complexity.NPComplete _root_.Complexity.SAT.language :=
  _root_.Complexity.SAT.NPComplete_language

/-- 3SAT is NP-complete in the selected formal complexity library. -/
theorem three_sat_is_np_complete :
    _root_.Complexity.NPComplete _root_.Complexity.SAT.ThreeSAT.language :=
  _root_.Complexity.SAT.ThreeSAT.NPComplete_language

/-- Every language in P is also in NP. -/
theorem p_subset_np_claim {L : _root_.Complexity.Language}
    (hP : L ∈ _root_.Complexity.P) : L ∈ _root_.Complexity.NP :=
  _root_.Complexity.P_subset_NP hP

/-- Encoded CNF-SAT polynomially reduces to encoded 3SAT. -/
theorem cnfsat_to_three_sat :
    _root_.Complexity.SAT.CNFSAT.language ≤ₚ
      _root_.Complexity.SAT.ThreeSAT.language :=
  _root_.Complexity.SAT.ThreeSAT.cnfsat_le_language

/-- Polynomial-time many-one reduction is transitive. -/
theorem reduction_transitive
    {L₁ L₂ L₃ : _root_.Complexity.Language}
    (h₁ : L₁ ≤ₚ L₂)
    (h₂ : L₂ ≤ₚ L₃) :
    L₁ ≤ₚ L₃ :=
  _root_.Complexity.MapReducesPoly.trans h₁ h₂

/-- All core Phase-2 verification results are exposed from one theorem. -/
theorem core_targets_verified :
    (_root_.Complexity.NPComplete _root_.Complexity.SAT.language) ∧
    (_root_.Complexity.NPComplete _root_.Complexity.SAT.ThreeSAT.language) ∧
    (∀ {L : _root_.Complexity.Language}, L ∈ _root_.Complexity.P → L ∈ _root_.Complexity.NP) ∧
    (_root_.Complexity.SAT.CNFSAT.language ≤ₚ _root_.Complexity.SAT.ThreeSAT.language) :=
  ⟨sat_is_np_complete, three_sat_is_np_complete,
    (by
      intro L hP
      exact _root_.Complexity.P_subset_NP hP),
    cnfsat_to_three_sat⟩

end Research
end PRJ199
  