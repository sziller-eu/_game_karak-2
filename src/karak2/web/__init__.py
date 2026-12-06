"""HTTP translation layer: error envelope, dependency wiring and request/response schemas.

This is the only place that knows both the runtime and HTTP. The runtime stays
free of HTTP, and ``karak2.core`` / ``karak2.auth`` / ``karak2.policy`` stay
free of the runtime.
"""
