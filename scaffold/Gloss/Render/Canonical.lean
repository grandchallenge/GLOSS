import Gloss.IR

namespace Gloss.Render

structure Clause where
  id : String
  text : String
  nodeIds : Array String
  kind : String := "formal"
  deriving Repr, Inhabited

structure LossEntry where
  nodeId : String
  reasonCode : String
  reason : String
  ruleId : Option String := none
  deriving Repr, Inhabited

structure LossReport where
  covered : Array String := #[]
  compressed : Array LossEntry := #[]
  elided : Array LossEntry := #[]
  unrendered : Array LossEntry := #[]
  exactCoverage : Float := 0.0
  effectiveCoverage : Float := 0.0
  deriving Repr, Inhabited

structure Rendering where
  schemaVersion : String := Gloss.schemaVersion
  irHash : String := "sha256:pending"
  mode : String := "canonical"
  text : String
  clauses : Array Clause
  loss : LossReport
  faithfulnessStatus : String := "partial"
  diagnostics : Array Gloss.Diagnostic := #[]
  deriving Repr, Inhabited

/-- Fail closed until WP3 implements total canonical rendering over the supported IR. -/
def canonical (ir : Gloss.SemanticIR) : Rendering := {
  text := "[unsupported canonical rendering for " ++ ir.declaration.name ++ "]"
  clauses := #[]
  loss := {
    unrendered := ir.nodes.map (fun node => {
      nodeId := node.id
      reasonCode := "unimplemented_renderer"
      reason := "WP3 canonical renderer pending"
    })
  }
  faithfulnessStatus := "partial"
  diagnostics := #[{
    code := "E300_UNIMPLEMENTED_CANONICAL_RENDERER"
    message := "Canonical rendering is not implemented; all nodes are marked unrendered."
    severity := "error"
  }]
}

end Gloss.Render
