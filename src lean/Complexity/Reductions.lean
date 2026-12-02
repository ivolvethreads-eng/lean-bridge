import PRJ199.Complexity.Basic

/-! Polynomial-time many-one reduction helpers. -/

namespace PRJ199
namespace Complexity

/-- Polynomial-time many-one reductions compose transitively. -/
theorem compose_reduction
    {L₁ L₂ L₃ : Language}
    (h₁ : L₁ ≤ₚ L₂)
    (h₂ : L₂ ≤ₚ L₃) :
    L₁ ≤ₚ L₃ :=
  _root_.Complexity.MapReducesPoly.trans h₁ h₂

/-- Package a known reduction as a verified project claim. -/
theorem reduction_is_verified
    {L₁ L₂ : Language}
    (h : L₁ ≤ₚ L₂) :
    ReductionClaim.Verified ⟨L₁, L₂⟩ :=
  h

end Complexity
end PRJ199
