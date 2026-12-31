# Karak 2

Open-source digital implementation of Karak 2 (`_game_karak-2`).

**Status: Stage 01C-2 in progress (minimum Lobby), pre-alpha.** The repository contains application
infrastructure, a game-neutral runtime with a placeholder engine and the HTTP session and
lifecycle API, and a browser application leading from Bootstrap through a minimal Lobby to a
Game Room. The default engine starts on a board built from the tile registry and offers a prototype of turns,
movement and basic tile discovery; it is not a playable game yet. Reference implementation for the
architecture: `_game_karak-1` at commit `7f3338a` (read-only). Details and limits:
[as-built overview](docs/70-state/as-built.adoc).

## Start here

- [Documentation index](docs/index.adoc): architecture, API and current-state entry points.
- [Contributing](CONTRIBUTING.md): development, tests and contribution procedure.
- [Governance](GOVERNANCE.md): roles, decision authority, Git and release workflow.
- [Assistant instructions](AGENTS.md): required context for AI-assisted work.
- [Security](SECURITY.md): private vulnerability reporting.
- [Issues](https://github.com/sziller-eu/_game_karak-2/issues): work proposals and acceptance.

`development` is the intended contribution base; `staging` and `production` are for
controlled promotions.

## Requirements

Python 3.10 or newer.

## Install (development)

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -c requirements/constraints.txt -e ".[dev]"
```

`requirements/constraints.txt` pins the exact versions the test suite was last
run with. Without it, `pip install -e ".[dev]"` uses the ranges in
`pyproject.toml`.

## Run

```bash
karak2-server --check-config --app-auth disabled   # validate configuration, start nothing
karak2-server --app-auth disabled                  # then open http://127.0.0.1:8002/ in a browser
karak2-server --config path/to/instance.env --port 8010
curl http://127.0.0.1:8002/api/health
```

Settings come from (lowest to highest): built-in defaults, a configuration file,
`KARAK2_*` environment variables, command-line options. See
`config/karak2.example.env` and `config/profiles/`.

The browser application is part of the package: nothing else needs to be installed or
started (see `docs/frontend.adoc`). Creating games is limited to the machine running the
server by default; for a trusted LAN add `KARAK2_GAME_CREATION=open`.

`KARAK2_APP_AUTH` (`disabled` or `required`) has **no default**: the server
refuses to start until one is chosen. `required` needs an authentication
provider, none of which ships yet.

## Test

```bash
pytest                                       # Python tests (and the JavaScript tests if Node is found)
node --test tests/frontend/*.test.mjs        # JavaScript tests alone (Node is a development tool only)
```

## Layout

```
src/karak2/       importable package (the only top-level module installed)
  core/           configuration and network policy (no game knowledge)
  routers/        HTTP routers (ops, games)
  web/            HTTP adapter: error envelope, dependencies, schemas, service wiring
  static/         browser application (HTML, CSS, JavaScript modules; no build step)
  auth.py         application authentication abstraction
  policy.py       game-creation policy
  app.py          application factory (no import-time application)
  cli.py          karak2-server
  runtime/        game-neutral runtime and session management (pure Python)
  engine/         the only boundary between the runtime and a gameplay engine
  engines/        engines; prototype gameplay only, on the registry or the synthetic board
config/           example configuration, never real instance files
docs/             decisions and findings
tests/            deployment/, frontend/, http/, packaging/, runtime/
```

## Documentation

- `docs/foundation.adoc`: what Stage 01B-0 established, decisions and test matrix.
- `docs/runtime-foundation.adoc`: Stage 01B-1 runtime design, lifecycle, boundary, assumptions.
- `docs/frontend.adoc`: browser application: Lobby, Game Room, revision rules, credentials, testing.
- `docs/session-api.adoc`: Stage 01B-2 HTTP session API, authentication, creation policy, rooms, error mapping.
- `docs/karak1-reference-findings.adoc`: issues observed in the Karak 1 reference.

## Licence

MIT. See [LICENSE](LICENSE). It covers project software and documentation the rights holder
is entitled to license. Other parties' intellectual property, including game names and assets,
is not licensed by appearing or being referenced here.
