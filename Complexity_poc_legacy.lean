-- Complexity.lean
inductive ComplexityClass
  | P
  | NP
  | NPC

open ComplexityClass

inductive Problem
  | SAT
  | ThreeSAT
  | VertexCover
  | ShortestPath

open Problem

def poly_reduces (p1 p2 : Problem) : Prop := sorry

axiom cook_levin : poly_reduces SAT SAT ∧ (∀ p, poly_reduces p SAT)
axiom sat_is_npc : ∀ p, poly_reduces SAT p → p = VertexCover ∨ p = ThreeSAT → True

theorem reduction_transitive (a b c : Problem) 
  (h1 : poly_reduces a b) (h2 : poly_reduces b c) : poly_reduces a c := sorry