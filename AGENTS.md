# Agent instructions

**Engineering architecture and reliability:** Adopt [GCL-ENGINEERING-001 v1.0.0](https://github.com/grandchallenge/gcl-standards/blob/2a3cfed9419ba9b74eeaaee70b9db8c3f47f3c9b/standards/GCL-ENGINEERING-001.md), pinned at protected `gcl-standards` commit `2a3cfed9419ba9b74eeaaee70b9db8c3f47f3c9b`. Engineering agents own architecture, necessity, integration, tests, deploy/readback and retirement; reuse GitHub and existing components before inventing infrastructure. Do not duplicate workflow authority or mistake CI/merge for live completion. Preserve this repository's superior, reserved, and domain-specific policies. Cross-repository adoption requires explicit readback, never assumption.

GLOSS is a provider repository and has no mathematical promotion authority.
Under `GCL-AGENT-STAFFING-001` version `1.0.0`, one Codex system may implement,
staff distinct non-reserved logical audit passes, merge through satisfied
protected controls, and read back the result. Authoring-system Adversary and
Referee passes are `non_authoring_read_only`. Automation may not write directly
to protected branches or infer claim promotion from CI or integration.

## Bounded-turn continuity

Apply [GCL-AGENT-CONTINUITY-001@1.0.0](https://github.com/grandchallenge/INTELLECT/blob/99b645f08888220e7d5f72186c79e94a99a983c9/governance/agent_execution/GCL-AGENT-CONTINUITY-001.md). Bind exact heads, durably checkpoint substantive results, recover interruptions, and continue until completion or a named genuine boundary. Preserve Lean as formal authority, package provenance, governed rule promotion, and the separation of generated English from proof certification. Local adoption: `.gcl/agent-continuity.json`.
