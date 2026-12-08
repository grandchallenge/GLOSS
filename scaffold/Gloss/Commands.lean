import Lean
import Gloss.Compat
import Gloss.Json
import Gloss.IR
import Gloss.Extract
import Gloss.Normalize
import Gloss.Render
import Gloss.Trace

namespace Gloss.Commands

open Lean Elab Command

private def runGlossCommand (idStx : TSyntax `ident) (explicitMaximal : Bool) : CommandElabM Unit := do
  let declName ← liftCoreM (realizeGlobalConstNoOverloadWithInfo idStx)
  let env ← getEnv
  let cfg : Gloss.ExtractionConfig := {
    normalizationProfile := "surface_preserving"
    includeDefinitionValue := explicitMaximal
    projectCommit := "interactive"
    extractorCommit := "interactive"
  }
  let res ← liftTermElabM (Gloss.extractDeclaration env declName cfg)
  match res with
  | .error diag =>
    logError s!"[{diag.code}] {diag.message}"
  | .ok rawIr =>
    let profile := if explicitMaximal then "surface_preserving" else "mathematical_standard"
    let ir := Gloss.normalize rawIr { profile := profile }
    let rendering := Gloss.Render.canonical ir
    let modeTag := if explicitMaximal then "canonical-explicit (#gloss!)" else "canonical (#gloss)"
    let lossLine :=
      s!"covered={rendering.loss.covered.size}, elided={rendering.loss.elided.size}, " ++
      s!"compressed={rendering.loss.compressed.size}, unrendered={rendering.loss.unrendered.size}"
    let jsonStr := Gloss.Render.toCanonicalJsonString rendering
    let msg :=
      s!"[GLOSS {modeTag} | declaration: {declName} | faithfulness: {rendering.faithfulnessStatus} | {lossLine}]\n" ++
      s!"{rendering.text}\n" ++
      s!"GLOSS_RENDERING_JSON: {jsonStr}"
    logInfoAt idStx msg

/-- `#gloss <decl>`: Render an elaborated Lean declaration into Canonical Controlled English with structured JSON metadata (`WP10`). -/
elab tk:"#gloss " id:ident : command => withRef tk do
  runGlossCommand id false

/-- `#gloss! <decl>`: Force maximally explicit surface-preserving Canonical Controlled English (`docs/10`, `WP10`). -/
elab tk:"#gloss! " id:ident : command => withRef tk do
  runGlossCommand id true

/-- `#gloss_trace <decl>`: Emit structured operational and logical proof-step narration for `<decl>` (`docs/10`, `WP10`). -/
elab tk:"#gloss_trace " id:ident : command => withRef tk do
  let declName ← liftCoreM (realizeGlobalConstNoOverloadWithInfo id)
  let env ← getEnv
  let some cinfo := env.find? declName | do
    logErrorAt id s!"[E110_UNKNOWN_DECLARATION] Declaration '{declName}' not found in environment."
    return ()
  -- Only traverse finalized top-level InfoTrees wrapped in `.context` so mid-command context-free nodes never trigger InfoUtils panic
  let trees := (← getInfoState).trees.toArray.filter (fun
    | .context .. => true
    | _ => false)
  let rawSteps ← (Compat.collectTacticSteps trees : IO _)
  let mut stepLines : Array String := #[]
  let mut stepJson : Array Json := #[]
  for h : i in [0:rawSteps.size] do
    let st := rawSteps[i]
    let head := ((st.tacticSyntax.splitOn " ").headD "tactic").trimAscii.toString
    let op :=
      if st.goalsAfterCount < st.goalsBeforeCount then
        s!"Step {i + 1}: Execute '{head}' ({st.tacticSyntax}), discharging obligation ({st.goalsAfterCount} remaining)."
      else
        s!"Step {i + 1}: Execute '{head}' ({st.tacticSyntax}), transitioning {st.goalsBeforeCount} -> {st.goalsAfterCount} goal(s)."
    stepLines := stepLines.push op
    stepJson := stepJson.push (Json.mkObj [
      ("step_index", toJson i),
      ("tactic", Json.str st.tacticSyntax),
      ("goals_before", toJson st.goalsBeforeCount),
      ("goals_after", toJson st.goalsAfterCount),
      ("operational", Json.str op)
    ])
  let hasProofValue :=
    match cinfo with
    | .thmInfo _ | .defnInfo _ => true
    | _ => cinfo.value?.isSome
  let tracePayload := Gloss.Json.renderCanonical <| Json.mkObj [
    ("schema_version", Json.str Gloss.schemaVersion),
    ("declaration", Json.str declName.toString),
    ("has_elaborated_value", Json.bool hasProofValue),
    ("buffer_tactic_steps", toJson rawSteps.size),
    ("steps", Json.arr stepJson)
  ]
  let summaryBody :=
    if stepLines.isEmpty then
      s!"No active tactic InfoTree steps in current file buffer for '{declName}' (has_elaborated_value={hasProofValue}); use `gloss trace` on source file for full span-aligned proof narration."
    else
      String.intercalate "\n" stepLines.toList
  logInfoAt id (
    s!"[GLOSS proof-trace (#gloss_trace) | declaration: {declName} | steps: {rawSteps.size}]\n" ++
    s!"{summaryBody}\n" ++
    s!"GLOSS_TRACE_JSON: {tracePayload}"
  )

end Gloss.Commands
