"""Application factory.

No application object exists at import time. Every call to :func:`create_app`
builds an independent instance, so tests and multiple instances in one process
share no state. Run it with ``uvicorn karak2.app:create_app --factory`` or via
``karak2-server``.

The factory fails closed: an unusable authentication setup stops it from
returning an application (see :mod:`karak2.auth`).
"""

from __future__ import annotations

from fastapi import FastAPI

from karak2.core.deployment import DeploymentConfig, load_deployment_config
from karak2.routers.artwork import mount_artwork
from karak2.routers.frontend import mount_frontend
from karak2.routers.games import build_games_router
from karak2.routers.ops import build_ops_router
from karak2.version import get_package_version
from karak2.web.errors import NoStoreMiddleware, install_error_handlers
from karak2.web.services import Services, build_services


def create_app(config: DeploymentConfig | None = None, *, services: Services | None = None) -> FastAPI:
    """Build an application.

    ``services`` lets a composition root or a test inject the registry, an
    application authenticator or a creation policy (see :func:`build_services`).
    """

    resolved = config if config is not None else load_deployment_config()
    wired = services if services is not None else build_services(resolved)

    app = FastAPI(
        title="Karak 2",
        version=get_package_version(),
        # The interactive documentation pages load assets from a public CDN,
        # which would break offline and LAN operation. The OpenAPI document
        # itself stays available.
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.config = resolved
    app.state.services = wired
    install_error_handlers(app)
    app.add_middleware(NoStoreMiddleware)
    app.include_router(build_ops_router())
    app.include_router(build_games_router())
    mount_artwork(app, resolved)
    mount_frontend(app)  # last: the API routes take precedence
    return app
