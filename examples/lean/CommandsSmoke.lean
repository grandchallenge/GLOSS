import Gloss

namespace GlossCommandsSmoke

theorem smoke_modus_ponens (P Q : Prop) (hp : P) (hpq : P → Q) : Q := by
  apply hpq
  exact hp

def smoke_double (n : Nat) : Nat := n + n

#gloss smoke_modus_ponens
#gloss! smoke_double
#gloss_trace smoke_modus_ponens

end GlossCommandsSmoke
