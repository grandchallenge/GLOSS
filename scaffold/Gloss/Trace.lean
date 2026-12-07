import Lean
import Gloss.Compat
import Gloss.IR

namespace Gloss.Trace

structure ProofStep where
  index : Nat
  tactic : String
  beforeGoals : Array String := #[]
  afterGoals : Array String := #[]
  introducedHypotheses : Array String := #[]
  solvedGoals : Nat := 0
  operationalNarration : Option String := none
  logicalNarration : Option String := none
  experimentalMathNarration : Option String := none
  warnings : Array Gloss.Diagnostic := #[]
  deriving Repr, Inhabited

structure ProofTrace where
  schemaVersion : String := Gloss.schemaVersion
  declaration : Lean.Name
  steps : Array ProofStep := #[]
  diagnostics : Array Gloss.Diagnostic := #[]
  deriving Repr, Inhabited

/-- Fail closed with E180 until WP5 implements InfoTree proof-state delta capture. -/
def traceDeclaration (declName : Lean.Name) : Except Gloss.Diagnostic ProofTrace :=
  .error {
    code := "E180_PROOF_TRACE_UNAVAILABLE"
    message := s!"Proof-state tracing is not yet implemented for {declName}. Execute WP5."
    severity := "error"
  }

end Gloss.Trace
