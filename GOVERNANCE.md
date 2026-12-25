# Karak 2 — Repository governance

Karak 2 is a public software project owned by the `sziller-eu` GitHub organization. Contributions are welcome, including from developers using AI tools. Participation does not confer authority over the official repository, roadmap, security or releases.

This document defines the intended operating policy. GitHub permissions, rulesets and review checks are separate technical controls that the organization owner must configure and verify; describing them here is not a claim that they exist. What is actually configured is recorded in [the as-built overview](docs/70-state/as-built.adoc).

## 1. Authority

| Role | Holder | Authority |
|---|---|---|
| Project and Technical Owner | Sziller (GitHub: `@sziller`) | Final product direction, requirements, priorities, architecture, governance, risk acceptance, appointment of maintainers and release decisions. |
| Organization administration | Authorized organization owners | Membership, teams, repository access, rulesets and security settings. Not automatic authority over product decisions. |
| Authorized maintainers | People expressly appointed by the Project Owner | Review and merge eligible PRs and perform explicitly authorized promotions. |
| Authorized contributors | Members explicitly granted write access by an organization owner | Push ordinary work branches and open PRs; no independent authority to update lifecycle branches or release. |
| Public contributors | Anyone | Read, fork, submit issues and PRs from forks, subject to the license and contribution rules. |
| Release operator | Human specifically authorized for a named release | Carry out the approved build, promotion, publishing or deployment; not decide what to ship. |

Initially the Project Owner may also be the sole maintainer. A role can be delegated explicitly, for a task or on a continuing basis, and revoked. Neither an AI agent, a credential, a successful test nor write access grants a human decision right.

The Project Owner decides when to adopt or change this policy. No assistant, contributor or maintainer may silently grant itself authority, bypass review requirements, change this policy or extend an approved exception.

### Organization access model

Target structure, to be configured separately at organization level:

- A `Maintainers` team with `Maintain` access to repositories for which its members have been appointed; administration remains with organization owners.
- A `Contributors` team with `Write` access to explicitly assigned repositories and ordinary work branches, subject to branch rules.
- Read-only organization base access (or none where appropriate). Public read access is independent of membership.
- Prefer team grants over individual ones, assigned per repository and reviewed periodically.
- Until teams are assigned, the Project Owner is the default code owner. Code ownership requests review; it grants no permission and proves no independent approval.

## 2. AI responsibilities

AI assistants act for the human who authorizes their work. Their instructions are in [AGENTS.md](AGENTS.md); the role-based process is in [DEVELOPMENT_METHODOLOGY.adoc](DEVELOPMENT_METHODOLOGY.adoc).

| Role | Designated assistant | Scope |
|---|---|---|
| ARCHITECT | ChatGPT | Investigates and reviews repository evidence, clarifies requirements, proposes plans and issue scope, evaluates implementation reports and advises the owner. Does not implement application code or run local tests. Edits governance, issues or PRs only when specifically authorized. |
| IMPLEMENTER | The local coding assistant | Inspects the actual working tree, implements the accepted assignment, tests, documents and prepares evidence. Does not decide the product, revise accepted architecture, merge, promote, deploy or release. |

A role is active only when the owner assigns it for a task; the owner may reassign it. Without a clear assignment an assistant starts in read-only investigation mode.

All contributions, including AI-assisted ones, require an accountable human submitter. No assistant impersonates an independent human reviewer.

## 3. Git branch and promotion model

```text
issue/<N>-<short-name> (or public contributor fork)
             |
             v
        development
             |
             v
          staging
             |
             v
         production
```

| Branch | Purpose |
|---|---|
| `development` | Default integration branch and target for ordinary issue PRs. |
| `staging` | Controlled promotion branch for validating an integrated candidate. Not a second feature-development branch. |
| `production` | Controlled accepted-release baseline. Not evidence of deployment by itself. |

Rules:

1. All ordinary changes enter through an issue-scoped PR into `development`, branched from its current accepted history. No direct commits to lifecycle branches.
2. Preserve source history; use merge commits for PRs and promotions. No direct updates, force pushes, history rewrites or deletion of lifecycle branches. No automatic merging or promotion by an assistant.
3. Only an authorized maintainer merges, after evidence review and applicable checks and approvals. If the owner is the only maintainer, record the owner's acceptance explicitly; do not require or simulate a second approval. A second account operated by the same person is not an independent reviewer.
4. Each promotion `development` → `staging` → `production` needs a separate PR, an identified source commit and version, the owner's explicit authorization and applicable validation. Never develop features separately on staging or production. Urgent fixes are scoped in an issue and reconciled with integration history; exceptional release procedures need prior owner approval.
5. The version declaration is part of the reviewed source. Release tags are immutable. Prefer building once and promoting the identical checksummed package; environment-specific configuration stays external. Record source SHA, version, artifact digest and verification evidence. A tag, build, merge or credential is not authorization to publish or deploy.
6. Current branches are recorded in [the as-built overview](docs/70-state/as-built.adoc). Do not realign them or delete history without the owner's decision.

No CI, automated build, deployment pipeline or release automation is adopted at this stage. Adding any needs its own owner-approved task.

### Target GitHub enforcement

An authorized administrator should configure rules for the three lifecycle branches: require PRs and maintainer-controlled updates, block deletion and force push, require resolved review discussions, dismiss stale approvals where appropriate, and require CI checks only once reliable ones exist. Prefer merge commits and disable unauthorized bypasses. Require code-owner review only when the reviewer arrangement is viable; do not lock out a sole owner.

## 4. Issues, PRs and acceptance

GitHub Issues hold objectives, requirements, scope, acceptance criteria, blockers and decisions. GitHub Projects may hold status and priority; they are not a second specification. Long-term direction belongs in [goals](docs/10-product/goals.adoc), not in a parallel backlog.

- Use the existing issue when its scope fits. Split work only for an independent acceptance boundary, distinct responsibility or dependency.
- Use `issue/<N>-<short-name>` and the [PR template](.github/pull_request_template.md). Link with `Implements #N`, not closing keywords. Promotions identify their exact source and acceptance evidence.
- Distinguish proposed, local, integrated, verified and accepted work. A merge is not proof of release, deployment or satisfaction of an umbrella issue.
- A maintainer closes an issue only after all its criteria are met or the owner accepts a documented limitation.
- Record decisions that change requirements, architecture or policy in the issue and canonical documentation. Chat or AI memory is not a project record.

## 5. Changes to governance and technical boundaries

Changes to these policies, licensing, code ownership, access control, secrets, release or deployment architecture or security-sensitive behavior require explicit owner approval, normal PR review and separate authorization for any external setting change. Document exceptions with scope and expiry; never generalize a one-off decision.

The [MIT License](LICENSE) is preserved. It applies to material the rights holder is entitled to license; it grants no rights to third-party names, trademarks, artwork, game content or other material whose rights have not been established. Do not add or distribute unverified third-party content as open-source material.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [docs/index.adoc](docs/index.adoc).
