import Lean

namespace Gloss

/-- Schema and package versions serialized into every public GLOSS artifact. -/
def schemaVersion : String := "1.0.0"
def packageVersion : String := "1.0.0"
def supportedLeanVersion : String := "v4.32.0"
def supportedMathlibVersion : String := "v4.32.0"

structure Diagnostic where
  code : String
  severity : String := "error"
  message : String
  nodeId : Option String := none
  spanId : Option String := none
  deriving Repr, Inhabited, BEq

namespace Compat

open Lean Meta Elab

def trimStr (s : String) : String :=
  s.trimAscii.toString

/-- Pure, deterministic 64-bit FNV-1a hash formatted as 16 lowercase hex chars. -/
def fnv1a64Hex (input : String) : String :=
  let bytes := input.toUTF8
  let prime : UInt64 := 1099511628211
  let offset : UInt64 := 14695981039346656037
  let h := bytes.foldl (fun acc b => (acc ^^^ b.toUInt64) * prime) offset
  let hexDigits : Array Char := #['0','1','2','3','4','5','6','7','8','9','a','b','c','d','e','f']
  Id.run do
    let mut chars : Array Char := Array.mkEmpty 16
    for i in [0:16] do
      let shift := ((15 - i) * 4).toUInt64
      let nibble := ((h >>> shift) &&& 0xf).toNat
      chars := chars.push (hexDigits[nibble]!)
    pure (String.ofList chars.toList)

structure RawTermSpan where
  headSymbol : Option String
  isBinder : Bool
  binderName : Option String
  startByte : Nat
  endByte : Nat
  provenance : String -- "original" | "synthetic"
  deriving Repr, Inhabited

structure RawTacticStep where
  tacticSyntax : String
  elaboratorName : String
  startByte : Option Nat
  endByte : Option Nat
  goalsBeforeText : String
  goalsAfterText : String
  goalsBeforeCount : Nat
  goalsAfterCount : Nat
  deriving Repr, Inhabited

/-- Initialize Lean's module search path using sysroot and LEAN_PATH (set by `lake exe` / `lake env`). -/
unsafe def initEnvironmentSearchPath : IO Unit := do
  Lean.enableInitializersExecution
  let sysroot ← Lean.findSysroot
  let envPath ← IO.getEnv "LEAN_PATH"
  let extraPaths : SearchPath :=
    match envPath with
    | some p => System.SearchPath.parse p
    | none => []
  Lean.initSearchPath sysroot extraPaths

/-- Import compiled modules into a fresh `Lean.Environment`. -/
unsafe def loadEnvironment (modules : Array Name) : IO Environment := do
  initEnvironmentSearchPath
  let imports := modules.map (fun m => { module := m : Import })
  Lean.importModules imports {} 0

