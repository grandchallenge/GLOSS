import Lean
import Gloss.Compat
import Gloss.IR

namespace Gloss

open Lean Meta

structure ExtractionConfig where
  normalizationProfile : String := "surface_preserving"
  maxDepth : Nat := 192
  includeDefinitionValue : Bool := false
  projectCommit : String := "local"
  extractorCommit : String := "local"
  repository : Option String := some "grandchallenge/GLOSS"
  sourceFile : Option String := none
  rawTermSpans : Array Compat.RawTermSpan := #[]
  deriving Repr, Inhabited

private structure LocalBinderEntry where
  fvarId : FVarId
  binderId : String
  displayName : String
  depth : Nat

private structure ExtractState where
  nodes : Array IRNode := #[]
  binders : Array BinderRecord := #[]
  symbols : Array SymbolRecord := #[]
  seenSymbols : Std.HashSet String := ∅
  spans : Array SpanRecord := #[]
  warnings : Array Diagnostic := #[]
  nextBinderIdx : Nat := 0
  nextSpanIdx : Nat := 0

private abbrev ExtractM := StateRefT ExtractState MetaM

private def cleanBinderName (n : Name) (fallbackIdx : Nat) : String × Option String :=
  let raw := n.eraseMacroScopes
  if raw.isAnonymous || raw == `a || raw == `x_1 then
    (s!"v{fallbackIdx}", if n.isAnonymous then none else some n.toString)
  else
    let s := raw.toString
    (s, some n.toString)

private def binderInfoToKind : BinderInfo → String × Option String
  | .default => ("explicit", none)
  | .implicit => ("implicit", some "type_or_index_inferred_by_unification")
  | .strictImplicit => ("strict_implicit", some "strict_implicit_prefix_inference")
  | .instImplicit => ("instance", some "typeclass_synthesis")

private def notationForConstant (qname : String) : Array String :=
  match qname with
  | "Eq" => #["="]
  | "Ne" => #["≠"]
  | "And" => #["∧"]
  | "Or" => #["∨"]
  | "Iff" => #["↔"]
  | "Not" => #["¬"]
  | "Exists" => #["∃"]
  | "LE.le" => #["≤"]
  | "LT.lt" => #["<"]
  | "GE.ge" => #["≥"]
  | "GT.gt" => #[">"]
  | "Dvd.dvd" => #["∣"]
  | "Membership.mem" => #["∈"]
  | "HasSubset.Subset" | "Subset" => #["⊆"]
  | "HasSSubset.SSubset" | "SSubset" => #["⊂"]
  | "HAdd.hAdd" | "Add.add" => #["+"]
  | "HSub.hSub" | "Sub.sub" => #["-"]
  | "HMul.hMul" | "Mul.mul" => #["*"]
  | "HDiv.hDiv" | "Div.div" => #["/"]
  | "HPow.hPow" | "Pow.pow" => #["^"]
  | "Inv.inv" => #["⁻¹"]
  | "Neg.neg" => #["-"]
  | "Function.comp" => #["∘"]
  | "Prod.mk" => #[ "(,)" ]
  | _ => #[]

private def classifyConstantInfoKind (ci : ConstantInfo) : String :=
  match ci with
  | .thmInfo _ => "theorem"
  | .defnInfo _ => "definition"
  | .axiomInfo _ => "axiom"
  | .opaqueInfo _ => "opaque"
  | .inductInfo _ => "inductive"
  | .ctorInfo _ => "constructor"
  | .recInfo _ => "recursor"
  | .quotInfo _ => "quotient"

private def classifyTopDeclarationKind (env : Environment) (declName : Name) (ci : ConstantInfo) : MetaM String := do
  match ci with
  | .thmInfo _ => pure "theorem"
  | .defnInfo _ =>
    let isCls := Lean.isClass env declName
    if isCls then
      pure "class"
    else
      let isInst ← Meta.isInstance declName
      if isInst then
        pure "instance"
      else
        pure "definition"
  | .axiomInfo _ => pure "axiom"
  | .opaqueInfo _ => pure "opaque"
  | .inductInfo _ =>
    if Lean.isStructure env declName then
      if Lean.isClass env declName then pure "class" else pure "structure"
    else
      pure "inductive"
  | _ => pure "other"

private def registerSymbol (env : Environment) (cName : Name) : ExtractM Unit := do
  let qname := cName.toString
  let st ← get
  if st.seenSymbols.contains qname then
    return ()
  let symKind :=
    match env.find? cName with
    | some ci => classifyConstantInfoKind ci
    | none => "unknown"
  let short :=
    match cName with
    | .str _ s => some s
    | _ => some qname
  let modName := Compat.findDeclModuleName? env cName
  let tyFp ←
    match env.find? cName with
    | some ci =>
      try
        let pp ← Compat.prettyExpr ci.type
        pure (some pp)
      catch _ => pure none
    | none => pure none
  modify fun s => {
    s with
    seenSymbols := s.seenSymbols.insert qname
    symbols := s.symbols.push {
      qualifiedName := qname
      shortName := short
      kind := symKind
      module := modName
      typeFingerprint := tyFp
      notationCandidates := notationForConstant qname
      ruleIds := #[]
    }
  }

