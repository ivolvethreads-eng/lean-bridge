namespace PRJ199

/-- Problems used by the Phase-2 reasoning prototype. -/
inductive Problem
  | SAT
  | ThreeSAT
  | VertexCover
  | ShortestPath
  deriving DecidableEq, Repr

/--
A library-facing contract for polynomial-time reduction facts.
The concrete meaning of `polyReduces` is supplied by an external formal
complexity library adapter.  This layer keeps the reasoning interface small
and axiom-free.
-/
structure ComplexityTheory where
  polyReduces : Problem → Problem → Prop
  reduction_transitive :
    ∀ a b c, polyReduces a b → polyReduces b c → polyReduces a c

/-- A reduction claim in the internal representation. -/
def ReductionClaim (T : ComplexityTheory) (a b : Problem) : Prop :=
  T.polyReduces a b

/-- Kernel-checkable composition of two reduction facts. -/
theorem reduction_transitive
    (T : ComplexityTheory)
    (a b c : Problem)
    (h₁ : T.polyReduces a b)
    (h₂ : T.polyReduces b c) :
    T.polyReduces a c :=
  T.reduction_transitive a b c h₁ h₂

/--
Test-only concrete relation used to smoke-test the bridge without depending
on a third-party library.  It is deliberately named `DemoReduction` so that
it cannot be mistaken for a real polynomial-time reduction formalization.
-/
inductive DemoReduction : Problem → Problem → Prop
  | sat_to_threeSAT : DemoReduction Problem.SAT Problem.ThreeSAT
  | threeSAT_to_vertexCover : DemoReduction Problem.ThreeSAT Problem.VertexCover
  | refl (p : Problem) : DemoReduction p p
  | trans {a b c : Problem} :
      DemoReduction a b → DemoReduction b c → DemoReduction a c

/-- Test theory exposing the same interface as a real complexity library. -/
def demoTheory : ComplexityTheory where
  polyReduces := DemoReduction
  reduction_transitive := by
    intro a b c h₁ h₂
    exact DemoReduction.trans h₁ h₂

/-- A complete, axiom-free smoke test for the bridge pipeline. -/
theorem demo_sat_to_vertexCover :
    demoTheory.polyReduces Problem.SAT Problem.VertexCover := by
  exact DemoReduction.trans
    DemoReduction.sat_to_threeSAT
    DemoReduction.threeSAT_to_vertexCover

end PRJ199
