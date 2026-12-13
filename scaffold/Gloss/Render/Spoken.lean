import Lean
import Gloss.IR
import Gloss.Render.Canonical

namespace Gloss.Render

open Lean

structure SpeechRecord where
  verbosity : String := "standard"
  plainText : String
  tokens : Array String := #[]
  pauseBoundaries : Array Nat := #[]
  ssml : String := "<speak></speak>"
  deriving Repr, Inhabited

private def escapeXml (s : String) : String :=
  let s1 := String.intercalate "&amp;" (s.splitOn "&")
  let s2 := String.intercalate "&lt;" (s1.splitOn "<")
  String.intercalate "&gt;" (s2.splitOn ">")

def speechRecordToJson (sr : SpeechRecord) : Json :=
  Json.mkObj [
    ("verbosity", Json.str sr.verbosity),
    ("plain_text", Json.str sr.plainText),
    ("pronunciation_tokens", Json.arr (sr.tokens.map Json.str)),
    ("pause_boundaries", Json.arr (sr.pauseBoundaries.map toJson)),
    ("ssml", Json.str sr.ssml)
  ]

/-- Total deterministic offline spoken renderer with disambiguated operations and SSML (`WP3`). -/
def spoken (ir : Gloss.SemanticIR) (verbosity : String := "standard") : Rendering × SpeechRecord :=
  let base := renderWithMode ir "spoken"
  let pauseMs := if verbosity == "compact" then "200ms" else if verbosity == "expanded" || verbosity == "debug" then "400ms" else "300ms"
  let (toks, pauses, ssmlInner) := Id.run do
    let mut allToks : Array String := #[]
    let mut bounds : Array Nat := #[]
    let mut segs : Array String := #[]
    for cl in base.clauses do
      let words := (cl.text.splitOn " ").filter (fun w => !w.isEmpty)
      for w in words do
        allToks := allToks.push w
      bounds := bounds.push allToks.size
      segs := segs.push s!"<s>{escapeXml cl.text}</s><break time=\"{pauseMs}\"/>"
    pure (allToks, bounds, String.intercalate "" segs.toList)
  let sr : SpeechRecord := {
    verbosity := verbosity
    plainText := base.text
    tokens := toks
    pauseBoundaries := pauses
    ssml := s!"<speak version=\"1.0\" xmlns=\"http://www.w3.org/2001/10/synthesis\" xml:lang=\"en-US\">{ssmlInner}</speak>"
  }
  let enriched := { base with speechJson := some (speechRecordToJson sr) }
  (enriched, sr)

end Gloss.Render
