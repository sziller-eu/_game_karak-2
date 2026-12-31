"""Deployment configuration for one Karak 2 server instance.

Precedence, lowest to highest::

    built-in defaults
    -> selected configuration file   (KARAK2_CONFIG_FILE or --config)
    -> process environment variables (KARAK2_*)
    -> explicit overrides            (command-line options)

``KARAK2_APP_AUTH`` has no default and must be set explicitly.

Only ``KARAK2_*`` settings are interpreted. A configuration file may contain
other keys (reserved for external integrations); they are syntax-checked and
ignored here. Unknown ``KARAK2_*`` keys in a configuration file are an error so
that typos fail loudly instead of silently falling back to defaults.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from urllib.parse import urlsplit

from karak2.core.network import (
    is_loopback_host,
    normalize_base_path,
    normalize_origin,
    parse_port,
    validate_bind_host,
)

ENV_PREFIX = "KARAK2_"
CONFIG_FILE_KEY = "KARAK2_CONFIG_FILE"

KEY_INSTANCE_NAME = "KARAK2_INSTANCE_NAME"
KEY_DEPLOYMENT_MODE = "KARAK2_DEPLOYMENT_MODE"
KEY_HOST = "KARAK2_HOST"
KEY_PORT = "KARAK2_PORT"
KEY_WORKERS = "KARAK2_WORKERS"
KEY_RELOAD = "KARAK2_RELOAD"
KEY_ADVERTISED_ORIGIN = "KARAK2_ADVERTISED_ORIGIN"
KEY_PUBLIC_BASE_PATH = "KARAK2_PUBLIC_BASE_PATH"
KEY_APP_AUTH = "KARAK2_APP_AUTH"
KEY_APP_AUTH_PROVIDER = "KARAK2_APP_AUTH_PROVIDER"
KEY_GAME_CREATION = "KARAK2_GAME_CREATION"
KEY_ENGINE = "KARAK2_ENGINE"
KEY_ARTWORK_DIR = "KARAK2_ARTWORK_DIR"

SETTING_KEYS: tuple[str, ...] = (
    KEY_INSTANCE_NAME,
    KEY_DEPLOYMENT_MODE,
    KEY_HOST,
    KEY_PORT,
    KEY_WORKERS,
    KEY_RELOAD,
    KEY_ADVERTISED_ORIGIN,
    KEY_PUBLIC_BASE_PATH,
    KEY_APP_AUTH,
    KEY_APP_AUTH_PROVIDER,
    KEY_GAME_CREATION,
    KEY_ENGINE,
    KEY_ARTWORK_DIR,
)

# KEY_APP_AUTH is deliberately absent: application authentication has no default.
DEFAULTS: dict[str, str] = {
    KEY_INSTANCE_NAME: "karak2-local",
    KEY_DEPLOYMENT_MODE: "standalone_local",
    KEY_HOST: "127.0.0.1",
    KEY_PORT: "8002",
    KEY_WORKERS: "1",
    KEY_RELOAD: "false",
    KEY_ADVERTISED_ORIGIN: "",
    KEY_PUBLIC_BASE_PATH: "",
    KEY_APP_AUTH_PROVIDER: "",
    KEY_GAME_CREATION: "local_operator",
    KEY_ENGINE: "registry_board",
    KEY_ARTWORK_DIR: "",
}

_INSTANCE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_IDENTIFIER_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_CONFIG_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


class ConfigError(ValueError):
    """Raised for any invalid or unsafe deployment configuration."""


class DeploymentMode(str, Enum):
    """Where the server may be reached from.

    ``central_hosted`` is intentionally absent: its safety requirements include
    application authentication, which is not yet implemented.
    """

    STANDALONE_LOCAL = "standalone_local"
    TRUSTED_LAN = "trusted_lan"


class AppAuthMode(str, Enum):
    """Application authentication. Independent of any game-level authentication or authority.

    There is no default: the operator must choose, so that an absent or mistyped
    setting can never silently leave the application open.
    """

    DISABLED = "disabled"
    REQUIRED = "required"


class GameCreationMode(str, Enum):
    """Who may create games. The policy itself lives outside the runtime."""

    LOCAL_OPERATOR = "local_operator"
    OPEN = "open"


@dataclass(frozen=True)
class DeploymentConfig:
    instance_name: str
    mode: DeploymentMode
    host: str
    port: int
    workers: int
    reload: bool
    advertised_origin: str | None
    public_base_path: str
    app_auth: AppAuthMode
    app_auth_provider: str | None
    game_creation: GameCreationMode
    engine_id: str
    artwork_dir: str | None = None  # local images for the board preview; off by default

    @property
    def bind_url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}"

    @property
    def browser_url(self) -> str:
        """URL a browser on the server machine can open."""

        if self.advertised_origin:
            base = self.advertised_origin
        elif self.host in {"0.0.0.0", "::"}:
            base = f"http://127.0.0.1:{self.port}"
        else:
            base = self.bind_url
        return f"{base}{self.public_base_path}"

    def to_safe_dict(self) -> dict[str, object]:
        """Diagnostic view. Contains no secrets (none exist at this stage)."""

        return {
            "instance_name": self.instance_name,
            "mode": self.mode.value,
            "host": self.host,
            "port": self.port,
            "workers": self.workers,
            "reload": self.reload,
            "advertised_origin": self.advertised_origin,
            "public_base_path": self.public_base_path,
            "app_auth": self.app_auth.value,
            "app_auth_provider": self.app_auth_provider,
            "game_creation": self.game_creation.value,
            "engine_id": self.engine_id,
            "artwork": "disabled" if self.artwork_dir is None else "configured",  # never the path
        }


def load_config_file_values(path: str | os.PathLike[str]) -> dict[str, str]:
    """Read ``KEY=VALUE`` lines and return the interpreted ``KARAK2_*`` settings."""

    config_path = Path(path).expanduser()
    if not config_path.is_absolute():
        config_path = Path.cwd() / config_path
    if not config_path.is_file():
        raise ConfigError(f"Configuration file does not exist: {config_path}")
    try:
        text = config_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"Configuration file cannot be read: {config_path} ({exc})") from exc

    values: dict[str, str] = {}
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            raise ConfigError(f"{config_path}:{lineno}: expected KEY=VALUE.")
        key, value = line.split("=", 1)
        key = key.strip()
        if not _CONFIG_KEY_RE.fullmatch(key):
            raise ConfigError(f"{config_path}:{lineno}: malformed key {key!r}.")
        if not key.startswith(ENV_PREFIX):
            continue
        if key == CONFIG_FILE_KEY:
            raise ConfigError(f"{config_path}:{lineno}: {CONFIG_FILE_KEY} cannot be set inside a configuration file.")
        if key not in SETTING_KEYS:
            raise ConfigError(f"{config_path}:{lineno}: unknown setting {key}.")
        values[key] = _unquote(value.strip())
    return values


def unrecognized_environment_keys(environ: Mapping[str, str] | None = None) -> list[str]:
    """Return ``KARAK2_*`` environment names that this version does not know."""

    env = os.environ if environ is None else environ
    known = set(SETTING_KEYS) | {CONFIG_FILE_KEY}
    return sorted(key for key in env if key.startswith(ENV_PREFIX) and key not in known)


def load_deployment_config(
    environ: Mapping[str, str] | None = None,
    overrides: Mapping[str, str] | None = None,
) -> DeploymentConfig:
    """Resolve, validate and return the deployment configuration.

    ``environ`` defaults to the process environment. ``overrides`` takes
    ``KARAK2_*`` names and wins over everything else.
    """

    env = os.environ if environ is None else environ
    explicit = {str(key): str(value) for key, value in (overrides or {}).items()}
    for key in explicit:
        if key not in SETTING_KEYS and key != CONFIG_FILE_KEY:
            raise ConfigError(f"Unknown override {key}.")

    values: dict[str, str] = dict(DEFAULTS)
    config_file = explicit.get(CONFIG_FILE_KEY) or env.get(CONFIG_FILE_KEY)
    if config_file:
        values.update(load_config_file_values(config_file))
    values.update({key: env[key] for key in SETTING_KEYS if key in env})
    values.update({key: value for key, value in explicit.items() if key in SETTING_KEYS})

    config = _build_config(values)
    validate_deployment_config(config)
    return config


def validate_deployment_config(config: DeploymentConfig) -> None:
    """Cross-field safety rules."""

    if config.workers != 1:
        raise ConfigError(f"{KEY_WORKERS} must be 1: game state is process-local.")
    if not is_loopback_host(config.host) and config.mode is not DeploymentMode.TRUSTED_LAN:
        raise ConfigError(
            f"{KEY_HOST}={config.host} accepts non-local connections; this requires "
            f"{KEY_DEPLOYMENT_MODE}={DeploymentMode.TRUSTED_LAN.value}."
        )
    require_local_artwork(config)
    if config.app_auth is AppAuthMode.DISABLED and config.app_auth_provider is not None:
        raise ConfigError(
            f"{KEY_APP_AUTH_PROVIDER} is set but {KEY_APP_AUTH}=disabled; "
            "refusing a configuration that looks protected but is not."
        )
    if config.game_creation is GameCreationMode.OPEN and config.mode is not DeploymentMode.TRUSTED_LAN:
        raise ConfigError(
            f"{KEY_GAME_CREATION}=open is an explicit opt-in that requires "
            f"{KEY_DEPLOYMENT_MODE}={DeploymentMode.TRUSTED_LAN.value}."
        )


def require_local_artwork(config: DeploymentConfig) -> None:
    """Refuse an artwork folder on anything but a plain loopback setup.

    Local images are not for distribution: this computer only, and no proxy in front. Also
    applied where the folder is mounted, for a configuration built without the loader.
    """

    if config.artwork_dir is None:
        return
    local_origin = config.advertised_origin is None
    if not local_origin:
        try:
            local_origin = is_loopback_host(urlsplit(config.advertised_origin).hostname or "")
        except ValueError:
            local_origin = False
    if (
        not config.artwork_dir.strip()  # a blank path would mean the working directory
        or config.mode is not DeploymentMode.STANDALONE_LOCAL
        or not is_loopback_host(config.host)
        or not local_origin
        or config.public_base_path
    ):
        raise ConfigError(
            f"{KEY_ARTWORK_DIR} is for local loopback use only: {KEY_DEPLOYMENT_MODE}=standalone_local, "
            f"a loopback {KEY_HOST}, no public origin and no {KEY_PUBLIC_BASE_PATH}."
        )


def _build_config(values: Mapping[str, str]) -> DeploymentConfig:
    return DeploymentConfig(
        instance_name=_parse(KEY_INSTANCE_NAME, values, _instance_name),
        mode=_parse(KEY_DEPLOYMENT_MODE, values, _deployment_mode),
        host=_parse(KEY_HOST, values, validate_bind_host),
        port=_parse(KEY_PORT, values, parse_port),
        workers=_parse(KEY_WORKERS, values, _positive_int),
        reload=_parse(KEY_RELOAD, values, _boolean),
        advertised_origin=_parse(KEY_ADVERTISED_ORIGIN, values, _optional_origin),
        public_base_path=_parse(KEY_PUBLIC_BASE_PATH, values, normalize_base_path),
        app_auth=_parse_app_auth(values),
        app_auth_provider=_parse(KEY_APP_AUTH_PROVIDER, values, _optional_identifier),
        game_creation=_parse(KEY_GAME_CREATION, values, _game_creation),
        engine_id=_parse(KEY_ENGINE, values, _identifier),
        artwork_dir=values[KEY_ARTWORK_DIR].strip() or None,
    )


def _parse_app_auth(values: Mapping[str, str]) -> AppAuthMode:
    accepted = ", ".join(mode.value for mode in AppAuthMode)
    if KEY_APP_AUTH not in values:
        raise ConfigError(
            f"{KEY_APP_AUTH} must be set explicitly to one of: {accepted}. There is no default."
        )
    return _parse(KEY_APP_AUTH, values, _app_auth)


def _parse(key: str, values: Mapping[str, str], parser):
    try:
        return parser(values[key])
    except ValueError as exc:
        raise ConfigError(f"{key}: {exc}") from exc


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _instance_name(value: str) -> str:
    cleaned = value.strip()
    if not _INSTANCE_NAME_RE.fullmatch(cleaned):
        raise ValueError("must be 1-64 characters: letters, digits, '.', '_' or '-', starting with a letter or digit.")
    return cleaned


def _deployment_mode(value: str) -> DeploymentMode:
    try:
        return DeploymentMode(value.strip().lower())
    except ValueError:
        accepted = ", ".join(mode.value for mode in DeploymentMode)
        raise ValueError(f"must be one of: {accepted}.") from None


def _app_auth(value: str) -> AppAuthMode:
    try:
        return AppAuthMode(value.strip().lower())
    except ValueError:
        accepted = ", ".join(mode.value for mode in AppAuthMode)
        raise ValueError(f"must be one of: {accepted}.") from None


def _game_creation(value: str) -> GameCreationMode:
    try:
        return GameCreationMode(value.strip().lower())
    except ValueError:
        accepted = ", ".join(mode.value for mode in GameCreationMode)
        raise ValueError(f"must be one of: {accepted}.") from None


def _identifier(value: str) -> str:
    cleaned = value.strip()
    if not _IDENTIFIER_RE.fullmatch(cleaned):
        raise ValueError("must be 1-32 characters: lower-case letters, digits and '_', starting with a letter.")
    return cleaned


def _optional_identifier(value: str) -> str | None:
    return _identifier(value) if value.strip() else None


def _positive_int(value: str) -> int:
    raw = value.strip()
    if not raw.isascii() or not raw.isdigit():
        raise ValueError(f"must be an integer, got {raw!r}.")
    return int(raw)


def _boolean(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE_VALUES:
        return True
    if lowered in _FALSE_VALUES:
        return False
    raise ValueError("must be one of: true, false, 1, 0, yes, no, on, off.")


def _optional_origin(value: str) -> str | None:
    return normalize_origin(value) if value.strip() else None
