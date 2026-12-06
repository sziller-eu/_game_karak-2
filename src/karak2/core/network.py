"""Pure validation and normalisation helpers for network-related settings.

Nothing in this module reads the environment, the filesystem or the network.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._~-]+$")
_UNSPECIFIED_HOSTS = {"0.0.0.0", "::"}


def validate_bind_host(value: str) -> str:
    """Return a bare host name or IP address suitable for binding."""

    cleaned = str(value).strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    if not cleaned:
        raise ValueError("host must not be empty.")
    if not _HOST_RE.fullmatch(cleaned):
        raise ValueError("host must be a plain host name or IP address, not a URL or path.")
    return cleaned


def is_loopback_address(value: str) -> bool:
    """Return whether ``value`` is an IP *literal* on the loopback interface.

    Strict: host names (including ``localhost``) are not accepted, so this is
    safe for judging the address of a remote peer.
    """

    try:
        address = ipaddress.ip_address(value.strip().strip("[]").split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped  # ::ffff:127.0.0.1 is not reported as loopback before Python 3.13
    return address.is_loopback


def is_loopback_host(host: str) -> bool:
    """Return whether a bind host only accepts connections from this machine."""

    cleaned = host.strip().strip("[]")
    return cleaned.lower() == "localhost" or is_loopback_address(cleaned)


def parse_port(value: str | int) -> int:
    raw = str(value).strip()
    if not raw.isascii() or not raw.isdigit():
        raise ValueError(f"port must be an integer, got {raw!r}.")
    port = int(raw)
    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535.")
    return port


def normalize_origin(value: str) -> str:
    """Normalise a browser-visible origin: scheme, host and optional port only."""

    raw = str(value).strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("origin must use http or https.")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("origin must include a host.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("origin must not contain credentials.")
    if parsed.path not in {"", "/"} or parsed.params or parsed.query or parsed.fragment:
        raise ValueError(
            "origin must contain only scheme, host and optional port; "
            "set the mount prefix separately."
        )
    if hostname in _UNSPECIFIED_HOSTS:
        raise ValueError("origin must be browser-visible, not an unspecified address.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("origin has an invalid port.") from exc
    host_part = f"[{hostname}]" if ":" in hostname else hostname
    port_part = f":{port}" if port is not None else ""
    return f"{parsed.scheme.lower()}://{host_part}{port_part}"


def normalize_base_path(value: str) -> str:
    """Normalise a browser-visible mount prefix. Root is the empty string."""

    raw = str(value).strip()
    if raw in {"", "/"}:
        return ""
    if any(ch in raw for ch in ("?", "#", "\\")) or "://" in raw or any(ch.isspace() for ch in raw):
        raise ValueError("base path must be a plain URL path such as /karak, not a URL.")
    if "//" in raw:
        raise ValueError("base path must not contain empty segments.")
    segments = [segment for segment in raw.split("/") if segment]
    for segment in segments:
        if segment in {".", ".."} or not _PATH_SEGMENT_RE.fullmatch(segment):
            raise ValueError(f"base path segment {segment!r} is not allowed.")
    return "/" + "/".join(segments)
