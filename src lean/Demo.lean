/-!
Legacy smoke test retained only for pipeline testing.
It is intentionally NOT imported by the research adapter and does not define
polynomial-time reductions.
-/
namespace PRJ199
namespace Demo

inductive Problem
  | SAT
  | ThreeSAT
  | VertexCover
  | ShortestPath
  deriving DecidableEq, Repr

inductive DemoReduction : Problem → Problem → Prop
  | sat_to_threeSAT : DemoReduction Problem.SAT Problem.ThreeSAT
  | threeSAT_to_vertexCover : DemoReduction Problem.ThreeSAT Problem.VertexCover
  | refl (p : Problem) : DemoReduction p p
  | trans {a b c : Problem} :
      DemoReduction a b → DemoReduction b c → DemoReduction a c

theorem sat_to_vertexCover :
    DemoReduction Problem.SAT Problem.VertexCover := by
  exact DemoReduction.trans
    DemoReduction.sat_to_threeSAT
    DemoReduction.threeSAT_to_vertexCover

end Demo
end PRJ199
