import Complexitylib.SAT.ThreeSAT.Completeness
import PRJ199.Complexity.Reductions

/-! SAT/3SAT reductions used as the first formal verification targets. -/

namespace PRJ199
namespace Complexity
namespace SAT

/-- Encoded CNF-SAT polynomially reduces to encoded 3SAT. -/
theorem cnfsat_to_three_sat :
    _root_.Complexity.SAT.CNFSAT.language ≤ₚ
      _root_.Complexity.SAT.ThreeSAT.language :=
  _root_.Complexity.SAT.ThreeSAT.cnfsat_le_language

/-- The reduction above plus 3SAT membership gives NP-completeness. -/
theorem three_sat_is_np_complete :
    _root_.Complexity.NPComplete _root_.Complexity.SAT.ThreeSAT.language :=
  _root_.Complexity.SAT.ThreeSAT.NPComplete_language

end SAT
end Complexity
end PRJ199
