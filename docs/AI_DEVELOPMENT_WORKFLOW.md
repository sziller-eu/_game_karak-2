# AI-assisted development workflow

[AGENTS.md](../AGENTS.md) defines the instructions for all assistants and [GOVERNANCE.md](../GOVERNANCE.md) defines authority and the designated roles. This page describes how the workflow operates, following the [development methodology](../DEVELOPMENT_METHODOLOGY.adoc).

## Keep the four levels separate

| Level | Location | Responsibility |
|---|---|---|
| Workstation | System, Python, Node, IDE and assistant installations, outside the project | Workstation operator |
| User and authentication | User-level assistant settings, SSH/GitHub identity, interactive login | Account owner |
| Project | Committed policies, requirements, code, tests and configuration examples | Governed repository workflow |
| Secrets and deployment | Untracked operator-controlled environment and secret storage | Authorized operator only |

Do not put accounts, credentials or machine-specific settings into shared project files. A connector or user-level tool that can write does not grant project authority. The project Claude settings request the standard permission mode and add no allow rules; review your own local permissions. Do not use a bypass-permissions mode.

## Typical work cycle

1. The owner selects the issue and outcome. The ARCHITECT reads the persistent context, reconciles conflicting evidence, proposes a scoped increment and states which decisions are needed.
2. The owner authorizes the increment, role and stopping point. The IMPLEMENTER inspects branch and worktree before modifying anything, then implements and verifies only that.
3. The IMPLEMENTER returns an evidence report. The ARCHITECT reviews it critically, separating reported results from direct observations, and recommends acceptance or corrections.
4. The owner reviews the diff and authorizes commit and push. A PR into `development` is opened; the owner or a delegated maintainer reviews and merges. Issue closure is explicit; release work is authorized separately.
5. Update the issue and current-state documents and stop at the agreed boundary.

One person may hold several human roles. Do not add a needless second approval or treat two accounts as independent review.

The ARCHITECT usually has no access to the local worktree. Give it the evidence report and the published revision or diff, and do not assume it saw uncommitted files.

## New session initialization

Open the repository root. Read the assistant and governance entry points. Establish the revision, branch, worktrees and uncommitted changes. Find the task in its issue and the persistent documents. Read only the technical paths the work needs, unless the task is a deliberate wider review. Explain missing access or conflicting context before changing anything.

## Evidence report

- Issue and objective; role and authorized stopping condition.
- Baseline SHA, branch, worktree and index state, final SHA if committed.
- Scope implemented, paths changed, decisions, excluded work.
- Exact verification commands, environment, results with counts and failures, checks not run and why.
- Diff review and security and compatibility impact.
- Documentation, open decisions, blockers and recommended next step.
- Clear labels for verified facts, reported facts, inference and unknowns.

An assistant summary is not the authoritative record: the issue, accepted decision, source, tests and documented evidence must be enough for someone else to continue.

## Tool setup and safety

Claude Code uses the thin [CLAUDE.md](../CLAUDE.md) adapter and [shared settings](../.claude/settings.json); other assistants start with `AGENTS.md`. Keep personal overrides out of Git and check which instructions are actually loaded. Never embed credentials or grant blanket permission during setup. No AI tool may log sensitive data or mine local secrets. See [SECURITY.md](../SECURITY.md).
