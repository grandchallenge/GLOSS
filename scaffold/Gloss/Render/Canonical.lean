import Lean
import Gloss.Compat
import Gloss.Json
import Gloss.IR

namespace Gloss.Render

open Lean

structure Clause where
  id : String
  text : String
  nodeIds : Array String
  kind : String := "formal"
  confidence : Option Float := none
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
  exactCoverage : Float := 1.0
  effectiveCoverage : Float := 1.0
  deriving Repr, Inhabited

structure Rendering where
  schemaVersion : String := Gloss.schemaVersion
  irHash : String := "sha256:local"
  mode : String := "canonical"
  rendererId : String := "lean-deterministic-canonical"
  rendererVersion : String := Gloss.packageVersion
  ruleRegistryHash : String := "sha256:builtin-wp3"
  text : String
  speechJson : Option Json := none
  clauses : Array Clause
  loss : LossReport
  faithfulnessStatus : String := "exact_structural"
  diagnostics : Array Gloss.Diagnostic := #[]
  provenanceJson : Json := Json.mkObj []
  deriving Inhabited

private def lookupPayloadStr (n : IRNode) (key : String) : Option String :=
  match n.payload.find? (fun (k, _) => k == key) with
  | some (_, Json.str s) => some s
  | _ => none

private def lookupPayloadBool (n : IRNode) (key : String) : Bool :=
  match n.payload.find? (fun (k, _) => k == key) with
  | some (_, Json.bool b) => b
  | _ => false

def verbalizeIdent (raw : String) (spoken : Bool := false) : String :=
  let pairs : List (String × String) := [
    ("α", "alpha"), ("β", "beta"), ("γ", "gamma"), ("δ", "delta"),
    ("ε", "epsilon"), ("ζ", "zeta"), ("η", "eta"), ("θ", "theta"),
    ("λ", "lambda"), ("μ", "mu"), ("π", "pi"), ("ρ", "rho"),
    ("σ", "sigma"), ("τ", "tau"), ("φ", "phi"), ("ψ", "psi"), ("ω", "omega"),
    ("ℕ", "Nat"), ("ℤ", "Int")
  ]
  let s1 := pairs.foldl (fun acc (g, w) =>
    if acc == g then w else String.intercalate w (acc.splitOn g)) raw
  if spoken then
    String.intercalate " dot " (s1.splitOn ".")
  else
    s1

private def nodeWeight (imp : String) : Float :=
  if imp == "critical" then 4.0
  else if imp == "material" then 2.0
  else 0.0

private def dedupStrings (xs : Array String) : Array String :=
  Id.run do
    let mut seen : Std.HashSet String := ∅
    let mut out : Array String := #[]
    for x in xs do
      if !seen.contains x then
        seen := seen.insert x
        out := out.push x
    pure out

private partial def collectPrimaryReachable
    (nodeMap : Std.HashMap String IRNode)
    (startIds : Array String) : Std.HashSet String :=
  Id.run do
    let mut visited : Std.HashSet String := ∅
    let mut stack : Array String := startIds
    while !stack.isEmpty do
      let cur := stack.back!
      stack := stack.pop
      if !visited.contains cur then
        if let some n := nodeMap.get? cur then
          visited := visited.insert cur
          for cid in n.children do
            stack := stack.push cid
    pure visited

private def binaryOpTemplate (qname : String) (spoken : Bool) : Option (String × String × String) :=
  match qname with
  | "HAdd.hAdd" | "Add.add" => some ("", " plus ", "")
  | "HSub.hSub" | "Sub.sub" => some ("", " minus ", "")
  | "HMul.hMul" | "Mul.mul" => some ("", if spoken then " multiplied by " else " times ", "")
  | "HDiv.hDiv" | "Div.div" => some ("", " divided by ", "")
  | "HPow.hPow" | "Pow.pow" => some ("", " to the power ", "")
  | "HSMul.hSMul" => some ("", " scalar-acting on ", "")
  | "Function.comp" => some ("the composition of ", " with ", "")
  | "HAppend.hAppend" => some ("", " appended with ", "")
  | "List.cons" => some ("", " prepended to ", "")
  | "Bool.and" => some ("boolean ", " and ", "")
  | "Bool.or" => some ("boolean ", " or ", "")
  | "Min.min" => some ("the minimum of ", " and ", "")
  | "Max.max" => some ("the maximum of ", " and ", "")
  | _ => none

