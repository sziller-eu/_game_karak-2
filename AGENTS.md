# Karak 2 — Instructions for all assistants

These instructions apply to every assistant or automation acting in this repository, regardless of provider. The human Project and Technical Owner is Sziller (`@sziller`).

## Start here, every fresh session

1. Confirm this is `sziller-eu/_game_karak-2`, not Karak 1. Inspect the current branch, HEAD, status, worktrees, relevant remote refs and existing drafts without destroying or modifying them. Do not assume the checkout matches a previous conversation.
2. Read [GOVERNANCE.md](GOVERNANCE.md), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [docs/index.adoc](docs/index.adoc). Use the [development methodology](DEVELOPMENT_METHODOLOGY.adoc) and the [AI workflow](docs/AI_DEVELOPMENT_WORKFLOW.md).
3. Identify the assigned role, issue, objective, required evidence and authorized stopping point. Read the relevant technical docs, source and tests; for continuation start with [as-built](docs/70-state/as-built.adoc) and [continuation](docs/70-state/continuation.adoc). Do not repeat an entire audit without a material reason.
4. If the assignment, authority, branch, requirements or accepted decision is unclear, stop at a read-only report and ask the owner. Do not infer permission from a tool's access.

## Role and authority

The owner's standing designation is ChatGPT as **ARCHITECT** and the local, repository-aware coding assistant as **IMPLEMENTER**. A designation is not an assignment: a role is active only when the owner assigns it for a task, and the owner may reassign it. Without an explicit assignment, investigate only.

- **ARCHITECT:** supervised planning, requirement and issue preparation, architectural assessment, read-only repository inspection and evidence review. No application implementation or local test execution in this role. Governance, issue or PR edits only with an explicit assignment.
- **IMPLEMENTER:** investigate, propose, implement and test the approved work in a local issue branch; update relevant docs and prepare evidence. Do not invent features or silently resolve deferred product or architecture decisions.
- An instruction to investigate is not permission to implement. Implementation authorization is not permission to commit, push, merge, deploy, publish, grant access or use credentials. Each needs explicit authority (it may be granted together with the task).
- No assistant is an independent maintainer or release authority. Never assert that a test passed, an issue was accepted or a deployment occurred without evidence.

## Implementation discipline

- Reuse the existing architecture and contracts; trace the actual call paths and relevant tests first. Make the smallest coherent change and keep the diff issue-scoped. Do not build ahead of the approved stage.
- Protect unrelated local files and changes. Do not reset, rebase shared history, force push, clean the worktree destructively, delete branches, resolve conflicting work by discarding it or commit untracked material indiscriminately.
- No incidental dependency, formatting, refactoring, media, schema, game-rule or infrastructure changes. Scope expansion, authentication or authorization, public exposure, deployment topology, persistence, architectural changes and gameplay semantics require explicit owner approval before implementation.

## Architectural contracts

The authoritative descriptions are [runtime foundation](docs/runtime-foundation.adoc), [session and lifecycle API](docs/session-api.adoc) and [project foundation](docs/foundation.adoc). Do not change these without approval:

- Keep the layers apart: application infrastructure knows nothing of the runtime or engines, the runtime is pure Python and reaches gameplay only through `karak2.engine`, and these import rules stay enforced by tests.
- The server is authoritative. Every state change goes through the runtime's one mutation boundary with its lifecycle, revision and authority checks. No gameplay rule or authorization decision moves to the client, and Hotseat and Multiplayer share one code path.
- A client keeps the latest *received* revision distinct from the *applied* one.
- Application authentication, participant authentication and player authority stay independent. `KARAK2_APP_AUTH` has no default and never falls back to open access.
- One worker; runtime state is process-local. No application object is built at import time.
- Keep the package environment-agnostic: no hard-coded real hosts, domains, paths, credentials or mount prefixes. No development secrets or default credentials. No CDN or other external runtime resource.
- Only `KARAK2_` configuration names are interpreted. Do not reuse Karak 1 names, headers or storage keys.

## Karak 1 cross-project reference

The Project Owner authorizes all assistants to inspect Karak 1 (`sziller-eu/_game_karak-1`) read-only whenever it is relevant to Karak 2 work (direction of 2026-12-26). No further permission is needed for that reading.