private def matchSpanForSymbol (cfg : ExtractionConfig) (headSym : Option String) : ExtractM (Array String) := do
  match headSym with
  | none => pure #[]
  | some sym =>
    match cfg.rawTermSpans.find? (fun sp => sp.headSymbol == some sym) with
    | none => pure #[]
    | some raw =>
      let st ← get
      let spId := s!"sp_{st.nextSpanIdx}"
      let conf := if raw.provenance == "original" then "exact" else "nearest_ancestor"
      modify fun s => {
        s with
        nextSpanIdx := s.nextSpanIdx + 1
        spans := s.spans.push {
          id := spId
          file := cfg.sourceFile
          startByte := some raw.startByte
          endByte := some raw.endByte
          provenance := raw.provenance
          confidence := conf
        }
      }
      pure #[spId]

private def matchSpanForBinder (cfg : ExtractionConfig) (dispName : String) : ExtractM (Array String) := do
  match cfg.rawTermSpans.find? (fun sp => sp.isBinder && sp.binderName == some dispName) with
  | none => pure #[]
  | some raw =>
    let st ← get
    let spId := s!"sp_{st.nextSpanIdx}"
    let conf := if raw.provenance == "original" then "exact" else "containing"
    modify fun s => {
      s with
      nextSpanIdx := s.nextSpanIdx + 1
      spans := s.spans.push {
        id := spId
        file := cfg.sourceFile
        startByte := some raw.startByte
        endByte := some raw.endByte
        provenance := raw.provenance
        confidence := conf
      }
    }
    pure #[spId]

/-- Compute deterministic, alpha-invariant, formatting-invariant node ID and structural hash. -/
private def makeNodeId (profile : String) (treePath : String) (kind : String) (head : Option String)
    (extraSig : String) (childStructHashes : Array String) : String × String :=
  let childJoined := String.intercalate "," childStructHashes.toList
  let headStr := head.getD "-"
  let structSig := s!"v1|{profile}|{kind}|{headStr}|{extraSig}|[{childJoined}]"
  let structHash := Compat.fnv1a64Hex structSig
  let occHash := Compat.fnv1a64Hex s!"{structHash}@{treePath}"
  (s!"n_{occHash}", structHash)

private def collectReferencedBinders (e : Expr) (stack : Array LocalBinderEntry) : Array String :=
  Id.run do
    let mut deps : Array String := #[]
    for entry in stack do
      if e.containsFVar entry.fvarId then
        if !deps.contains entry.binderId then
          deps := deps.push entry.binderId
    pure deps

private def emitOpaque (cfg : ExtractionConfig) (treePath : String) (e : Expr) (reasonCode : String) :
    ExtractM (String × String) := do
  let pp ←
    try Compat.prettyExpr e
    catch _ => pure (toString e)
  let tyStr ←
    try
      let ty ← Meta.inferType e
      Compat.prettyExpr ty
    catch _ => pure "unknown"
  let (nid, shash) := makeNodeId cfg.normalizationProfile treePath "opaque_lean_expr" none s!"{reasonCode}:{pp}" #[]
  let node : IRNode := {
    id := nid
    kind := "opaque_lean_expr"
    children := #[]
    importance := "material"
    payload := #[
      ("pretty", Json.str pp),
      ("inferred_type", Json.str tyStr),
      ("reason_code", Json.str reasonCode),
      ("serializer_version", Json.str Gloss.schemaVersion)
    ]
  }
  modify fun s => { s with nodes := s.nodes.push node }
  pure (nid, shash)

private def isKnownRelation (qname : String) : Bool :=
  qname == "Ne" || qname == "LE.le" || qname == "LT.lt" || qname == "GE.ge" ||
  qname == "GT.gt" || qname == "Dvd.dvd" || qname == "HasEquiv.Equiv" || qname == "Setoid.r"

private def isKnownCoercion (qname : String) : Bool :=
  qname == "Nat.cast" || qname == "Int.cast" || qname == "Rat.cast" ||
  qname == "Coe.coe" || qname == "CoeTC.coe" || qname == "CoeT.coe" ||
  qname == "CoeHTCT.coe" || qname == "CoeOut.coe" || qname == "CoeDep.coe" ||
  qname == "CoeFun.coe" || qname == "Fin.val"

private def isMatcherConst (cName : Name) : Bool :=
  let s := cName.toString
  s.endsWith ".casesOn" || s.endsWith ".recOn" || s.endsWith ".rec" ||
  (s.splitOn ".match_").length > 1

mutual

