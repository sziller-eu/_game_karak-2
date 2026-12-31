"""Composition: everything a request handler needs, built once per application instance."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from karak2.auth import ApplicationAuthenticator, ProviderFactory, build_authenticator
from karak2.core.deployment import ConfigError, DeploymentConfig
from karak2.engine import GameEngine
from karak2.engines import ENGINE_FACTORIES, create_engine
from karak2.policy import GameCreationPolicy, build_creation_policy
from karak2.runtime import RuntimeRegistry


@dataclass(frozen=True)
class Services:
    config: DeploymentConfig
    registry: RuntimeRegistry
    authenticator: ApplicationAuthenticator
    creation_policy: GameCreationPolicy
    engine_factory: Callable[[], GameEngine]


def validate_deployment(
    config: DeploymentConfig,
    *,
    providers: dict[str, ProviderFactory] | None = None,
    authenticator: ApplicationAuthenticator | None = None,
) -> None:
    """Everything that must hold before the application may start. Raises :class:`ConfigError`."""

    build_authenticator(config, providers=providers, injected=authenticator)
    if config.engine_id not in ENGINE_FACTORIES:
        known = ", ".join(sorted(ENGINE_FACTORIES))
        raise ConfigError(f"KARAK2_ENGINE: unknown game module {config.engine_id!r} (available: {known}).")
    try:
        create_engine(config.engine_id)  # its data and ruleset are checked before anyone can play
    except ValueError as exc:
        raise ConfigError(f"KARAK2_ENGINE: game module {config.engine_id!r} cannot start: {exc}") from exc


def build_services(
    config: DeploymentConfig,
    *,
    registry: RuntimeRegistry | None = None,
    authenticator: ApplicationAuthenticator | None = None,
    creation_policy: GameCreationPolicy | None = None,
    providers: dict[str, ProviderFactory] | None = None,
) -> Services:
    """Build the services, failing closed. ``authenticator`` may be injected by the composition root."""

    validate_deployment(config, providers=providers, authenticator=authenticator)
    return Services(
        config=config,
        registry=registry if registry is not None else RuntimeRegistry(),
        authenticator=build_authenticator(config, providers=providers, injected=authenticator),
        creation_policy=creation_policy if creation_policy is not None else build_creation_policy(config),
        engine_factory=lambda: create_engine(config.engine_id),
    )
