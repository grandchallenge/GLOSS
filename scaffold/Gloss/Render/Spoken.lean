import Gloss.IR
import Gloss.Render.Canonical

namespace Gloss.Render

structure SpeechRecord where
  verbosity : String := "standard"
  plainText : String
  tokens : Array String := #[]
  pauseBoundaries : Array Nat := #[]
  ssml : Option String := none
  deriving Repr, Inhabited

/-- Fail closed until WP3 implements disambiguated offline spoken rendering. -/
def spoken (ir : Gloss.SemanticIR) (verbosity : String := "standard") : Rendering × SpeechRecord :=
  let base : Rendering := {
    mode := "spoken"
    text := "[unsupported spoken rendering for " ++ ir.declarationName.toString ++ "]"
    clauses := #[]
    loss := { unrendered := ir.nodes.map (fun n => n.id) }
    diagnostics := #[{
      code := "E301_UNIMPLEMENTED_SPOKEN_RENDERER"
      message := "Spoken rendering is not implemented; execute WP3."
      severity := "error"
    }]
  }
  let speech : SpeechRecord := {
    verbosity := verbosity
    plainText := base.text
  }
  (base, speech)

end Gloss.Render
