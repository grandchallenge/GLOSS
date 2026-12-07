import Lean
import Gloss.Compat
import Gloss.Json
import Gloss.IR

namespace Gloss.Trace

open Lean

structure ProofStep where
  index : Nat
  tactic : String
  elaborator : String
  startByte : Option Nat := none
  endByte : Option Nat := none
  beforeGoalsText : String
  afterGoalsText : String
  beforeCount : Nat := 0
  afterCount : Nat := 0
  operationalNarration : String
  logicalNarration : String
  warnings : Array Gloss.Diagnostic := #[]
  deriving Repr, Inhabited

structure ProofTrace where
  schemaVersion : String := Gloss.schemaVersion
  declaration : String
  steps : Array ProofStep := #[]
  diagnostics : Array Gloss.Diagnostic := #[]
  deriving Repr, Inhabited

private def narrateRawStep (st : Compat.RawTacticStep) : String × String :=
  let head := ((st.tacticSyntax.splitOn " ").headD "tactic").trimAscii.toString
  let discharged := st.goalsAfterCount < st.goalsBeforeCount
  let op :=
    if discharged then
      s!"Execute '{head}' ({st.tacticSyntax}), discharging goal ({st.goalsAfterCount} remaining)."
    else
      s!"Execute '{head}' ({st.tacticSyntax}), transitioning from {st.goalsBeforeCount} to {st.goalsAfterCount} goal(s)."
  let log :=
    if st.goalsAfterCount == 0 then
      "All active proof obligations are discharged."
    else
      s!"Remaining primary obligation state: {st.goalsAfterText}"
  (op, log)

/-- Elaborate Lean source text and capture `InfoTree` proof-state transitions (`WP5`). -/
unsafe def traceFromSource
    (source : String)
    (declName : String)
    (fileName : String := "<memory>.lean") : IO (Except Gloss.Diagnostic ProofTrace) := do
  let (_, trees, diags) ← Compat.elaborateSourceWithInfoTrees source fileName
  if let some err := diags.find? (fun d => d.severity == "error") then
    return .error err
  let rawSteps ← Compat.collectTacticSteps trees
  if rawSteps.isEmpty then
    return .error {
      code := "E180_PROOF_TRACE_UNAVAILABLE"
      severity := "error"
      message := s!"No tactic InfoTree transitions found for {declName} in {fileName}."
    }
  let mut steps : Array ProofStep := #[]
  for h : i in [0:rawSteps.size] do
    let rs := rawSteps[i]
    let (op, log) := narrateRawStep rs
    steps := steps.push {
      index := i
      tactic := rs.tacticSyntax
      elaborator := rs.elaboratorName
      startByte := rs.startByte
      endByte := rs.endByte
      beforeGoalsText := rs.goalsBeforeText
      afterGoalsText := rs.goalsAfterText
      beforeCount := rs.goalsBeforeCount
      afterCount := rs.goalsAfterCount
      operationalNarration := op
      logicalNarration := log
    }
  pure (.ok {
    declaration := declName
    steps := steps
    diagnostics := diags.filter (fun d => d.severity != "error")
  })

end Gloss.Trace