- **Look first.** Before proposing the architecture of a development increment, investigate whether Karak 1 has an applicable implementation, architectural pattern or UX solution, and record what was found as the [methodology](DEVELOPMENT_METHODOLOGY.adoc) lists, including when nothing applies. It is the primary technical reference for the [long-term product objectives](docs/10-product/goals.adoc).
- **Adapt, do not inherit.** Implement analogous solutions where appropriate, within the approved task scope and to Karak 2's requirements and architectural contracts. Do not copy its code, assets or configuration, and do not take over its rules, defects or limitations; see the [recorded findings](docs/karak1-reference-findings.adoc).
- **Ask** the Project Owner when adapting requires a significant gameplay, architectural or UX decision.
- **Read only.** Do not modify Karak 1: no edits, commits, branch or worktree changes, issues or comments, and no change to its Git references (no `fetch` or `pull`). The authorization does not cover running or deploying it, reaching its servers or using its credentials.
- **Keep the repositories independent.** No dependency, shared file or runtime link between them. Karak 2's governance, scope and approval rules apply unchanged.
- **Sensitive material.** Do not reproduce secrets, private configuration or security weaknesses of Karak 1 in this repository or its issues; report them to the owner privately.

Work only with material the project is authorized to use. Do not add or reconstruct unlicensed music, art, text, branded assets or game content.

## Verification and closeout

Use the commands and scope in [CONTRIBUTING.md](CONTRIBUTING.md), with isolated local data and loopback configuration unless LAN testing is explicitly authorized. Cover regression, negative authorization cases and packaging as appropriate.

Before requesting a commit: inspect the diff and status, list the exact changed paths, run the applicable checks, reconcile the relevant documentation and report actual results or why checks were not run. Obtain human diff review. Commit only when authorized, using the signature policy and meaningful AI attribution. Push only the assigned branch and only if authorized. PRs target `development`, use `Implements #N` and await owner or maintainer acceptance. Never self-merge or close the issue without authority.

At handoff give the issue, branch, baseline and resulting SHA (if committed), staged and unstaged status, scope, decisions, changed files, exact checks and results, limitations, remaining work and one recommended next step. Preserve relevant facts in issues, PRs and maintained docs rather than relying on chat memory.

## Gameplay research and references

Applies to any gameplay-related architectural or implementation task. The repository, its issues and PRs, and the [reference library](docs/20-architecture/references/rulebooks/README.adoc) are the record. Assistant memory and conversation history are not: anything that matters must be written down there.

Before proposing or building:

- read the applicable architecture documents ([documentation index](docs/index.adoc)) and check what is accepted, implemented and authorized;
- consult the relevant local publisher documents, listed in the [reference library](docs/20-architecture/references/rulebooks/README.adoc); if one is missing, say so and do not download it yourself;
- consult the [project rule clarifications](docs/20-architecture/karak-2-rule-clarifications.adoc);
- inspect Karak 1 read-only where relevant, under the rules above;
- identify the interactions with every applicable expansion;
- identify contradictions, ambiguous rules and missing decisions, and ask the Project Owner where a decision is needed.

Keep these apart and say which is which: published rules; publisher clarifications and FAQ entries; derived interpretations; Project Owner decisions; project extensions and deviations; temporary prototype behavior. Cite sources [as the library describes](docs/20-architecture/references/rulebooks/README.adoc#citing).

- Never present an interpretation as a published rule.
- Never overwrite an accepted owner decision because a publisher rule or Karak 1 differs. Report the conflict and request a decision.
- Do not assume that Karak 1 and Karak 2 rules are the same.
- Record consequential architectural and gameplay decisions in the authoritative document for the topic and in the issue.
- Never commit publisher PDFs, illustrations or extended rulebook text.

## Secrets and safety

Read [SECURITY.md](SECURITY.md). Never ask for, inspect, print or commit actual credentials, private keys, live tokens, signing secrets, personal data or production configuration. Use disposable synthetic values and explicit untracked configuration. If sensitive data is encountered, stop, do not reproduce it, and notify the owner privately. Tool permissions are not policy authorization.
