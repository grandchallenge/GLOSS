import Lean
import Gloss.Compat

namespace Gloss.Json

/-- Deterministic lexicographically sorted JSON serialization helper. -/
partial def canonicalizeJson (j : Lean.Json) : Lean.Json :=
  match j with
  | .arr elems => .arr (elems.map canonicalizeJson)
  | .obj kvs =>
    let entries := kvs.toArray.map (fun ⟨k, v⟩ => (k, canonicalizeJson v))
    let sorted := entries.qsort (fun a b => a.1 < b.1)
    Lean.Json.mkObj sorted.toList
  | other => other

def renderCanonical (j : Lean.Json) : String :=
  (canonicalizeJson j).compress

end Gloss.Json
