from __future__ import annotations

from fastapi import APIRouter


def build_ops_router() -> APIRouter:
    router = APIRouter(tags=["Karak2 - ops"])

    @router.get(
        "/api/health",
        summary="Health",
        description="Non-secret liveness check. Requires no credentials.",
    )
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "component": "karak2",
            "state_model": "process_local",
        }

    return router
