"""Game-creation policy: *who may create a game*. Application policy, not runtime logic.

``local_operator`` (default) is meant for direct access to the server by the
person running it. It is **not** an authorisation scheme for reverse-proxied
deployments: behind a proxy the TCP peer is always the proxy, so loopback proves
nothing. Therefore a request is refused as soon as it carries any forwarding
header, and the server itself ignores forwarding headers when determining the
peer address (see ``karak2.cli``). A future central deployment will authorise
creation through authenticated application users instead.

``open`` lets any client that can reach the server create games. It is an
explicit opt-in for ``trusted_lan`` only (enforced by configuration validation).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from karak2.auth import Principal
from karak2.core.deployment import DeploymentConfig, GameCreationMode
from karak2.core.network import is_loopback_address

FORWARDING_HEADERS = frozenset(
    {
        "forwarded",
        "via",
        "x-real-ip",
        "x-client-ip",
        "x-originating-ip",
        "x-original-forwarded-for",
        "true-client-ip",
        "cf-connecting-ip",
        "fastly-client-ip",
        "x-cluster-client-ip",
    }
)
FORWARDING_PREFIXES = ("x-forwarded-",)


@dataclass(frozen=True)
class ClientContext:
    """What the policy may look at: the TCP peer address and the request headers."""

    address: str | None
    headers: Mapping[str, str]


class GameCreationPolicy(Protocol):
    def permits(self, client: ClientContext, principal: Principal) -> bool: ...


def carries_forwarding_headers(headers: Mapping[str, str]) -> bool:
    for name in headers.keys():
        lowered = name.lower()
        if lowered in FORWARDING_HEADERS or lowered.startswith(FORWARDING_PREFIXES):
            return True
    return False


class LocalOperatorPolicy:
    """Allow only a direct loopback client. Unknown address, or any forwarding header, means no."""

    def permits(self, client: ClientContext, principal: Principal) -> bool:
        if client.address is None or not is_loopback_address(client.address):
            return False
        return not carries_forwarding_headers(client.headers)


class OpenPolicy:
    def permits(self, client: ClientContext, principal: Principal) -> bool:
        return True


def build_creation_policy(config: DeploymentConfig) -> GameCreationPolicy:
    if config.game_creation is GameCreationMode.OPEN:
        return OpenPolicy()
    return LocalOperatorPolicy()
