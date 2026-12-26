"""The browser application: one HTML entry point and its locally packaged assets.

The frontend is native HTML, CSS and JavaScript modules shipped inside the Python
package (``karak2/static``). Nothing is compiled, bundled or fetched from another
host, and Node.js is never needed to run it.

``GET /`` serves the entry page and ``GET /preview`` the board preview. Assets live under ``/assets``. The page refers to
its assets with *relative* URLs and the scripts derive the application base path
from their own location, so the same files work at ``/`` and behind a reverse
proxy that mounts the application at a prefix.

The Content-Security-Policy makes "no external resources" a browser-enforced rule
rather than a convention.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"
PREVIEW_FILE = STATIC_DIR / "preview.html"
ASSETS_DIR = STATIC_DIR / "assets"

CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)

# Browsers refuse ES modules served with a non-JavaScript type, and some platforms
# map ``.js`` to something else. Pin it.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


def _page(path: Path) -> FileResponse:
    return FileResponse(
        path,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Security-Policy": CONTENT_SECURITY_POLICY,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


def build_frontend_router() -> APIRouter:
    router = APIRouter()

    @router.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def entry_page() -> FileResponse:
        return _page(INDEX_FILE)

    # A static page with sample data for trying the board; it touches no game and no API.
    @router.api_route("/preview", methods=["GET", "HEAD"], include_in_schema=False)
    def preview_page() -> FileResponse:
        return _page(PREVIEW_FILE)

    return router


def mount_frontend(app: FastAPI) -> None:
    """Serve ``/assets``. Fails at start-up if the packaged files are missing."""

    app.include_router(build_frontend_router())
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")
