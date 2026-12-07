import Lean
import Gloss.Compat
import Gloss.Json

namespace Gloss

open Lean

structure ToolchainInfo where
  leanVersion : String := Gloss.supportedLeanVersion
  mathlibVersion : Option String := some Gloss.supportedMathlibVersion
  projectCommit : String := "local"
  extractorCommit : String := "local"
  deriving Repr, Inhabited

structure SourceMetadata where
  repository : Option String := some "grandchallenge/GLOSS"
  commit : Option String := none
  file : Option String := none
  module : String
  declarationName : String
  sourceHash : String
  deriving Repr, Inhabited

structure DeclarationMetadata where
  kind : String -- theorem | lemma | definition | axiom | opaque | structure | class | instance | inductive | example | other
  name : String
  typeNode : String
  valueNode : Option String := none
  attributes : Array String := #[]
  docstring : Option String := none
  deriving Repr, Inhabited

structure IRNode where
  id : String
  kind : String -- 27-kind enum in schemas/semantic_ir.schema.json
  children : Array String := #[]
  typeNode : Option String := none
  headSymbol : Option String := none
  binderIds : Array String := #[]
  spanIds : Array String := #[]
  importance : String := "material" -- critical | material | presentational | implementation
  payload : Array (String × Json) := #[]
  deriving Inhabited

structure BinderRecord where
  id : String
  displayName : String
  originalName : Option String := none
  binderKind : String := "explicit" -- explicit | implicit | strict_implicit | instance | pattern | generated
  typeNode : String
  dependencyIds : Array String := #[]
  scopeNode : Option String := none
  semanticRole : String := "term_variable" -- type_parameter | structure_assumption | term_variable | hypothesis | index | proof_irrelevant_argument | unknown
  spanIds : Array String := #[]
  implicitnessReason : Option String := none
  deriving Repr, Inhabited

structure SymbolRecord where
  qualifiedName : String
  shortName : Option String := none
  kind : String
  module : Option String := none
  typeFingerprint : Option String := none
  notationCandidates : Array String := #[]
  ruleIds : Array String := #[]
  deriving Repr, Inhabited

structure SpanRecord where
  id : String
  file : Option String := none
  startByte : Option Nat := none
  endByte : Option Nat := none
  provenance : String := "absent" -- original | synthetic | inferred | reconstructed | absent
  confidence : String := "absent" -- exact | containing | nearest_ancestor | absent
  deriving Repr, Inhabited

structure NormEvent where
  ruleId : String
  beforeNodes : Array String := #[]
  afterNodes : Array String := #[]
  justification : String := "definitional" -- definitional | theorem | presentational
  deriving Repr, Inhabited

structure SemanticIR where
  schemaVersion : String := Gloss.schemaVersion
  normalizationProfile : String := "surface_preserving"
  toolchain : ToolchainInfo := {}
  source : SourceMetadata
  declaration : DeclarationMetadata
  rootNode : String
  nodes : Array IRNode := #[]
  binders : Array BinderRecord := #[]
  symbols : Array SymbolRecord := #[]
  spans : Array SpanRecord := #[]
  normalization : Array NormEvent := #[]
  warnings : Array Diagnostic := #[]
  proofTraceRef : Option String := none
  deriving Inhabited

namespace IR

private def optStrJson : Option String → Json
  | some s => Json.str s
  | none => Json.null

private def optNatJson : Option Nat → Json
  | some n => toJson n
  | none => Json.null

def diagnosticToJson (d : Diagnostic) : Json :=
  Json.mkObj [
    ("code", Json.str d.code),
    ("severity", Json.str d.severity),
    ("message", Json.str d.message),
    ("node_id", optStrJson d.nodeId),
    ("span_id", optStrJson d.spanId)
  ]

def toolchainToJson (t : ToolchainInfo) : Json :=
  Json.mkObj [
    ("lean_version", Json.str t.leanVersion),
    ("mathlib_version", optStrJson t.mathlibVersion),
    ("project_commit", Json.str t.projectCommit),
    ("extractor_commit", Json.str t.extractorCommit)
  ]

