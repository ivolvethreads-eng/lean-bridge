import Complexitylib.Classes.NP.Reduction
import Complexitylib.SAT.ThreeSAT.Completeness

/-! NP-completeness results used by the PRJ_199 research demo. -/

namespace PRJ199
namespace Complexity

/-- SAT is NP-complete in Complexitylib. -/
theorem sat_np_complete :
    _root_.Complexity.NPComplete _root_.Complexity.SAT.language :=
  _root_.Complexity.SAT.NPComplete_language

/-- 3SAT is NP-complete in Complexitylib. -/
theorem three_sat_np_complete :
    _root_.Complexity.NPComplete _root_.Complexity.SAT.ThreeSAT.language :=
  _root_.Complexity.SAT.ThreeSAT.NPComplete_language

end Complexity
end PRJ199