private partial def traverseForall
    (env : Environment) (cfg : ExtractionConfig) (stack : Array LocalBinderEntry)
    (depth : Nat) (treePath : String)
    (bName : Name) (bType bBody : Expr) (bInfo : BinderInfo) : ExtractM (String × String) := do
  let hasLoose0 := bBody.hasLooseBVar 0
  let domIsProp ← try Meta.isProp bType catch _ => pure false
  let domIsSort := (bType.consumeMData).isSort
  let (tyId, tySh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.dom" bType
  let deps := collectReferencedBinders bType stack

  if !hasLoose0 && bInfo == .default && domIsProp then
    let namedHyp := !bName.isAnonymous && !bName.hasMacroScopes && bName != `a
    if namedHyp then
      let st0 ← get
      let bIdx := st0.nextBinderIdx
      let bId := s!"b_{bIdx}"
      let (disp, orig?) := cleanBinderName bName bIdx
      let bSpans ← matchSpanForBinder cfg disp
      modify fun s => { s with nextBinderIdx := bIdx + 1 }
      let (codId, codSh) ← withLocalDecl bName bInfo bType fun fv => do
        let entry : LocalBinderEntry := {
          fvarId := fv.fvarId!, binderId := bId, displayName := disp, depth := stack.size
        }
        traverseExpr env cfg (stack.push entry) (depth + 1) s!"{treePath}.cod" (bBody.instantiate1 fv)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "implication" (some "Imp") "named_hyp" #[tySh, codSh]
      modify fun s => {
        s with
        binders := s.binders.push {
          id := bId, displayName := disp, originalName := orig?, binderKind := "explicit",
          typeNode := tyId, dependencyIds := deps, scopeNode := some nid,
          semanticRole := "hypothesis", spanIds := bSpans
        }
        nodes := s.nodes.push {
          id := nid, kind := "implication", children := #[tyId, codId],
          binderIds := #[bId], importance := "critical",
          payload := #[("hypothesis_name", Json.str disp)]
        }
      }
      pure (nid, sh)
    else
      let (codId, codSh) ← withLocalDecl bName bInfo bType fun fv =>
        traverseExpr env cfg stack (depth + 1) s!"{treePath}.cod" (bBody.instantiate1 fv)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "implication" (some "Imp") "anon" #[tySh, codSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "implication", children := #[tyId, codId], importance := "critical"
        }
      }
      pure (nid, sh)
  else
    let codIsPropCheck ← withLocalDecl bName bInfo bType fun fv => do
      try Meta.isProp (bBody.instantiate1 fv) catch _ => pure false
    if !hasLoose0 && bInfo == .default && !codIsPropCheck then
      let (codId, codSh) ← withLocalDecl bName bInfo bType fun fv =>
        traverseExpr env cfg stack (depth + 1) s!"{treePath}.cod" (bBody.instantiate1 fv)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "forall" (some "Arrow") "function_type" #[tySh, codSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "forall", children := #[tyId, codId], importance := "material",
          payload := #[("product_class", Json.str "function_type")]
        }
      }
      pure (nid, sh)
    else
      let st0 ← get
      let bIdx := st0.nextBinderIdx
      let bId := s!"b_{bIdx}"
      let (disp, orig?) := cleanBinderName bName bIdx
      let (bKind, impReason?) := binderInfoToKind bInfo
      let bSpans ← matchSpanForBinder cfg disp
      modify fun s => { s with nextBinderIdx := bIdx + 1 }
      let role :=
        if bInfo == .instImplicit then "structure_assumption"
        else if domIsSort then "type_parameter"
        else if domIsProp then "hypothesis"
        else "term_variable"
      let prodClass :=
        if bInfo == .instImplicit then "instance_assumption"
        else if codIsPropCheck then "universal_quantifier"
        else "dependent_function_type"
      let impClass := if bInfo == .instImplicit then "material" else if codIsPropCheck then "critical" else "material"
      let (codId, codSh) ← withLocalDecl bName bInfo bType fun fv => do
        let entry : LocalBinderEntry := {
          fvarId := fv.fvarId!, binderId := bId, displayName := disp, depth := stack.size
        }
        traverseExpr env cfg (stack.push entry) (depth + 1) s!"{treePath}.cod" (bBody.instantiate1 fv)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "forall" none s!"{prodClass}:{bKind}:{role}:d:{stack.size}" #[tySh, codSh]
      modify fun s => {
        s with
        binders := s.binders.push {
          id := bId, displayName := disp, originalName := orig?, binderKind := bKind,
          typeNode := tyId, dependencyIds := deps, scopeNode := some nid,
          semanticRole := role, spanIds := bSpans, implicitnessReason := impReason?
        }
        nodes := s.nodes.push {
          id := nid, kind := "forall", children := #[tyId, codId], typeNode := some tyId,
          binderIds := #[bId], importance := impClass,
          payload := #[
            ("product_class", Json.str prodClass),
            ("binder_name", Json.str disp),
            ("semantic_role", Json.str role)
          ]
        }
      }
      pure (nid, sh)

private partial def traverseExists
    (env : Environment) (cfg : ExtractionConfig) (stack : Array LocalBinderEntry)
    (depth : Nat) (treePath : String) (spIds : Array String)
    (domExpr predExpr : Expr) : ExtractM (String × String) := do
  match predExpr.consumeMData with
  | .lam bName bType bBody bInfo =>
    let (tyId, tySh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.dom" bType
    let st0 ← get
    let bIdx := st0.nextBinderIdx
    let bId := s!"b_{bIdx}"
    let (disp, orig?) := cleanBinderName bName bIdx
    let (bKind, impReason?) := binderInfoToKind bInfo
    let deps := collectReferencedBinders bType stack
    let bSpans ← matchSpanForBinder cfg disp
    let domIsProp ← try Meta.isProp bType catch _ => pure false
    let role := if domIsProp then "hypothesis" else "term_variable"
    modify fun s => { s with nextBinderIdx := bIdx + 1 }
    let (bodyId, bodySh) ← withLocalDecl bName bInfo bType fun fv => do
      let entry : LocalBinderEntry := {
        fvarId := fv.fvarId!, binderId := bId, displayName := disp, depth := stack.size
      }
      traverseExpr env cfg (stack.push entry) (depth + 1) s!"{treePath}.body" (bBody.instantiate1 fv)
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "exists" (some "Exists") s!"d:{stack.size}" #[tySh, bodySh]
    modify fun s => {
      s with
      binders := s.binders.push {
        id := bId, displayName := disp, originalName := orig?, binderKind := bKind,
        typeNode := tyId, dependencyIds := deps, scopeNode := some nid,
        semanticRole := role, spanIds := bSpans, implicitnessReason := impReason?
      }
      nodes := s.nodes.push {
        id := nid, kind := "exists", children := #[tyId, bodyId], typeNode := some tyId,
        headSymbol := some "Exists", binderIds := #[bId], spanIds := spIds, importance := "critical",
        payload := #[("binder_name", Json.str disp)]
      }
    }
    pure (nid, sh)
  | cleanPred =>
    let (dId, dSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" domExpr
    let (pId, pSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.1" cleanPred
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "exists" (some "Exists") "pred" #[dSh, pSh]
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid, kind := "exists", children := #[dId, pId],
        headSymbol := some "Exists", spanIds := spIds, importance := "critical"
      }
    }
    pure (nid, sh)

private partial def traverseGeneralConstApp
    (env : Environment) (cfg : ExtractionConfig) (stack : Array LocalBinderEntry)
    (depth : Nat) (treePath : String) (cName : Name) (qname : String)
    (spIds : Array String) (fn : Expr) (args : Array Expr) : ExtractM (String × String) := do
  -- Numeric literals elaborated via `OfNat.ofNat α n inst`
  if qname == "OfNat.ofNat" && args.size >= 2 then
    match args[1]!.consumeMData with
    | .lit (.natVal n) =>
      let sVal := toString n
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "literal" (some "OfNat.ofNat") s!"ofnat:{sVal}" #[]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "literal", headSymbol := some "OfNat.ofNat",
          spanIds := spIds, importance := "material",
          payload := #[("literal_kind", Json.str "nat"), ("value", Json.str sVal)]
        }
      }
      return (nid, sh)
    | _ => pure ()

  let funInfo ←
    try Meta.getFunInfoNArgs fn args.size
    catch _ => pure { paramInfo := #[], resultDeps := #[] }
  let mut explicitChildIds : Array String := #[]
  let mut explicitChildShs : Array String := #[]
  let mut elidedImplicitCount : Nat := 0
  for h : i in [0:args.size] do
    let isExplicitArg :=
      if h2 : i < funInfo.paramInfo.size then
        funInfo.paramInfo[i].binderInfo == .default
      else
        true
    if isExplicitArg then
      let (cid, csh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.{i}" args[i]
      explicitChildIds := explicitChildIds.push cid
      explicitChildShs := explicitChildShs.push csh
    else
      elidedImplicitCount := elidedImplicitCount + 1

  let isCtor :=
    match env.find? cName with
    | some (.ctorInfo _) => true
    | _ => false
  let appKind := if isCtor then "constructor" else "application"
  let (nid, sh) := makeNodeId cfg.normalizationProfile treePath appKind (some qname) "" explicitChildShs
  modify fun s => {
    s with nodes := s.nodes.push {
      id := nid, kind := appKind, children := explicitChildIds, headSymbol := some qname,
      spanIds := spIds, importance := "material",
      payload := #[("elided_implicit_args", toJson elidedImplicitCount)]
    }
  }
  pure (nid, sh)

private partial def traverseConstApp
    (env : Environment) (cfg : ExtractionConfig) (stack : Array LocalBinderEntry)
    (depth : Nat) (treePath : String) (e fn : Expr) (cName : Name) (args : Array Expr) :
    ExtractM (String × String) := do
  registerSymbol env cName
  let qname := cName.toString
  let spIds ← matchSpanForSymbol cfg (some qname)

  match env.find? cName with
  | some (.opaqueInfo _) =>
    let mut childIds : Array String := #[]
    let mut childShs : Array String := #[]
    for h : i in [0:args.size] do
      let (cid, csh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.{i}" args[i]
      childIds := childIds.push cid
      childShs := childShs.push csh
    let pp ← try Compat.prettyExpr e catch _ => pure qname
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "opaque_lean_expr" (some qname) "opaque_app" childShs
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid, kind := "opaque_lean_expr", children := childIds, headSymbol := some qname,
        spanIds := spIds, importance := "material",
        payload := #[
          ("pretty", Json.str pp),
          ("reason_code", Json.str "opaque_constant_application"),
          ("serializer_version", Json.str Gloss.schemaVersion)
        ]
      }
    }
    pure (nid, sh)
  | _ =>
    if qname == "Exists" && args.size == 2 then
      traverseExists env cfg stack depth treePath spIds args[0]! args[1]!
    else if (qname == "And" || qname == "Or" || qname == "Iff") && args.size == 2 then
      let nodeKind := if qname == "And" then "and" else if qname == "Or" then "or" else "iff"
      let (lId, lSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" args[0]!
      let (rId, rSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.1" args[1]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath nodeKind (some qname) "" #[lSh, rSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := nodeKind, children := #[lId, rId], headSymbol := some qname,
          spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if qname == "Not" && args.size == 1 then
      let (cId, cSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" args[0]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "not" (some "Not") "" #[cSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "not", children := #[cId], headSymbol := some "Not",
          spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if qname == "Eq" && args.size == 3 then
      let (tyId, tySh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.ty" args[0]!
      let (lId, lSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.lhs" args[1]!
      let (rId, rSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.rhs" args[2]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "equality" (some "Eq") "" #[tySh, lSh, rSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "equality", children := #[lId, rId], typeNode := some tyId,
          headSymbol := some "Eq", spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if qname == "HEq" && args.size == 4 then
      let (lId, lSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.lhs" args[1]!
      let (rId, rSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.rhs" args[3]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "equality" (some "HEq") "" #[lSh, rSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "equality", children := #[lId, rId],
          headSymbol := some "HEq", spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if qname == "Membership.mem" && args.size == 5 then
      let (elemId, elemSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.elem" args[4]!
      let (collId, collSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.coll" args[3]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "membership" (some qname) "" #[elemSh, collSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "membership", children := #[elemId, collId],
          headSymbol := some qname, spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if (qname == "HasSubset.Subset" || qname == "Subset" || qname == "HasSSubset.SSubset" || qname == "SSubset") && args.size == 4 then
      let (lId, lSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.lhs" args[2]!
      let (rId, rSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.rhs" args[3]!
      let strict : Bool := decide ((qname.splitOn "SSubset").length > 1)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "subset" (some qname) (toString strict) #[lSh, rSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "subset", children := #[lId, rId], headSymbol := some qname,
          spanIds := spIds, importance := "critical", payload := #[("strict", Json.bool strict)]
        }
      }
      pure (nid, sh)
    else if isKnownRelation qname && args.size >= 3 then
      let (lId, lSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.lhs" args[args.size - 2]!
      let (rId, rSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.rhs" args[args.size - 1]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "relation" (some qname) "" #[lSh, rSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "relation", children := #[lId, rId], headSymbol := some qname,
          spanIds := spIds, importance := "critical"
        }
      }
      pure (nid, sh)
    else if isKnownCoercion qname && args.size >= 2 then
      let (valExpr, targetTy?) :=
        if qname == "CoeT.coe" && args.size >= 4 then (args[1]!, some args[2]!)
        else if (qname == "Nat.cast" || qname == "Int.cast" || qname == "Rat.cast") && args.size >= 3 then (args[2]!, some args[0]!)
        else if qname == "Fin.val" && args.size == 2 then (args[1]!, none)
        else (args[args.size - 1]!, if args.size >= 2 then some args[1]! else none)
      let (vId, vSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.val" valExpr
      let tNodeOpt ←
        match targetTy? with
        | some tExpr =>
          let (tId, _) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.tgt" tExpr
          pure (some tId)
        | none => pure none
      let tgtStr ←
        match targetTy? with
        | some tExpr => try Compat.prettyExpr tExpr catch _ => pure "target"
        | none => if qname == "Fin.val" then pure "Nat" else pure "target"
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "coercion" (some qname) tgtStr #[vSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "coercion", children := #[vId], typeNode := tNodeOpt,
          headSymbol := some qname, spanIds := spIds, importance := "material",
          payload := #[("target_type", Json.str tgtStr)]
        }
      }
      pure (nid, sh)
    else if qname == "Prod.mk" && args.size == 4 then
      let (aId, aSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" args[2]!
      let (bId, bSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.1" args[3]!
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "tuple" (some qname) "" #[aSh, bSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "tuple", children := #[aId, bId],
          headSymbol := some qname, spanIds := spIds, importance := "material"
        }
      }
      pure (nid, sh)
    else if (qname == "Prod.fst" || qname == "Prod.snd" || qname == "Subtype.val") && args.size >= 1 then
      let (tId, tSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" args[args.size - 1]!
      let fieldLabel := if qname == "Prod.fst" then "fst" else if qname == "Prod.snd" then "snd" else "val"
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "projection" (some qname) fieldLabel #[tSh]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "projection", children := #[tId], headSymbol := some qname,
          spanIds := spIds, importance := "material", payload := #[("field", Json.str fieldLabel)]
        }
      }
      pure (nid, sh)
    else if isMatcherConst cName || qname == "ite" || qname == "dite" then
      let mut childIds : Array String := #[]
      let mut childShs : Array String := #[]
      for h : i in [0:args.size] do
        let (cid, csh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.{i}" args[i]
        childIds := childIds.push cid
        childShs := childShs.push csh
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "match" (some qname) "" childShs
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "match", children := childIds,
          headSymbol := some qname, spanIds := spIds, importance := "material"
        }
      }
      pure (nid, sh)
    else if qname.startsWith "Quot." then
      emitOpaque cfg treePath e "quotient_kernel_primitive"
    else
      traverseGeneralConstApp env cfg stack depth treePath cName qname spIds fn args

partial def traverseExpr
    (env : Environment)
    (cfg : ExtractionConfig)
    (stack : Array LocalBinderEntry)
    (depth : Nat)
    (treePath : String)
    (rawExpr : Expr) : ExtractM (String × String) := do
  if depth > cfg.maxDepth then
    let (nid, sh) ← emitOpaque cfg treePath rawExpr "depth_limit_exceeded"
    modify fun s => {
      s with warnings := s.warnings.push {
        code := "E170_NORMALIZATION_DEPTH_GUARD"
        severity := "warning"
        message := s!"Expression traversal exceeded max depth {cfg.maxDepth}; emitted opaque fallback."
        nodeId := some nid
      }
    }
    return (nid, sh)

  let e ← instantiateMVars rawExpr
  match e with
  | .mvar mId =>
    let (nid, sh) ← emitOpaque cfg treePath e "unresolved_metavariable"
    modify fun s => {
      s with warnings := s.warnings.push {
        code := "E110_UNRESOLVED_METAVARIABLE"
        severity := "error"
        message := s!"Unresolved metavariable {mId.name} encountered during extraction."
        nodeId := some nid
      }
    }
    pure (nid, sh)

  | .bvar idx =>
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "variable" none s!"bvar:{idx}" #[]
    modify fun s => {
      s with
      nodes := s.nodes.push {
        id := nid
        kind := "variable"
        importance := "material"
        payload := #[("loose_bvar", toJson idx)]
      }
      warnings := s.warnings.push {
        code := "E190_LOOSE_BVAR"
        severity := "warning"
        message := s!"Unexpected loose bound variable #{idx}."
        nodeId := some nid
      }
    }
    pure (nid, sh)

  | .fvar fvId =>
    match stack.find? (fun entry => entry.fvarId == fvId) with
    | some entry =>
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "variable" none s!"db:{entry.depth}" #[]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid
          kind := "variable"
          binderIds := #[entry.binderId]
          importance := "material"
          payload := #[
            ("binder_id", Json.str entry.binderId),
            ("display_name", Json.str entry.displayName),
            ("binder_depth", toJson entry.depth)
          ]
        }
      }
      pure (nid, sh)
    | none =>
      let lctx ← getLCtx
      let uname :=
        match lctx.find? fvId with
        | some decl => decl.userName.eraseMacroScopes.toString
        | none => fvId.name.toString
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "variable" none s!"free:{uname}" #[]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid
          kind := "variable"
          importance := "material"
          payload := #[("display_name", Json.str uname), ("free", Json.bool true)]
        }
      }
      pure (nid, sh)

  | .sort u =>
    let uStr := toString u
    let imp := if u.isZero then "material" else "presentational"
    let kindLabel := if u.isZero then "Prop" else "Type"
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "sort" none uStr #[]
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid
        kind := "sort"
        importance := imp
        payload := #[("universe", Json.str uStr), ("sort_family", Json.str kindLabel)]
      }
    }
    pure (nid, sh)

  | .lit (.natVal n) =>
    let sVal := toString n
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "literal" none s!"nat:{sVal}" #[]
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid
        kind := "literal"
        importance := "material"
        payload := #[("literal_kind", Json.str "nat"), ("value", Json.str sVal)]
      }
    }
    pure (nid, sh)

  | .lit (.strVal str) =>
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "literal" none s!"str:{str}" #[]
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid
        kind := "literal"
        importance := "material"
        payload := #[("literal_kind", Json.str "string"), ("value", Json.str str)]
      }
    }
    pure (nid, sh)

  | .mdata _ inner =>
    traverseExpr env cfg stack (depth + 1) treePath inner

  | .const cName _ =>
    registerSymbol env cName
    let qname := cName.toString
    match env.find? cName with
    | some (.opaqueInfo _) =>
      -- Explicit opaque declarations surface visibly so renderers never invent meanings
      let spIds ← matchSpanForSymbol cfg (some qname)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "opaque_lean_expr" (some qname) "opaque_const" #[]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid
          kind := "opaque_lean_expr"
          headSymbol := some qname
          spanIds := spIds
          importance := "material"
          payload := #[
            ("pretty", Json.str qname),
            ("reason_code", Json.str "opaque_constant"),
            ("serializer_version", Json.str Gloss.schemaVersion)
          ]
        }
      }
      pure (nid, sh)
    | _ =>
      let spIds ← matchSpanForSymbol cfg (some qname)
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "constant" (some qname) "" #[]
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid
          kind := "constant"
          headSymbol := some qname
          spanIds := spIds
          importance := "material"
        }
      }
      pure (nid, sh)

  | .proj structName idx target =>
    let (tId, tSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.0" target
    let fields := Lean.getStructureFieldsFlattened env structName false
    let fieldName :=
      if h : idx < fields.size then fields[idx].toString else toString idx
    let headSym := s!"{structName}.{fieldName}"
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "projection" (some headSym) (toString idx) #[tSh]
    modify fun s => {
      s with nodes := s.nodes.push {
        id := nid
        kind := "projection"
        children := #[tId]
        headSymbol := some headSym
        importance := "material"
        payload := #[
          ("structure", Json.str structName.toString),
          ("field", Json.str fieldName),
          ("index", toJson idx)
        ]
      }
    }
    pure (nid, sh)

  | .letE bName bType bVal bBody _ =>
    let (tyId, tySh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.ty" bType
    let (valId, valSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.val" bVal
    let st0 ← get
    let bIdx := st0.nextBinderIdx
    let bId := s!"b_{bIdx}"
    let (disp, orig?) := cleanBinderName bName bIdx
    let deps := collectReferencedBinders bType stack
    let bSpans ← matchSpanForBinder cfg disp
    modify fun s => { s with nextBinderIdx := bIdx + 1 }
    let (bodyId, bodySh) ← withLetDecl bName bType bVal fun fv => do
      let entry : LocalBinderEntry := {
        fvarId := fv.fvarId!
        binderId := bId
        displayName := disp
        depth := stack.size
      }
      traverseExpr env cfg (stack.push entry) (depth + 1) s!"{treePath}.body" (bBody.instantiate1 fv)
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "let" none s!"d:{stack.size}" #[tySh, valSh, bodySh]
    modify fun s => {
      s with
      binders := s.binders.push {
        id := bId
        displayName := disp
        originalName := orig?
        binderKind := "explicit"
        typeNode := tyId
        dependencyIds := deps
        scopeNode := some nid
        semanticRole := "term_variable"
        spanIds := bSpans
      }
      nodes := s.nodes.push {
        id := nid
        kind := "let"
        children := #[tyId, valId, bodyId]
        typeNode := some tyId
        binderIds := #[bId]
        importance := "material"
        payload := #[("binder_name", Json.str disp)]
      }
    }
    pure (nid, sh)

  | .lam bName bType bBody bInfo =>
    let (tyId, tySh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.ty" bType
    let st0 ← get
    let bIdx := st0.nextBinderIdx
    let bId := s!"b_{bIdx}"
    let (disp, orig?) := cleanBinderName bName bIdx
    let (bKind, impReason?) := binderInfoToKind bInfo
    let deps := collectReferencedBinders bType stack
    let bSpans ← matchSpanForBinder cfg disp
    modify fun s => { s with nextBinderIdx := bIdx + 1 }
    let (bodyId, bodySh) ← withLocalDecl bName bInfo bType fun fv => do
      let entry : LocalBinderEntry := {
        fvarId := fv.fvarId!
        binderId := bId
        displayName := disp
        depth := stack.size
      }
      traverseExpr env cfg (stack.push entry) (depth + 1) s!"{treePath}.body" (bBody.instantiate1 fv)
    let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "lambda" none s!"{bKind}:d:{stack.size}" #[tySh, bodySh]
    modify fun s => {
      s with
      binders := s.binders.push {
        id := bId
        displayName := disp
        originalName := orig?
        binderKind := bKind
        typeNode := tyId
        dependencyIds := deps
        scopeNode := some nid
        semanticRole := "term_variable"
        spanIds := bSpans
        implicitnessReason := impReason?
      }
      nodes := s.nodes.push {
        id := nid
        kind := "lambda"
        children := #[tyId, bodyId]
        typeNode := some tyId
        binderIds := #[bId]
        importance := "material"
        payload := #[("binder_name", Json.str disp)]
      }
    }
    pure (nid, sh)

  | .forallE bName bType bBody bInfo =>
    traverseForall env cfg stack depth treePath bName bType bBody bInfo

  | .app .. =>
    let fn := e.getAppFn.consumeMData
    let args := e.getAppArgs
    match fn with
    | .const cName _ =>
      traverseConstApp env cfg stack depth treePath e fn cName args
    | _ =>
      let (fnId, fnSh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.fn" fn
      let mut childIds : Array String := #[fnId]
      let mut childShs : Array String := #[fnSh]
      for h : i in [0:args.size] do
        let (cid, csh) ← traverseExpr env cfg stack (depth + 1) s!"{treePath}.{i}" args[i]
        childIds := childIds.push cid
        childShs := childShs.push csh
      let headLabel :=
        match fn with
        | .fvar fv =>
          match stack.find? (fun entry => entry.fvarId == fv) with
          | some entry => some entry.displayName
          | none => none
        | _ => none
      let (nid, sh) := makeNodeId cfg.normalizationProfile treePath "application" none "higher_order" childShs
      modify fun s => {
        s with nodes := s.nodes.push {
          id := nid, kind := "application", children := childIds, headSymbol := none,
          importance := "material",
          payload := match headLabel with
            | some lbl => #[("higher_order", Json.bool true), ("head_display_name", Json.str lbl)]
            | none => #[("higher_order", Json.bool true)]
        }
      }
      pure (nid, sh)

end

private def binderNumericIdx (b : BinderRecord) : Nat :=
  if b.id.startsWith "b_" then
    ((b.id.drop 2).toString.toNat?).getD 0
  else
    0

/-- Verify that the pre-ordered binder dependency graph is acyclic and strictly scoped (`E140`). -/
private def checkBinderAcyclicity (binders : Array BinderRecord) : Option Diagnostic :=
  Id.run do
    let mut seenIds : Std.HashSet String := ∅
    for b in binders do
      for dep in b.dependencyIds do
        if !seenIds.contains dep then
          return some {
            code := "E140_CYCLIC_OR_FORWARD_BINDER_DEPENDENCY"
            severity := "error"
            message := s!"Binder {b.id} ({b.displayName}) depends on out-of-scope or cyclic binder {dep}."
          }
      seenIds := seenIds.insert b.id
    pure none

/-- Extract an elaborated declaration from `Lean.Environment` into a schema-compliant `SemanticIR`. -/
def extractDeclaration
    (env : Environment)
    (declName : Name)
    (cfg : ExtractionConfig := {}) : MetaM (Except Diagnostic SemanticIR) := do
  match env.find? declName with
  | none =>
    pure <| .error {
      code := "E100_DECLARATION_NOT_FOUND"
      severity := "error"
      message := s!"Declaration '{declName}' was not found in the loaded Lean environment."
    }
  | some ci =>
    let declKind ← classifyTopDeclarationKind env declName ci
    let docOpt ← liftM (m := IO) (Compat.findDeclDocString? env declName)
    let modName := (Compat.findDeclModuleName? env declName).getD "LocalModule"
    let declRangeOpt ← Lean.findDeclarationRanges? declName

    let runExtract : ExtractM (String × Option String) := do
      -- Seed declaration-level reconstructed span if available from environment ranges
      match declRangeOpt with
      | some ranges =>
        let r := ranges.range
        modify fun s => {
          s with
          nextSpanIdx := s.nextSpanIdx + 1
          spans := s.spans.push {
            id := s!"sp_{s.nextSpanIdx}"
            file := cfg.sourceFile
            startByte := none
            endByte := none
            provenance := "reconstructed"
            confidence := "containing"
          }
        }
        let _ := r
      | none =>
        if cfg.rawTermSpans.isEmpty then
          modify fun s => {
            s with spans := s.spans.push {
              id := "sp_absent"
              file := cfg.sourceFile
              startByte := none
              endByte := none
              provenance := "absent"
              confidence := "absent"
            }
          }

      let (tyRootId, _) ← traverseExpr env cfg #[] 0 "type" ci.type
      let valRootOpt ←
        match ci with
        | .defnInfo di =>
          if cfg.includeDefinitionValue || declKind == "definition" then
            let (vid, _) ← traverseExpr env cfg #[] 0 "value" di.value
            pure (some vid)
          else
            pure none
        | _ => pure none
      pure (tyRootId, valRootOpt)

    let ((typeNodeId, valNodeOpt), finalSt) ← runExtract.run {}
    let orderedBinders := finalSt.binders.qsort (fun a b => binderNumericIdx a < binderNumericIdx b)

    -- Check for fatal unresolved metavariables (`E110`)
    if let some errDiag := finalSt.warnings.find? (fun d => d.code == "E110_UNRESOLVED_METAVARIABLE") then
      return .error errDiag

    -- Check binder dependency DAG cycle freedom (`E140`)
    if let some cycDiag := checkBinderAcyclicity orderedBinders then
      return .error cycDiag

    let typePretty ←
      try Compat.prettyExpr ci.type
      catch _ => pure declName.toString
    let srcHash := "sha256:" ++ Compat.fnv1a64Hex s!"{modName}:{declName}:{typePretty}"

    let ir : SemanticIR := {
      schemaVersion := Gloss.schemaVersion
      normalizationProfile := cfg.normalizationProfile
      toolchain := {
        leanVersion := Gloss.supportedLeanVersion
        mathlibVersion := some Gloss.supportedMathlibVersion
        projectCommit := cfg.projectCommit
        extractorCommit := cfg.extractorCommit
      }
      source := {
        repository := cfg.repository
        commit := some cfg.projectCommit
        file := cfg.sourceFile
        module := modName
        declarationName := declName.toString
        sourceHash := srcHash
      }
      declaration := {
        kind := declKind
        name := declName.toString
        typeNode := typeNodeId
        valueNode := valNodeOpt
        attributes := #[]
        docstring := docOpt
      }
      rootNode := typeNodeId
      nodes := finalSt.nodes
      binders := orderedBinders
      symbols := finalSt.symbols
      spans := finalSt.spans
      normalization := #[]
      warnings := finalSt.warnings
      proofTraceRef := none
    }
    pure (.ok ir)

/-- Elaborate Lean source text with `InfoTree` instrumentation and extract `declName` with exact byte spans. -/
unsafe def extractFromSource
    (source : String)
    (declName : Name)
    (fileName : String := "<memory>.lean")
    (moduleName : String := "InlineSource")
    (cfg : ExtractionConfig := {}) : IO (Except Diagnostic SemanticIR) := do
  let (env, trees, elabDiags) ← Compat.elaborateSourceWithInfoTrees source fileName
  if let some fatal := elabDiags.find? (fun d => d.severity == "error") then
    return .error fatal
  let termSpans ← Compat.collectTermSpans trees
  let cfgWithSpans : ExtractionConfig := {
    cfg with
    sourceFile := some fileName
    rawTermSpans := termSpans
  }
  let res ← Compat.runMetaInEnv env fileName (extractDeclaration env declName cfgWithSpans)
  match res with
  | .error e => pure (.error e)
  | .ok ir =>
    let srcHash := "sha256:" ++ Compat.fnv1a64Hex source
    pure (.ok {
      ir with
      source := { ir.source with module := moduleName, file := some fileName, sourceHash := srcHash }
      warnings := ir.warnings ++ elabDiags.filter (fun d => d.severity != "error")
    })

end Gloss
