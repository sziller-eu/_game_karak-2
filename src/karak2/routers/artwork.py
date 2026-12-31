"""Read-only artwork for the board preview, to this computer only.

Registered only when a folder is configured. Configuration already refuses a setup that
listens beyond loopback; each request is checked as well, so that a forwarding proxy or a
rebound host name on this machine gets nothing.
"""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response

from karak2.core.artwork import ArtworkLibrary, load_artwork_library
from karak2.core.deployment import DeploymentConfig, require_local_artwork
from karak2.core.network import is_loopback_address, is_loopback_host

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_FORWARDING = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")
# A whole Host value: a name or bracketed IPv6 address and an optional port, nothing else.
_HOST_HEADER = re.compile(r"(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::([0-9]{1,5}))?")


def _loopback_host_header(values: list[str]) -> bool:
    if len(values) != 1:
        return False
    match = _HOST_HEADER.fullmatch(values[0])
    return match is not None and int(match[2] or 0) <= 65535 and is_loopback_host(match[1])


def _from_this_computer(request: Request) -> bool:
    if any(name in request.headers for name in _FORWARDING):
        return False
    if request.client is None or not is_loopback_address(request.client.host):
        return False
    return _loopback_host_header(request.headers.getlist("host"))


def _nothing() -> Response:
    return JSONResponse({"detail": "Not Found"}, status_code=404, headers=_HEADERS)


def build_artwork_router(library: ArtworkLibrary) -> APIRouter:
    router = APIRouter()

    @router.get("/artwork/manifest.json", include_in_schema=False)
    def manifest(request: Request) -> Response:
        if not _from_this_computer(request):
            return _nothing()
        return JSONResponse(library.public_manifest(), headers=_HEADERS)

    @router.get("/artwork/images/{artwork_id}", include_in_schema=False)
    def image(artwork_id: str, request: Request) -> Response:
        found = library.read(artwork_id) if _from_this_computer(request) else None
        if found is None:
            return _nothing()
        data, media_type = found
        return Response(data, media_type=media_type, headers=_HEADERS)

    return router


def _build_empty_router() -> APIRouter:
    """Without a folder, a page is told that there are no pictures instead of meeting an error."""

    router = APIRouter()

    @router.get("/artwork/manifest.json", include_in_schema=False)
    def manifest() -> Response:
        return JSONResponse({"version": 1, "artworks": []}, headers=_HEADERS)

    return router


def mount_artwork(app: FastAPI, config: DeploymentConfig) -> None:
    """Serve no picture unless a folder is configured; fail at start-up if it is unusable."""

    if config.artwork_dir is None:
        app.include_router(_build_empty_router())
        return
    require_local_artwork(config)
    library = load_artwork_library(config.artwork_dir)
    for artwork_id in library.missing:
        logging.getLogger("karak2").warning("Artwork %s has no file; the preview draws geometry.", artwork_id)
    app.include_router(build_artwork_router(library))
