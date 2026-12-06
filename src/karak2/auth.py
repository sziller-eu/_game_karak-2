"""Application authentication: *who may use this application at all*.

Independent of participant authentication (membership of one game) and of
player-seat authority (what a participant may do in that game). This module
knows nothing about games.

Fail-closed rules:

* ``KARAK2_APP_AUTH`` has no default (see :mod:`karak2.core.deployment`).
* ``required`` needs a registered provider; a missing, unknown or failing
  provider is a configuration error and the application does not start.
* At request time, anything other than a clean "authenticated" or an explicit
  refusal from the provider is treated as *unavailable*, never as allowed.

No provider ships at this stage (SHMC integration is deferred), so ``required``
cannot start without one being injected by the composition root or registered
in :data:`PROVIDERS`. There is no development token and no signing secret.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from karak2.core.deployment import AppAuthMode, ConfigError, DeploymentConfig


class AuthenticationRequired(Exception):
    """No application credentials were presented."""


class AuthenticationRejected(Exception):
    """Application credentials were presented and refused."""


class AuthenticationUnavailable(Exception):
    """The authentication provider could not give a trustworthy answer."""


@dataclass(frozen=True)
class Principal:
    """An application-level identity. ``authenticated`` is False only when auth is disabled."""

    subject: str
    authenticated: bool


class ApplicationAuthenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> Principal:
        """Return the caller's identity, or raise :class:`AuthenticationRequired` / :class:`AuthenticationRejected`."""


class DisabledAuthenticator:
    """Used only when ``KARAK2_APP_AUTH=disabled`` was chosen explicitly."""

    def authenticate(self, headers: Mapping[str, str]) -> Principal:
        return Principal(subject="anonymous", authenticated=False)


ProviderFactory = Callable[[DeploymentConfig], ApplicationAuthenticator]

#: Registered providers by name. Empty until an integration is implemented.
PROVIDERS: dict[str, ProviderFactory] = {}


def build_authenticator(
    config: DeploymentConfig,
    *,
    providers: Mapping[str, ProviderFactory] | None = None,
    injected: ApplicationAuthenticator | None = None,
) -> ApplicationAuthenticator:
    """Create the authenticator, or raise :class:`ConfigError`. Never falls back to *disabled*."""

    if config.app_auth is AppAuthMode.DISABLED:
        if injected is not None:
            raise ConfigError("An authenticator was supplied but KARAK2_APP_AUTH=disabled.")
        return DisabledAuthenticator()

    if injected is not None:
        return _checked(injected, "supplied")

    name = config.app_auth_provider
    if not name:
        raise ConfigError(
            "KARAK2_APP_AUTH=required needs KARAK2_APP_AUTH_PROVIDER; refusing to start unauthenticated."
        )
    registry = PROVIDERS if providers is None else providers
    factory = registry.get(name)
    if factory is None:
        known = ", ".join(sorted(registry)) or "none"
        raise ConfigError(
            f"Unknown application authentication provider {name!r} (available: {known}); "
            "refusing to start unauthenticated."
        )
    try:
        authenticator = factory(config)
    except Exception as exc:  # noqa: BLE001 - any provider failure must stop startup
        raise ConfigError(
            f"Application authentication provider {name!r} could not be initialised "
            f"({type(exc).__name__}); refusing to start unauthenticated."
        ) from exc
    return _checked(authenticator, repr(name))


def _checked(authenticator: object, label: str) -> ApplicationAuthenticator:
    if not callable(getattr(authenticator, "authenticate", None)):
        raise ConfigError(f"The {label} application authenticator has no authenticate() method.")
    return authenticator  # type: ignore[return-value]
