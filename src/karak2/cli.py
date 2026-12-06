"""``karak2-server`` command line."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from karak2.core.deployment import (
    CONFIG_FILE_KEY,
    KEY_APP_AUTH,
    KEY_HOST,
    KEY_INSTANCE_NAME,
    KEY_PORT,
    ConfigError,
    DeploymentConfig,
    AppAuthMode,
    DeploymentMode,
    load_deployment_config,
    unrecognized_environment_keys,
)
from karak2.version import get_package_version
from karak2.web.services import validate_deployment

APP_FACTORY = "karak2.app:create_app"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="karak2-server",
        description=(
            "Start the Karak 2 server. Settings precedence: defaults, "
            "configuration file, KARAK2_* environment variables, these options."
        ),
    )
    parser.add_argument("--config", metavar="FILE", help="Instance configuration file (KEY=VALUE lines).")
    parser.add_argument("--host", help="Override KARAK2_HOST for this process.")
    parser.add_argument("--port", type=int, help="Override KARAK2_PORT for this process.")
    parser.add_argument("--instance-name", help="Override KARAK2_INSTANCE_NAME (diagnostics label).")
    parser.add_argument(
        "--app-auth",
        choices=[mode.value for mode in AppAuthMode],
        help="Override KARAK2_APP_AUTH. There is no default: one of the two must be chosen explicitly.",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Validate the configuration, print a summary and exit without starting the server.",
    )
    parser.add_argument("--version", action="store_true", help="Print the version and exit.")
    return parser


def _overrides(args: argparse.Namespace) -> dict[str, str]:
    overrides: dict[str, str] = {}
    if args.config:
        # Absolute, so a reloader subprocess resolves the same file.
        overrides[CONFIG_FILE_KEY] = str(Path(args.config).expanduser().resolve())
    if args.host:
        overrides[KEY_HOST] = args.host
    if args.port is not None:
        overrides[KEY_PORT] = str(args.port)
    if args.instance_name:
        overrides[KEY_INSTANCE_NAME] = args.instance_name
    if args.app_auth:
        overrides[KEY_APP_AUTH] = args.app_auth
    return overrides


def _print_summary(config: DeploymentConfig) -> None:
    print("Karak 2 server configuration", flush=True)
    print(f"  version  : {get_package_version()}", flush=True)
    print(f"  instance : {config.instance_name}", flush=True)
    print(f"  mode     : {config.mode.value}", flush=True)
    print(f"  bind     : {config.host}:{config.port}", flush=True)
    print(f"  workers  : {config.workers}", flush=True)
    print(f"  reload   : {str(config.reload).lower()}", flush=True)
    print(f"  base path: {config.public_base_path or '/'}", flush=True)
    print(f"  advertise: {config.advertised_origin or '(not set)'}", flush=True)
    print(f"  app auth : {config.app_auth.value}" + (f" ({config.app_auth_provider})" if config.app_auth_provider else ""), flush=True)
    print(f"  creation : {config.game_creation.value}", flush=True)
    print(f"  module   : {config.engine_id}", flush=True)
    print(f"  public   : {config.browser_url}/", flush=True)
    if config.public_base_path:
        print("  note     : the server itself serves at '/'; the base path is applied by a reverse proxy or mount", flush=True)
    print("  state    : process-local; games are lost on server restart", flush=True)
    if config.mode is DeploymentMode.TRUSTED_LAN:
        print("  warning  : trusted LAN mode; do not expose to the public internet", flush=True)
    if config.app_auth is AppAuthMode.DISABLED and config.mode is DeploymentMode.TRUSTED_LAN:
        print("  warning  : application authentication is disabled; any device that can reach this server may use it", flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        print(get_package_version())
        return 0

    overrides = _overrides(args)
    try:
        config = load_deployment_config(overrides=overrides)
    except ConfigError as exc:
        print(f"Karak 2 configuration error: {exc}", file=sys.stderr, flush=True)
        return 2

    try:
        validate_deployment(config)
    except ConfigError as exc:
        print(f"Karak 2 configuration error: {exc}", file=sys.stderr, flush=True)
        return 2

    unknown = unrecognized_environment_keys()
    if unknown:
        print(f"warning: unrecognized environment settings ignored: {', '.join(unknown)}", file=sys.stderr, flush=True)

    _print_summary(config)
    if args.check_config:
        return 0

    # The application factory resolves its own configuration from the
    # environment (this also holds for a reloader subprocess), so explicit
    # overrides are exported for this process.
    os.environ.update(overrides)

    import uvicorn

    uvicorn.run(
        APP_FACTORY,
        factory=True,
        host=config.host,
        port=config.port,
        reload=config.reload,
        workers=config.workers,
        # The game-creation policy must see the real TCP peer: never let a client-supplied
        # forwarding header rewrite the peer address.
        proxy_headers=False,
    )
    return 0