def sourceToJson (s : SourceMetadata) : Json :=
  Json.mkObj [
    ("repository", optStrJson s.repository),
    ("commit", optStrJson s.commit),
    ("file", optStrJson s.file),
    ("module", Json.str s.module),
    ("declaration_name", Json.str s.declarationName),
    ("source_hash", Json.str s.sourceHash)
  ]

def declarationToJson (d : DeclarationMetadata) : Json :=
  Json.mkObj [
    ("kind", Json.str d.kind),
    ("name", Json.str d.name),
    ("type_node", Json.str d.typeNode),
    ("value_node", optStrJson d.valueNode),
    ("attributes", Json.arr (d.attributes.map Json.str)),
    ("docstring", optStrJson d.docstring)
  ]

def nodeToJson (n : IRNode) : Json :=
  Json.mkObj [
    ("id", Json.str n.id),
    ("kind", Json.str n.kind),
    ("children", Json.arr (n.children.map Json.str)),
    ("type_node", optStrJson n.typeNode),
    ("head_symbol", optStrJson n.headSymbol),
    ("binder_ids", Json.arr (n.binderIds.map Json.str)),
    ("span_ids", Json.arr (n.spanIds.map Json.str)),
    ("importance", Json.str n.importance),
    ("payload", Json.mkObj n.payload.toList)
  ]

def binderToJson (b : BinderRecord) : Json :=
  Json.mkObj [
    ("id", Json.str b.id),
    ("display_name", Json.str b.displayName),
    ("original_name", optStrJson b.originalName),
    ("binder_kind", Json.str b.binderKind),
    ("type_node", Json.str b.typeNode),
    ("dependency_ids", Json.arr (b.dependencyIds.map Json.str)),
    ("scope_node", optStrJson b.scopeNode),
    ("semantic_role", Json.str b.semanticRole),
    ("span_ids", Json.arr (b.spanIds.map Json.str)),
    ("implicitness_reason", optStrJson b.implicitnessReason)
  ]

def symbolToJson (s : SymbolRecord) : Json :=
  Json.mkObj [
    ("qualified_name", Json.str s.qualifiedName),
    ("short_name", optStrJson s.shortName),
    ("kind", Json.str s.kind),
    ("module", optStrJson s.module),
    ("type_fingerprint", optStrJson s.typeFingerprint),
    ("notation_candidates", Json.arr (s.notationCandidates.map Json.str)),
    ("rule_ids", Json.arr (s.ruleIds.map Json.str))
  ]

def spanToJson (sp : SpanRecord) : Json :=
  Json.mkObj [
    ("id", Json.str sp.id),
    ("file", optStrJson sp.file),
    ("start_byte", optNatJson sp.startByte),
    ("end_byte", optNatJson sp.endByte),
    ("provenance", Json.str sp.provenance),
    ("confidence", Json.str sp.confidence)
  ]

def normToJson (ev : NormEvent) : Json :=
  Json.mkObj [
    ("rule_id", Json.str ev.ruleId),
    ("before_nodes", Json.arr (ev.beforeNodes.map Json.str)),
    ("after_nodes", Json.arr (ev.afterNodes.map Json.str)),
    ("justification", Json.str ev.justification)
  ]

def toJson (ir : SemanticIR) : Json :=
  Gloss.Json.canonicalizeJson <| Json.mkObj [
    ("schema_version", Json.str ir.schemaVersion),
    ("normalization_profile", Json.str ir.normalizationProfile),
    ("toolchain", toolchainToJson ir.toolchain),
    ("source", sourceToJson ir.source),
    ("declaration", declarationToJson ir.declaration),
    ("root_node", Json.str ir.rootNode),
    ("nodes", Json.arr (ir.nodes.map nodeToJson)),
    ("binders", Json.arr (ir.binders.map binderToJson)),
    ("symbols", Json.arr (ir.symbols.map symbolToJson)),
    ("spans", Json.arr (ir.spans.map spanToJson)),
    ("normalization", Json.arr (ir.normalization.map normToJson)),
    ("warnings", Json.arr (ir.warnings.map diagnosticToJson)),
    ("proof_trace_ref", optStrJson ir.proofTraceRef)
  ]

def toCanonicalJsonString (ir : SemanticIR) : String :=
  Gloss.Json.renderCanonical (toJson ir)

