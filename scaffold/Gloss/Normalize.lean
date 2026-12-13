import Lean
import Gloss.Compat
import Gloss.IR

namespace Gloss

open Lean

structure NormalizationPolicy where
  profile : String := "surface_preserving"
  exposeCoercions : Bool := false
  exposeInstanceArguments : Bool := false
  reduceLetBindings : Bool := false
  unfoldNames : Array String := #[]
  deriving Repr, Inhabited

private def hasRuleEvent (events : Array NormEvent) (ruleId : String) (targetId : String) : Bool :=
  events.any (fun ev => ev.ruleId == ruleId && (ev.beforeNodes.contains targetId || ev.afterNodes.contains targetId))

private def upsertPayload (payload : Array (String × Json)) (key : String) (val : Json) : Array (String × Json) :=
  if payload.any (fun (k, _) => k == key) then
    payload.map (fun (k, v) => if k == key then (k, val) else (k, v))
  else
    payload.push (key, val)

/-- Apply `logical_core` rewrites idempotently (`Ne -> Not(Eq)`, `GE -> LE`, `GT -> LT`, `P -> False => Not P`). -/
private def applyLogicalCore (nodes : Array IRNode) (events0 : Array NormEvent) (rewriteNe : Bool) :
    Array IRNode × Array NormEvent :=
  Id.run do
    let nodeMap : Std.HashMap String IRNode :=
      nodes.foldl (fun acc n => acc.insert n.id n) ∅
    let mut outNodes : Array IRNode := Array.mkEmpty nodes.size
    let mut extraNodes : Array IRNode := #[]
    let mut events := events0

    for n in nodes do
      -- 1. `GE.ge(a, b)` -> `LE.le(b, a)`
      if n.kind == "relation" && n.headSymbol == some "GE.ge" && n.children.size == 2 then
        let flipped := #[n.children[1]!, n.children[0]!]
        outNodes := outNodes.push {
          n with
          headSymbol := some "LE.le"
          children := flipped
          payload := upsertPayload n.payload "normalized_from" (Json.str "GE.ge")
        }
        if !hasRuleEvent events "norm.ge_to_le" n.id then
          events := events.push {
            ruleId := "norm.ge_to_le"
            beforeNodes := #[n.id]
            afterNodes := #[n.id]
            justification := "definitional"
          }

      -- 2. `GT.gt(a, b)` -> `LT.lt(b, a)`
      else if n.kind == "relation" && n.headSymbol == some "GT.gt" && n.children.size == 2 then
        let flipped := #[n.children[1]!, n.children[0]!]
        outNodes := outNodes.push {
          n with
          headSymbol := some "LT.lt"
          children := flipped
          payload := upsertPayload n.payload "normalized_from" (Json.str "GT.gt")
        }
        if !hasRuleEvent events "norm.gt_to_lt" n.id then
          events := events.push {
            ruleId := "norm.gt_to_lt"
            beforeNodes := #[n.id]
            afterNodes := #[n.id]
            justification := "definitional"
          }

      -- 3. `Ne(a, b)` -> `not([equality(a, b)])` when `rewriteNe` is active
      else if rewriteNe && n.kind == "relation" && n.headSymbol == some "Ne" && n.children.size == 2 then
        let eqId := n.id ++ "_eq"
        if !nodeMap.contains eqId then
          extraNodes := extraNodes.push {
            id := eqId
            kind := "equality"
            children := n.children
            headSymbol := some "Eq"
            spanIds := n.spanIds
            importance := "critical"
            payload := #[("synthesized_by", Json.str "norm.ne_to_not_eq")]
          }
        outNodes := outNodes.push {
          n with
          kind := "not"
          headSymbol := some "Not"
          children := #[eqId]
          payload := upsertPayload n.payload "normalized_from" (Json.str "Ne")
        }
        if !hasRuleEvent events "norm.ne_to_not_eq" n.id then
          events := events.push {
            ruleId := "norm.ne_to_not_eq"
            beforeNodes := #[n.id]
            afterNodes := #[n.id, eqId]
            justification := "definitional"
          }

      -- 4. `P → False` -> `not([P])`
      else if n.kind == "implication" && n.children.size == 2 then
        let rhsId := n.children[1]!
        let isRhsFalse :=
          match nodeMap.get? rhsId with
          | some rhsNode => rhsNode.kind == "constant" && rhsNode.headSymbol == some "False"
          | none => false
        if isRhsFalse then
          outNodes := outNodes.push {
            n with
            kind := "not"
            headSymbol := some "Not"
            children := #[n.children[0]!]
            payload := upsertPayload n.payload "normalized_from" (Json.str "imp_false")
          }
          if !hasRuleEvent events "norm.imp_false_to_not" n.id then
            events := events.push {
              ruleId := "norm.imp_false_to_not"
              beforeNodes := #[n.id, rhsId]
              afterNodes := #[n.id]
              justification := "definitional"
            }
        else
          outNodes := outNodes.push n
      else
        outNodes := outNodes.push n

    pure (outNodes ++ extraNodes, events)

/-- Annotate benign coercions and groupable binder blocks for `mathematical_standard`. -/
private def applyMathematicalStandard (nodes : Array IRNode) (events0 : Array NormEvent) :
    Array IRNode × Array NormEvent :=
  Id.run do
    let mut outNodes : Array IRNode := Array.mkEmpty nodes.size
    let mut events := events0
    for n in nodes do
      if n.kind == "coercion" then
        let already := n.payload.any (fun (k, _) => k == "coercion_policy")
        let nextPayload := upsertPayload n.payload "coercion_policy" (Json.str "compressible_embedding")
        outNodes := outNodes.push { n with payload := nextPayload }
        if !already && !hasRuleEvent events "norm.tag_compressible_coercion" n.id then
          events := events.push {
            ruleId := "norm.tag_compressible_coercion"
            beforeNodes := #[n.id]
            afterNodes := #[n.id]
            justification := "presentational"
          }
      else
        outNodes := outNodes.push n
    pure (outNodes, events)

/-- Terminating, idempotent 4-profile normalizer over `SemanticIR`. -/
def normalize (ir : SemanticIR) (policy : NormalizationPolicy := {}) : SemanticIR :=
  let prof := policy.profile
  if prof == "surface_preserving" then
    { ir with normalizationProfile := prof }
  else if prof == "backtranslation_strict" then
    let (nodes1, ev1) := applyLogicalCore ir.nodes ir.normalization (rewriteNe := false)
    { ir with normalizationProfile := prof, nodes := nodes1, normalization := ev1 }
  else if prof == "logical_core" then
    let (nodes1, ev1) := applyLogicalCore ir.nodes ir.normalization (rewriteNe := true)
    { ir with normalizationProfile := prof, nodes := nodes1, normalization := ev1 }
  else if prof == "mathematical_standard" then
    let (nodes1, ev1) := applyLogicalCore ir.nodes ir.normalization (rewriteNe := true)
    let (nodes2, ev2) := applyMathematicalStandard nodes1 ev1
    { ir with normalizationProfile := prof, nodes := nodes2, normalization := ev2 }
  else
    { ir with normalizationProfile := prof }

end Gloss
