import Lean
import Gloss.Compat
import Gloss.IR

namespace Gloss.Rules

open Lean

structure ConstructRule where
  ruleId : String
  version : String := "1.0.0"
  status : String := "approved"
  ruleClass : String := "construct"
  head : String
  nodeKind : Option String := some "application"
  arity : Nat
  canonicalTemplate : String
  spokenTemplate : Option String := none
  mathematicalTemplate : Option String := none
  lossClassification : String := "exact"
  deriving Repr, Inhabited

structure RuleRegistry where
  version : String := "1.0.0"
  rules : Array ConstructRule := #[]
  registryHash : String := "sha256:builtin"
  deriving Repr, Inhabited

def classPriority (cls : String) : Nat :=
  if cls == "construct" then 40
  else if cls == "compression" then 35
  else if cls == "structural" then 30
  else if cls == "pronunciation" then 25
  else if cls == "lexical" then 20
  else 10

/-- Match an approved rule by exact qualified head symbol, node kind, and arity. -/
def matchNode (reg : RuleRegistry) (node : IRNode) : Option ConstructRule :=
  match node.headSymbol with
  | none => none
  | some h =>
    let candidates := reg.rules.filter (fun r =>
      r.status == "approved" &&
      r.head == h &&
      r.arity == node.children.size &&
      (match r.nodeKind with | some k => k == node.kind | none => true))
    let sorted := candidates.qsort (fun a b => classPriority a.ruleClass > classPriority b.ruleClass)
    sorted[0]?

end Gloss.Rules
