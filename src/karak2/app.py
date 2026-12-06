"""Application factory.

No application object exists at import time. Every call to :func:`create_app`
builds an independent instance, so tests and multiple instances in one process
share no state. Run it with ``uvicorn karak2.app:create_app --factory`` or via
``karak2-server``.
"""

from __future__ import annotations

from fastapi import FastAPI

from karak2.core.deployment import DeploymentConfig, load_deployment_config
from karak2.routers.ops import build_ops_router
from karak2.version import get_package_version


def create_app(config: DeploymentConfig | None = None) -> FastAPI:
    resolved = config if config is not None else load_deployment_config()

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
    app.include_router(build_ops_router())
    return app
