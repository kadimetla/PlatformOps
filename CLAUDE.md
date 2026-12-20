---
last_updated: 2026-12-20
owner: platformops-agent maintainers
scope: Claude Code specifically
reviewed_by: unreviewed (reduced to an import 2026-12-20)
---

@AGENTS.md

## Claude Code specifics
`AGENTS.md` above is the single source of project instructions; it is pulled
in by the import line, so edit it there and not here. Add to this section
only what applies to Claude Code and no other tool (permissions, slash
commands, hooks). There is nothing of that kind yet.

*Corrected 2026-12-20:* this file used to hold the design process, the
explanation of Agent Skills, the stack line, a known-bug note, and the
document-writing style. None of that was Claude-specific, so it moved to
`AGENTS.md` ("Design process", "Document-writing style", "Skills catalog",
and the hard rules). The `allowed-tools` bug note is tracked once, in
`AGENTS.md`'s skills catalog. Run `/memory` in a session to confirm that
`AGENTS.md` is loaded.