private def jReqStr (j : Json) (k : String) : Except String String := do
  let v ← j.getObjVal? k
  v.getStr?

private def jOptStr (j : Json) (k : String) : Option String :=
  match j.getObjVal? k with
  | .ok (.str s) => some s
  | _ => none

private def jStrArr (j : Json) (k : String) : Array String :=
  match j.getObjVal? k with
  | .ok (.arr xs) => xs.filterMap (fun x => match x with | .str s => some s | _ => none)
  | _ => #[]

/-- Parse a schema-valid SemanticIR JSON object back into Lean `SemanticIR` for offline CLI rendering. -/
def fromJson (j : Json) : Except String SemanticIR := do
  let sv ← jReqStr j "schema_version"
  if !(sv.startsWith "1.") then
    throw s!"E160_INCOMPATIBLE_SCHEMA_MAJOR: Unsupported SemanticIR schema_version '{sv}'"
  let prof ← jReqStr j "normalization_profile"
  let tcJ ← j.getObjVal? "toolchain"
  let srcJ ← j.getObjVal? "source"
  let declJ ← j.getObjVal? "declaration"
  let rootN ← jReqStr j "root_node"
  let nodesJ ← (j.getObjVal? "nodes") >>= Json.getArr?
  let bindersJ ← (j.getObjVal? "binders") >>= Json.getArr?

  let mut parsedNodes : Array IRNode := #[]
  for nj in nodesJ do
    let nid ← jReqStr nj "id"
    let nkind ← jReqStr nj "kind"
    let nimp ← jReqStr nj "importance"
    let payloadPairs : Array (String × Json) :=
      match nj.getObjVal? "payload" with
      | .ok (.obj kvs) => kvs.toArray.map (fun ⟨k, v⟩ => (k, v))
      | _ => #[]
    parsedNodes := parsedNodes.push {
      id := nid
      kind := nkind
      children := jStrArr nj "children"
      typeNode := jOptStr nj "type_node"
      headSymbol := jOptStr nj "head_symbol"
      binderIds := jStrArr nj "binder_ids"
      spanIds := jStrArr nj "span_ids"
      importance := nimp
      payload := payloadPairs
    }

  let mut parsedBinders : Array BinderRecord := #[]
  for bj in bindersJ do
    let bid ← jReqStr bj "id"
    let disp ← jReqStr bj "display_name"
    let bkind ← jReqStr bj "binder_kind"
    let tnode ← jReqStr bj "type_node"
    let role ← jReqStr bj "semantic_role"
    parsedBinders := parsedBinders.push {
      id := bid
      displayName := disp
      originalName := jOptStr bj "original_name"
      binderKind := bkind
      typeNode := tnode
      dependencyIds := jStrArr bj "dependency_ids"
      scopeNode := jOptStr bj "scope_node"
      semanticRole := role
      spanIds := jStrArr bj "span_ids"
      implicitnessReason := jOptStr bj "implicitness_reason"
    }

  pure {
    schemaVersion := sv
    normalizationProfile := prof
    toolchain := {
      leanVersion := (jOptStr tcJ "lean_version").getD Gloss.supportedLeanVersion
      mathlibVersion := jOptStr tcJ "mathlib_version"
      projectCommit := (jOptStr tcJ "project_commit").getD "local"
      extractorCommit := (jOptStr tcJ "extractor_commit").getD "local"
    }
    source := {
      repository := jOptStr srcJ "repository"
      commit := jOptStr srcJ "commit"
      file := jOptStr srcJ "file"
      module := ← jReqStr srcJ "module"
      declarationName := ← jReqStr srcJ "declaration_name"
      sourceHash := ← jReqStr srcJ "source_hash"
    }
    declaration := {
      kind := ← jReqStr declJ "kind"
      name := ← jReqStr declJ "name"
      typeNode := ← jReqStr declJ "type_node"
      valueNode := jOptStr declJ "value_node"
      attributes := jStrArr declJ "attributes"
      docstring := jOptStr declJ "docstring"
    }
    rootNode := rootN
    nodes := parsedNodes
    binders := parsedBinders
  }

end IR
end Gloss