/-- Execute a `MetaM` action against an existing `Environment`. -/
def runMetaInEnv (env : Environment) (fileName : String := "<env>") (act : MetaM α) : IO α := do
  let coreCtx : Core.Context := {
    fileName := fileName
    fileMap := FileMap.ofString ""
    maxHeartbeats := 2000000
    maxRecDepth := 2048
  }
  let coreState : Core.State := { env := env }
  let (res, _) ← (act.run').toIO coreCtx coreState
  pure res

/-- Pretty-print an expression inside the current local context in `MetaM`. -/
def prettyExpr (e : Expr) : MetaM String := do
  let fmt ← Meta.ppExpr e
  pure (fmt.pretty 120)

/-- Look up optional docstring for a declaration. -/
def findDeclDocString? (env : Environment) (declName : Name) : IO (Option String) := do
  try
    Lean.findDocString? env declName
  catch _ =>
    pure none

/-- Look up defining module name for an imported or local declaration. -/
def findDeclModuleName? (env : Environment) (declName : Name) : Option String :=
  match env.getModuleIdxFor? declName with
  | some idx =>
    let modNames := env.header.moduleNames
    if h : idx.toNat < modNames.size then
      some (modNames[idx.toNat].toString)
    else
      none
  | none => none

private def classifySyntaxProvenance (stx : Syntax) : Option (Nat × Nat × String) :=
  match stx.getPos? false, stx.getTailPos? false with
  | some s, some e =>
    let prov :=
      match stx.getHeadInfo with
      | .original .. => "original"
      | .synthetic .. => "synthetic"
      | .none => "inferred"
    some (s.byteIdx, e.byteIdx, prov)
  | _, _ => none

/-- Elaborate Lean source text in-memory and capture both the resulting `Environment` and `InfoTree`s. -/
unsafe def elaborateSourceWithInfoTrees
    (source : String)
    (fileName : String := "<memory>.lean") :
    IO (Environment × Array InfoTree × Array Gloss.Diagnostic) := do
  initEnvironmentSearchPath
  let inputCtx := Parser.mkInputContext source fileName
  let (header, parserState, messages) ← Parser.parseHeader inputCtx
  let (env, messages) ← Elab.processHeader header {} messages inputCtx
  let cmdState0 := Command.mkState env messages {}
  let cmdState := { cmdState0 with infoState := { cmdState0.infoState with enabled := true } }
  let frontendState ← Elab.IO.processCommands inputCtx parserState cmdState
  let finalState := frontendState.commandState
  let mut diags : Array Gloss.Diagnostic := #[]
  for msg in finalState.messages.toList do
    let sev :=
      match msg.severity with
      | .error => "error"
      | .warning => "warning"
      | .information => "info"
    let text ← msg.data.toString
    diags := diags.push {
      code := if sev == "error" then "E120_ELABORATION_MESSAGE" else "I100_ELABORATION_INFO"
      severity := sev
      message := trimStr text
    }
  pure (finalState.env, finalState.infoState.trees.toArray, diags)

/-- Traverse `InfoTree`s to extract source byte spans aligned to elaborated terms and binders. -/
def collectTermSpans (trees : Array InfoTree) : IO (Array RawTermSpan) := do
  let ref ← IO.mkRef (#[] : Array RawTermSpan)
  for tree in trees do
    tree.visitM' (m := IO)
      (preNode := fun _ctx info _children => do
        match info with
        | .ofTermInfo ti =>
          match classifySyntaxProvenance ti.stx with
          | some (sb, eb, prov) =>
            let headSym :=
              match ti.expr.getAppFn with
              | .const c _ => some c.toString
              | _ => none
            let bName :=
              if ti.isBinder then
                match ti.expr with
                | .fvar fv =>
                  match ti.lctx.find? fv with
                  | some decl => some decl.userName.toString
                  | none => none
                | _ => none
              else none
            ref.modify (fun arr => arr.push {
              headSymbol := headSym
              isBinder := ti.isBinder
              binderName := bName
              startByte := sb
              endByte := eb
              provenance := prov
            })
          | none => pure ()
          pure true
        | _ => pure true)
  ref.get

/-- Traverse `InfoTree`s to extract before/after proof-state transitions per tactic invocation. -/
def collectTacticSteps (trees : Array InfoTree) : IO (Array RawTacticStep) := do
  let ref ← IO.mkRef (#[] : Array RawTacticStep)
  for tree in trees do
    tree.visitM' (m := IO)
      (preNode := fun ctx info _children => do
        match info with
        | .ofTacticInfo ti =>
          let tacText := trimStr ((ti.stx.prettyPrint).pretty 100)
          let spanOpt := classifySyntaxProvenance ti.stx
          let beforeFmt ← ({ ctx with mctx := ti.mctxBefore }).ppGoals ti.goalsBefore
          let afterFmt ← ({ ctx with mctx := ti.mctxAfter }).ppGoals ti.goalsAfter
          let (sb?, eb?) :=
            match spanOpt with
            | some (s, e, _) => (some s, some e)
            | none => (none, none)
          ref.modify (fun arr => arr.push {
            tacticSyntax := tacText
            elaboratorName := ti.elaborator.toString
            startByte := sb?
            endByte := eb?
            goalsBeforeText := trimStr (beforeFmt.pretty 120)
            goalsAfterText := trimStr (afterFmt.pretty 120)
            goalsBeforeCount := ti.goalsBefore.length
            goalsAfterCount := ti.goalsAfter.length
          })
          pure true
        | _ => pure true)
  ref.get

end Compat
end Gloss
