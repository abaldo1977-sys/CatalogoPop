from __future__ import annotations

import os
from collections.abc import Mapping


DEFAULT_WORKFLOW_LINK_TTL_SECONDS = 24 * 60 * 60
DREAMCO_PAGES_ORIGIN_REGEX = r"^https://([a-z0-9-]+\.)?dreamco-pop-catalogo\.pages\.dev$"


def _is_production_env(environ: Mapping[str, str] | None = None) -> bool:
    env = environ or os.environ
    return bool(env.get("PORT") or str(env.get("ENV", "")).lower() in {"prod", "production"})


def workflow_link_ttl_seconds(environ: Mapping[str, str] | None = None) -> int:
    env = environ or os.environ
    raw = str(env.get("WORKFLOW_LINK_TTL_SECONDS", "")).strip()
    if not raw:
        return DEFAULT_WORKFLOW_LINK_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_WORKFLOW_LINK_TTL_SECONDS
    return value if value > 0 else DEFAULT_WORKFLOW_LINK_TTL_SECONDS


def fastapi_app_kwargs(environ: Mapping[str, str] | None = None) -> dict:
    kwargs = {"title": "Dreamco POP - Pedidos", "version": "1.0.0"}
    if _is_production_env(environ):
        kwargs.update({"docs_url": None, "redoc_url": None, "openapi_url": None})
    return kwargs


def cors_config(environ: Mapping[str, str] | None = None) -> dict:
    env = environ or os.environ
    origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    frontend_url = str(env.get("FRONTEND_URL", "")).strip()
    if frontend_url:
        origins.append(frontend_url)

    frontend_regex = str(env.get("FRONTEND_URL_REGEX", "")).strip() or DREAMCO_PAGES_ORIGIN_REGEX
    return {
        "allow_origins": origins,
        "allow_origin_regex": frontend_regex,
        "allow_methods": ["POST", "GET", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["*"],
    }


def security_headers() -> dict[str, str]:
    csp = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self' https://dreamco-pop-backend.onrender.com http://127.0.0.1:5174; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self' https://dreamco-pop-backend.onrender.com http://localhost:5174 http://127.0.0.1:5174"
    )
    return {
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "X-Frame-Options": "DENY",
    }
