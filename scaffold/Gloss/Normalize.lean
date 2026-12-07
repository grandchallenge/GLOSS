import Gloss.IR

namespace Gloss

structure NormalizationPolicy where
  profile : String := "surface_preserving"
  exposeCoercions : Bool := false
  exposeInstanceArguments : Bool := false
  reduceLetBindings : Bool := false
  unfoldNames : Array String := #[]
  deriving Repr, Inhabited

/-- Normalization pass over SemanticIR (expanded to 4 idempotent profiles in WP2). -/
def normalize (ir : SemanticIR) (policy : NormalizationPolicy := {}) : SemanticIR :=
  { ir with normalizationProfile := policy.profile }

end Gloss