private def unaryOpPrefix (qname : String) (spoken : Bool) : Option String :=
  match qname with
  | "Inv.inv" => some (if spoken then "the multiplicative inverse of " else "the inverse of ")
  | "Neg.neg" => some (if spoken then "the additive inverse of " else "the negation of ")
  | "Nat.succ" => some "the successor of "
  | "Nat.pred" => some "the predecessor of "
  | "Bool.not" => some "boolean not "
  | "List.length" => some "the length of "
  | "List.reverse" => some "the reversal of "
  | "Option.some" => some "some "
  | "Sum.inl" => some "left injection of "
  | "Sum.inr" => some "right injection of "
  | "Decidable.decide" => some "the boolean decision of "
  | "id" => some "the identity function on "
  | _ => none

private def typeclassTemplate (qname : String) (arg : String) : Option String :=
  match qname with
  | "Group" => some s!"{arg} is equipped with a group structure"
  | "CommGroup" => some s!"{arg} is equipped with a commutative group structure"
  | "AddGroup" => some s!"{arg} is equipped with an additive group structure"
  | "AddCommGroup" => some s!"{arg} is equipped with an additive commutative group structure"
  | "Semigroup" => some s!"{arg} is equipped with a semigroup structure"
  | "AddSemigroup" => some s!"{arg} is equipped with an additive semigroup structure"
  | "CommSemigroup" => some s!"{arg} is equipped with a commutative semigroup structure"
  | "Monoid" => some s!"{arg} is equipped with a monoid structure"
  | "AddMonoid" => some s!"{arg} is equipped with an additive monoid structure"
  | "CommMonoid" => some s!"{arg} is equipped with a commutative monoid structure"
  | "AddCommMonoid" => some s!"{arg} is equipped with an additive commutative monoid structure"
  | "MulOneClass" => some s!"{arg} has multiplication with identity element 1"
  | "AddZeroClass" => some s!"{arg} has addition with identity element 0"
  | "Preorder" => some s!"{arg} is preordered"
  | "PartialOrder" => some s!"{arg} is partially ordered"
  | "LinearOrder" => some s!"{arg} is linearly ordered"
  | "Inhabited" => some s!"{arg} is inhabited"
  | "Nonempty" => some s!"{arg} is nonempty"
  | "Subsingleton" => some s!"{arg} has at most one element"
  | "Unique" => some s!"{arg} has a unique element"
  | "Decidable" => some s!"the proposition {arg} is decidable"
  | _ => none

