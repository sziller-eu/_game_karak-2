# Contributing to Karak 2

Thank you for helping improve this project. Read [GOVERNANCE.md](GOVERNANCE.md) for role and merge authority and [SECURITY.md](SECURITY.md) for private vulnerability reporting.

## Getting started

Public contributors fork the repository and submit PRs from their fork. Authorized contributors may work on normal branches in the official repository. Only maintainers merge.

1. Find or open an issue; obtain agreement on non-trivial scope and approval for any security-sensitive, architectural, game-rule, dependency or deployment change.
2. Check for local changes before switching or fetching. Start from the current official `development` branch. In a fork, use the official repository as upstream.
3. Create `issue/<N>-<short-name>` from it.
4. Inspect the relevant contracts and tests. Implement one coherent change and update the applicable documentation in the same contribution.

## Local development and verification

Python 3.10 or newer ([pyproject.toml](pyproject.toml)). Use a disposable virtual environment. From the repository root:

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -c requirements/constraints.txt -e ".[dev]"
.venv/bin/python -m pytest
```

[requirements/constraints.txt](requirements/constraints.txt) pins the versions used for reproducible runs; the supported ranges are in `pyproject.toml`. The suite includes a wheel build and packaging checks. After a deliberate dependency upgrade, rerun the full suite and regenerate the constraints.

An editable install points at the checkout it was made from. To test another worktree with the same environment, set `PYTHONPATH` to that worktree's `src/` and confirm which `karak2` is imported.

To run the server on loopback:

```bash
.venv/bin/karak2-server --config config/profiles/local-pc.example.env --check-config
.venv/bin/karak2-server --config config/profiles/local-pc.example.env
curl http://127.0.0.1:8002/api/health
```

Put your own instance files under `config/instances/` (ignored by Git). For LAN work use the [trusted-LAN profile](config/profiles/trusted-lan.example.env) only with the operator's approval, and never expose it to the internet. Do not test against production.

Record the revision, commands, environment, counts, results and limitations. Add focused regression tests for changed behavior; do not mask failures or weaken tests to pass. Report unrelated failures instead of silently fixing them in the same issue.

## Documentation and content

Write maintained human-oriented docs in AsciiDoc under `docs/`; use the [documentation index](docs/index.adoc) and [conventions](docs/00-front/conventions.adoc). One topic has one authoritative document; link instead of duplicating. Do not rewrite historical evidence to match a new decision.

Only contribute material you have the right to submit under the [MIT License](LICENSE) or that is clearly licensed for its intended use. The project claims no ownership of other parties' intellectual property. Identify provenance and licensing for any contributed asset before acceptance. No proprietary scans, artwork, text or recordings, large source art, backups, build artifacts, secrets or machine-specific configuration.

## Pull requests and Git

- Use the PR template and `Implements #N`. No auto-closing keywords.
- State scope, rationale, affected areas, verification including omissions, security and compatibility impact and dependencies. Keep changes small; no unrelated cleanup.
- Run `git diff --check`, inspect staged and unstaged changes and report the status. Stage specific approved files.
- Commit messages: `type: short summary (#N)`, for example `docs: describe runtime configuration (#12)`. Earlier `Stage ...` commits predate this convention and stay as they are.
- Maintainer commits are signed with the maintainer's own signing identity; never fake a signature or borrow keys. Public contributors are encouraged to sign.
- Attribute substantive AI assistance accurately (including a `Co-Authored-By` trailer where appropriate) and describe it in the PR. AI-assisted work meets the same scope, verification and review requirements; you remain responsible for it. Follow [AGENTS.md](AGENTS.md) when using assistants.
- A maintainer reviews and accepts the PR; a merge does not authorize a release. See the [branch model](GOVERNANCE.md#3-git-branch-and-promotion-model).

Be respectful and constructive. Maintainers may moderate irrelevant, abusive, unsafe or spam contributions.
