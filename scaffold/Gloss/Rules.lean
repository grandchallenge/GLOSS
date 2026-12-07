import Lean
import Gloss.Compat
import Gloss.IR

namespace Gloss.Rules

structure ConstructRule where
  ruleId : String
  version : String
  status : String
  ruleClass : String
  head : Lean.Name
  slots : Array String := #[]
  canonicalTemplate : String
  spokenTemplate : Option String := none
  mathematicalTemplate : Option String := none
  lossClassification : String := "exact"
  deriving Repr, Inhabited

structure RuleRegistry where
  version : String := "1.0.0"
  rules : Array ConstructRule := #[]
  registryHash : String := "sha256:empty"
  deriving Repr, Inhabited

end Gloss.Rules