partial def renderNode
    (nodeMap : Std.HashMap String IRNode)
    (spoken : Bool)
    (inProp : Bool)
    (parentKind : Option String)
    (nid : String) : String × Array String × Array LossEntry × Array Diagnostic :=
  match nodeMap.get? nid with
  | none => (s!"[missing node {nid}]", #[], #[], #[])
  | some node =>
    let k := node.kind
    let cs := node.children
    let head := node.headSymbol.getD ""
    if k == "variable" then
      let nm := verbalizeIdent ((lookupPayloadStr node "display_name").getD "v") spoken
      (nm, #[nid], #[], #[])
    else if k == "literal" then
      let val := (lookupPayloadStr node "value").getD "0"
      (val, #[nid], #[], #[])
    else if k == "sort" then
      let fam := (lookupPayloadStr node "sort_family").getD "Type"
      (if fam == "Prop" then (if spoken then "proposition" else "Prop") else "Type", #[nid], #[], #[])
    else if k == "constant" then
      let txt :=
        if head == "True" then (if inProp then "Truth holds" else "True")
        else if head == "False" then (if inProp then "Contradiction holds" else "False")
        else if head == "List.nil" then "the empty list"
        else if head == "Option.none" then "none"
        else verbalizeIdent head spoken
      (txt, #[nid], #[], #[])
    else if k == "opaque_lean_expr" then
      let pretty := (lookupPayloadStr node "pretty").getD (if head.isEmpty then "opaque" else head)
      let rcode := (lookupPayloadStr node "reason_code").getD "opaque_lean_expr"
      Id.run do
        let mut childTxts : Array String := #[]
        let mut childIds : Array String := #[]
        let mut unrends : Array LossEntry := #[{
          nodeId := nid
          reasonCode := rcode
          reason := s!"Opaque Lean expression '{pretty}' quoted verbatim without guessed semantics."
        }]
        let mut diags : Array Diagnostic := #[{
          code := "W310_OPAQUE_NODE_UNRENDERED"
          severity := "warning"
          message := s!"Opaque Lean expression '{pretty}' ({rcode}) quoted verbatim."
          nodeId := some nid
        }]
        for cid in cs do
          let (ct, ci, cu, cd) := renderNode nodeMap spoken false (some k) cid
          childTxts := childTxts.push ct
          childIds := childIds ++ ci
          unrends := unrends ++ cu
          diags := diags ++ cd
        let suffix := if childTxts.isEmpty then "" else s!" on ({String.intercalate ", " childTxts.toList})"
        pure (s!"[opaque Lean expression: {pretty}{suffix}]", childIds, unrends, diags)
    else if k == "forall" && cs.size == 2 then
      let pcls := (lookupPayloadStr node "product_class").getD "universal_quantifier"
      let bname := verbalizeIdent ((lookupPayloadStr node "binder_name").getD "x") spoken
      let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (cTxt, cIds, cU, cD) := renderNode nodeMap spoken (pcls == "universal_quantifier" || pcls == "instance_assumption") (some k) cs[1]!
      let txt :=
        if pcls == "function_type" then s!"({dTxt} to {cTxt})"
        else if pcls == "dependent_function_type" then s!"the dependent product over {bname} of type {dTxt} into {cTxt}"
        else if pcls == "instance_assumption" then s!"given typeclass {dTxt}, {cTxt}"
        else s!"for every {bname} of type {dTxt}, {cTxt}"
      (txt, #[nid] ++ dIds ++ cIds, dU ++ cU, dD ++ cD)
    else if k == "exists" && cs.size == 2 then
      let bname := verbalizeIdent ((lookupPayloadStr node "binder_name").getD "x") spoken
      let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (bTxt, bIds, bU, bD) := renderNode nodeMap spoken true (some k) cs[1]!
      (s!"there exists {bname} of type {dTxt} such that {bTxt}", #[nid] ++ dIds ++ bIds, dU ++ bU, dD ++ bD)
    else if k == "implication" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken true (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken true (some k) cs[1]!
      let base := s!"if {lTxt}, then {rTxt}"
      let wrapped := if parentKind == some "not" || parentKind == some "and" || parentKind == some "or" then s!"({base})" else base
      (wrapped, #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "iff" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken true (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken true (some k) cs[1]!
      (s!"({lTxt} if and only if {rTxt})", #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if (k == "and" || k == "or") && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken true (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken true (some k) cs[1]!
      let txt :=
        if k == "and" then
          if parentKind == some "or" then s!"both {lTxt} and {rTxt}" else s!"{lTxt} and {rTxt}"
        else
          if parentKind == some "and" then s!"either {lTxt} or {rTxt}" else s!"{lTxt} or {rTxt}"
      (txt, #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "not" && cs.size == 1 then
      let (cTxt, cIds, cU, cD) := renderNode nodeMap spoken true (some k) cs[0]!
      (s!"it is not the case that ({cTxt})", #[nid] ++ cIds, cU, cD)
    else if k == "equality" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken false (some k) cs[1]!
      (s!"{lTxt} equals {rTxt}", #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "membership" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken false (some k) cs[1]!
      (s!"{lTxt} belongs to {rTxt}", #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "subset" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken false (some k) cs[1]!
      let w := if lookupPayloadBool node "strict" then "a strict subset" else "a subset"
      (s!"{lTxt} is {w} of {rTxt}", #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "relation" && cs.size == 2 then
      let (lTxt, lIds, lU, lD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (rTxt, rIds, rU, rD) := renderNode nodeMap spoken false (some k) cs[1]!
      let phrase :=
        if head == "Ne" then s!"{lTxt} is not equal to {rTxt}"
        else if head == "LE.le" then s!"{lTxt} is less than or equal to {rTxt}"
        else if head == "LT.lt" then s!"{lTxt} is strictly less than {rTxt}"
        else if head == "GE.ge" then s!"{lTxt} is greater than or equal to {rTxt}"
        else if head == "GT.gt" then s!"{lTxt} is strictly greater than {rTxt}"
        else if head == "Dvd.dvd" then s!"{lTxt} divides {rTxt}"
        else s!"the relation {verbalizeIdent head spoken} holds from {lTxt} to {rTxt}"
      (phrase, #[nid] ++ lIds ++ rIds, lU ++ rU, lD ++ rD)
    else if k == "coercion" && cs.size >= 1 then
      let (vTxt, vIds, vU, vD) := renderNode nodeMap spoken false (some k) cs[0]!
      let tgt := verbalizeIdent ((lookupPayloadStr node "target_type").getD "target type") spoken
      (s!"({vTxt} coerced to {tgt})", #[nid] ++ vIds, vU, vD)
    else if k == "lambda" && cs.size == 2 then
      let bname := verbalizeIdent ((lookupPayloadStr node "binder_name").getD "x") spoken
      let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (bTxt, bIds, bU, bD) := renderNode nodeMap spoken false (some k) cs[1]!
      (s!"the function mapping {bname} of type {dTxt} to {bTxt}", #[nid] ++ dIds ++ bIds, dU ++ bU, dD ++ bD)
    else if k == "let" && cs.size == 3 then
      let bname := verbalizeIdent ((lookupPayloadStr node "binder_name").getD "y") spoken
      let (tTxt, tIds, tU, tD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (vTxt, vIds, vU, vD) := renderNode nodeMap spoken false (some k) cs[1]!
      let (bTxt, bIds, bU, bD) := renderNode nodeMap spoken inProp (some k) cs[2]!
      (s!"(let {bname} of type {tTxt} be {vTxt} in {bTxt})", #[nid] ++ tIds ++ vIds ++ bIds, tU ++ vU ++ bU, tD ++ vD ++ bD)
    else if k == "tuple" && cs.size == 2 then
      let (aTxt, aIds, aU, aD) := renderNode nodeMap spoken false (some k) cs[0]!
      let (bTxt, bIds, bU, bD) := renderNode nodeMap spoken false (some k) cs[1]!
      (s!"the ordered pair ({aTxt}, {bTxt})", #[nid] ++ aIds ++ bIds, aU ++ bU, aD ++ bD)
    else if k == "projection" && cs.size == 1 then
      let (tTxt, tIds, tU, tD) := renderNode nodeMap spoken false (some k) cs[0]!
      let fld := (lookupPayloadStr node "field").getD "0"
      (s!"the projection {fld} of {tTxt}", #[nid] ++ tIds, tU, tD)
    else
      -- Applications, constructors, matches, annotations
      if lookupPayloadBool node "higher_order" && cs.size >= 1 then
        let (fnTxt, fnIds, fnU, fnD) := renderNode nodeMap spoken false (some k) cs[0]!
        Id.run do
          let mut aTxts : Array String := #[]
          let mut aIds : Array String := #[nid] ++ fnIds
          let mut aU := fnU
          let mut aD := fnD
          for i in [1:cs.size] do
            let (t, ids, u, d) := renderNode nodeMap spoken false (some k) cs[i]!
            aTxts := aTxts.push t
            aIds := aIds ++ ids
            aU := aU ++ u
            aD := aD ++ d
          let joined := String.intercalate ", " aTxts.toList
          let verb := if inProp then "holds of" else (if spoken then "applied to" else "of")
          pure (s!"{fnTxt} {verb} {joined}", aIds, aU, aD)
      else if cs.size == 2 && (binaryOpTemplate head spoken).isSome then
        let (pre, mid, post) := (binaryOpTemplate head spoken).getD ("", " ", "")
        let (aTxt, aIds, aU, aD) := renderNode nodeMap spoken false (some k) cs[0]!
        let (bTxt, bIds, bU, bD) := renderNode nodeMap spoken false (some k) cs[1]!
        let raw := s!"{pre}{aTxt}{mid}{bTxt}{post}"
        let txt := if parentKind == some "application" || parentKind == some "constructor" then s!"({raw})" else raw
        (txt, #[nid] ++ aIds ++ bIds, aU ++ bU, aD ++ bD)
      else if cs.size == 1 && (unaryOpPrefix head spoken).isSome then
        let pre := (unaryOpPrefix head spoken).getD ""
        let (aTxt, aIds, aU, aD) := renderNode nodeMap spoken false (some k) cs[0]!
        (s!"{pre}{aTxt}", #[nid] ++ aIds, aU, aD)
      else
        Id.run do
          let mut aTxts : Array String := #[]
          let mut aIds : Array String := #[nid]
          let mut aU : Array LossEntry := #[]
          let mut aD : Array Diagnostic := #[]
          for cid in cs do
            let (t, ids, u, d) := renderNode nodeMap spoken false (some k) cid
            aTxts := aTxts.push t
            aIds := aIds ++ ids
            aU := aU ++ u
            aD := aD ++ d
          let hDisp := verbalizeIdent (if head.isEmpty then k else head) spoken
          if aTxts.isEmpty then
            pure (hDisp, aIds, aU, aD)
          else if inProp then
            pure (s!"{hDisp} holds for {String.intercalate ", " aTxts.toList}", aIds, aU, aD)
          else
            pure (s!"{hDisp} applied to ({String.intercalate ", " aTxts.toList})", aIds, aU, aD)

/-- Total deterministic Controlled-English renderer over `SemanticIR` (`WP3`). -/
def renderWithMode (ir : Gloss.SemanticIR) (mode : String := "canonical") : Rendering :=
  Id.run do
    let spoken := mode == "spoken"
    let nodeMap : Std.HashMap String IRNode :=
      ir.nodes.foldl (fun acc n => acc.insert n.id n) ∅
    let mut clauses : Array Clause := #[]
    let mut unrenderedAcc : Array LossEntry := #[]
    let mut diagAcc : Array Diagnostic := #[]

    let declKind := ir.declaration.kind
    let mut curId := ir.declaration.typeNode

    if declKind == "definition" && ir.declaration.valueNode.isSome then
      let valId := ir.declaration.valueNode.getD curId
      let (tyTxt, tyIds, tyU, tyD) := renderNode nodeMap spoken false none curId
      let (vTxt, vIds, vU, vD) := renderNode nodeMap spoken false none valId
      unrenderedAcc := unrenderedAcc ++ tyU ++ vU
      diagAcc := diagAcc ++ tyD ++ vD
      let shortName := verbalizeIdent ((ir.declaration.name.splitOn ".").getLastD ir.declaration.name) spoken
      clauses := clauses.push {
        id := "c1"
        text := s!"Define {shortName} of signature {tyTxt} as {vTxt}."
        nodeIds := dedupStrings (tyIds ++ vIds)
        kind := "formal"
      }
    else
      -- Unwind outer declaration telescope into setup, typeclasses, variables, hypotheses, conclusion
      let mut looping := true
      while looping do
        match nodeMap.get? curId with
        | none => looping := false
        | some node =>
          if node.kind == "forall" && node.children.size == 2 then
            let pcls := (lookupPayloadStr node "product_class").getD ""
            if pcls == "function_type" || pcls == "dependent_function_type" then
              looping := false
            else
              let role := (lookupPayloadStr node "semantic_role").getD "term_variable"
              let bname := verbalizeIdent ((lookupPayloadStr node "binder_name").getD "x") spoken
              let domId := node.children[0]!
              if role == "type_parameter" then
                let (_, dIds, dU, dD) := renderNode nodeMap spoken false none domId
                unrenderedAcc := unrenderedAcc ++ dU
                diagAcc := diagAcc ++ dD
                clauses := clauses.push {
                  id := s!"c{clauses.size + 1}"
                  text := s!"Let {bname} be a type."
                  nodeIds := dedupStrings (#[curId] ++ dIds)
                }
              else if pcls == "instance_assumption" then
                let (pTxt, pIds, pU, pD) : String × Array String × Array LossEntry × Array Diagnostic :=
                  match nodeMap.get? domId with
                  | some dNode =>
                    let h := dNode.headSymbol.getD ""
                    if dNode.children.size == 1 then
                      let (aTxt, aIds, aU, aD) := renderNode nodeMap spoken false none dNode.children[0]!
                      match typeclassTemplate h aTxt with
                      | some p => (p, #[domId] ++ aIds, aU, aD)
                      | none =>
                        let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false none domId
                        (s!"the typeclass constraint {dTxt} holds", dIds, dU, dD)
                    else
                      let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false none domId
                      (s!"the typeclass constraint {dTxt} holds", dIds, dU, dD)
                  | none => ("an instance holds", #[], #[], #[])
                unrenderedAcc := unrenderedAcc ++ pU
                diagAcc := diagAcc ++ pD
                clauses := clauses.push {
                  id := s!"c{clauses.size + 1}"
                  text := s!"Assume that {pTxt}."
                  nodeIds := dedupStrings (#[curId] ++ pIds)
                }
              else if role == "hypothesis" then
                let (hTxt, hIds, hU, hD) := renderNode nodeMap spoken true none domId
                unrenderedAcc := unrenderedAcc ++ hU
                diagAcc := diagAcc ++ hD
                clauses := clauses.push {
                  id := s!"c{clauses.size + 1}"
                  text := s!"Assume that {hTxt}."
                  nodeIds := dedupStrings (#[curId] ++ hIds)
                }
              else
                let (dTxt, dIds, dU, dD) := renderNode nodeMap spoken false none domId
                unrenderedAcc := unrenderedAcc ++ dU
                diagAcc := diagAcc ++ dD
                clauses := clauses.push {
                  id := s!"c{clauses.size + 1}"
                  text := s!"Let {bname} be of type {dTxt}."
                  nodeIds := dedupStrings (#[curId] ++ dIds)
                }
              curId := node.children[1]!
          else if node.kind == "implication" && node.children.size == 2 then
            let (hTxt, hIds, hU, hD) := renderNode nodeMap spoken true none node.children[0]!
            unrenderedAcc := unrenderedAcc ++ hU
            diagAcc := diagAcc ++ hD
            clauses := clauses.push {
              id := s!"c{clauses.size + 1}"
              text := s!"Assume that {hTxt}."
              nodeIds := dedupStrings (#[curId] ++ hIds)
            }
            curId := node.children[1]!
          else
            looping := false

      let (gTxt, gIds, gU, gD) := renderNode nodeMap spoken true none curId
      unrenderedAcc := unrenderedAcc ++ gU
      diagAcc := diagAcc ++ gD
      let pre := if clauses.isEmpty then "" else "Then "
      clauses := clauses.push {
        id := s!"c{clauses.size + 1}"
        text := s!"{pre}{gTxt}."
        nodeIds := dedupStrings gIds
      }

    -- Compute node-level loss report & exact/effective coverage
    let mut roots : Array String := #[ir.rootNode, ir.declaration.typeNode]
    if let some vid := ir.declaration.valueNode then
      roots := roots.push vid
    let primarySet := collectPrimaryReachable nodeMap roots

    let mut unrendSet : Std.HashSet String := ∅
    for u in unrenderedAcc do
      unrendSet := unrendSet.insert u.nodeId

    let mut rawCovered : Std.HashSet String := ∅
    for cl in clauses do
      if cl.kind == "formal" then
        for nid in cl.nodeIds do
          if !unrendSet.contains nid then
            rawCovered := rawCovered.insert nid

    let mut coveredArr : Array String := #[]
    let mut elidedArr : Array LossEntry := #[]
    let mut finalUnrendered := unrenderedAcc
    let mut totalW : Float := 0.0
    let mut covW : Float := 0.0

    for n in ir.nodes do
      if n.kind == "opaque_lean_expr" && !unrendSet.contains n.id then
        unrendSet := unrendSet.insert n.id
        finalUnrendered := finalUnrendered.push {
          nodeId := n.id
          reasonCode := "opaque_lean_expr"
          reason := "Opaque Lean expression quoted verbatim."
        }
      if !primarySet.contains n.id then
        if !rawCovered.contains n.id && !unrendSet.contains n.id then
          elidedArr := elidedArr.push {
            nodeId := n.id
            reasonCode := "inferred_implicit_type"
            reason := "Uniquely recoverable implicit type parameter inferred by Lean unification."
          }
      else
        let w := nodeWeight n.importance
        totalW := totalW + w
        if rawCovered.contains n.id && !unrendSet.contains n.id then
          coveredArr := coveredArr.push n.id
          covW := covW + w
        else if !unrendSet.contains n.id && w > 0.0 then
          unrendSet := unrendSet.insert n.id
          finalUnrendered := finalUnrendered.push {
            nodeId := n.id
            reasonCode := "unaligned_material_node"
            reason := s!"Material node {n.id} ({n.kind}) was not aligned."
          }

    let exactCov := if totalW == 0.0 then 1.0 else covW / totalW
    let status := if finalUnrendered.isEmpty then "exact_structural" else "partial"
    let fullText := String.intercalate " " (clauses.toList.map (fun c => c.text))
    let irDigest := "sha256:" ++ Compat.fnv1a64Hex (IR.toCanonicalJsonString ir)

    pure {
      schemaVersion := Gloss.schemaVersion
      irHash := irDigest
      mode := mode
      rendererId := s!"lean-deterministic-{mode}"
      rendererVersion := Gloss.packageVersion
      ruleRegistryHash := "sha256:builtin-wp3"
      text := fullText
      clauses := clauses
      loss := {
        covered := coveredArr
        compressed := #[]
        elided := elidedArr
        unrendered := finalUnrendered
        exactCoverage := exactCov
        effectiveCoverage := exactCov
      }
      faithfulnessStatus := status
      diagnostics := diagAcc
      provenanceJson := Json.mkObj [
        ("declaration", Json.str ir.declaration.name),
        ("module", Json.str ir.source.module),
        ("lean_version", Json.str ir.toolchain.leanVersion)
      ]
    }

def canonical (ir : Gloss.SemanticIR) : Rendering :=
  renderWithMode ir "canonical"

private def lossEntryToJson (e : LossEntry) : Json :=
  Json.mkObj [
    ("node_id", Json.str e.nodeId),
    ("reason_code", Json.str e.reasonCode),
    ("reason", Json.str e.reason),
    ("rule_id", match e.ruleId with | some r => Json.str r | none => Json.null)
  ]

private def clauseToJson (c : Clause) : Json :=
  Json.mkObj [
    ("id", Json.str c.id),
    ("text", Json.str c.text),
    ("node_ids", Json.arr (c.nodeIds.map Json.str)),
    ("kind", Json.str c.kind),
    ("confidence", match c.confidence with | some f => toJson f | none => Json.null)
  ]

def renderingToJson (r : Rendering) : Json :=
  Gloss.Json.canonicalizeJson <| Json.mkObj [
    ("schema_version", Json.str r.schemaVersion),
    ("ir_hash", Json.str r.irHash),
    ("mode", Json.str r.mode),
    ("renderer", Json.mkObj [
      ("id", Json.str r.rendererId),
      ("version", Json.str r.rendererVersion),
      ("model", Json.null),
      ("rule_registry_hash", Json.str r.ruleRegistryHash)
    ]),
    ("text", Json.str r.text),
    ("speech", r.speechJson.getD Json.null),
    ("clauses", Json.arr (r.clauses.map clauseToJson)),
    ("loss", Json.mkObj [
      ("covered", Json.arr (r.loss.covered.map Json.str)),
      ("compressed", Json.arr (r.loss.compressed.map lossEntryToJson)),
      ("elided", Json.arr (r.loss.elided.map lossEntryToJson)),
      ("unrendered", Json.arr (r.loss.unrendered.map lossEntryToJson)),
      ("exact_coverage", Lean.toJson r.loss.exactCoverage),
      ("effective_coverage", Lean.toJson r.loss.effectiveCoverage)
    ]),
    ("faithfulness_status", Json.str r.faithfulnessStatus),
    ("disagreements", Json.arr #[]),
    ("warnings", Json.arr (r.diagnostics.map IR.diagnosticToJson)),
    ("provenance", r.provenanceJson)
  ]

def toCanonicalJsonString (r : Rendering) : String :=
  Gloss.Json.renderCanonical (renderingToJson r)

end Gloss.Render
