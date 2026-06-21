"""
audit_log.py - Helper base para auditoria append-only.

El helper es best-effort: una falla al insertar auditoria no debe romper
el flujo principal de pedidos, auth o administracion.
"""

from __future__ import annotations

import json
import logging
from typing import Any

log = logging.getLogger("audit_log")

MAX_METADATA_STRING_LEN = 500
MAX_TEXT_FIELD_LEN = 1000

VALID_ACTION_STATUSES = {"success", "failed", "denied", "blocked", "info"}

AUDIT_METADATA_WHITELIST: dict[str, set[str]] = {
    "auth.register_started": {"mail_domain", "whitelist_found"},
    "auth.register_denied": {"mail_domain", "reason_code"},
    "auth.otp_sent": {"mail_domain", "expires_minutes"},
    "auth.otp_resent": {"mail_domain", "expires_minutes"},
    "auth.otp_verified": {"mail_domain"},
    "auth.otp_failed": {"mail_domain", "reason_code", "attempts"},
    "auth.login_success": {"mail_domain", "admin"},
    "auth.login_failed": {"mail_domain", "reason_code", "attempts_window"},
    "auth.login_rate_limited": {"mail_domain", "window_minutes", "max_attempts"},
    "auth.password_reset_requested": {"mail_domain"},
    "auth.password_reset_success": {"mail_domain"},
    "auth.password_reset_failed": {"mail_domain", "reason_code"},
    "pedido.created": {
        "numero_pedido",
        "cliente",
        "total_items",
        "total_unidades",
        "prefijo_evento",
        "editado_de",
    },
    "pedido.edited": {
        "numero_pedido",
        "editado_de",
        "original_pedido_id",
        "total_items",
        "total_unidades",
    },
    "pedido.original_replaced": {
        "numero_pedido_original",
        "numero_pedido_nuevo",
        "pedido_id_nuevo",
    },
    "pedido.edit_opened": {"numero_pedido", "estado"},
    "pedido.edit_blocked": {"numero_pedido", "estado", "reason_code"},
    "pedido.approved": {"numero_pedido", "estado_anterior", "estado_nuevo"},
    "pedido.rejected": {
        "numero_pedido",
        "estado_anterior",
        "estado_nuevo",
        "motivo_length",
    },
    "workflow.token_invalid": {"action", "reason_code"},
    "workflow.action_blocked": {"action", "numero_pedido", "estado", "reason_code"},
    "admin.pedidos_listed": {"estado_filter", "limit", "offset", "result_count"},
    "admin.pedido_viewed": {"numero_pedido", "pedido_id", "estado"},
    "sync.started": {"source", "cliente_id", "deposito_id"},
    "sync.finished": {
        "source",
        "rows_count",
        "photos_downloaded",
        "duration_seconds",
    },
    "sync.failed": {"source", "error_type", "step"},
    "stock.entered": {
        "codigo_externo",
        "sku",
        "qty",
        "tipo_movimiento",
        "warehouse",
        "pedido_ref",
        "reason_code",
    },
    "stock.reserved": {
        "codigo_externo",
        "sku",
        "qty",
        "tipo_movimiento",
        "pedido_ref",
        "warehouse",
        "reason_code",
    },
    "stock.unreserved": {
        "codigo_externo",
        "sku",
        "qty",
        "tipo_movimiento",
        "pedido_ref",
        "warehouse",
        "reason_code",
    },
    "stock.dispatched": {
        "codigo_externo",
        "sku",
        "qty",
        "tipo_movimiento",
        "pedido_ref",
        "warehouse",
        "reason_code",
    },
    "stock.returned": {
        "codigo_externo",
        "sku",
        "qty",
        "tipo_movimiento",
        "pedido_ref",
        "warehouse",
        "reason_code",
    },
    "stock.adjusted": {
        "codigo_externo",
        "sku",
        "qty",
        "qty_delta",
        "tipo_movimiento",
        "warehouse",
        "pedido_ref",
        "reason_code",
    },
    "stock.product_created": {
        "codigo_externo",
        "stock_inicial",
        "activo",
        "estado_producto",
        "origen_codigo",
    },
    "stock.product_updated": {
        "codigo_externo",
        "activo",
        "estado_producto",
        "origen_codigo",
    },
}


def _truncate(value: Any, max_len: int = MAX_TEXT_FIELD_LEN) -> str:
    return str(value or "")[:max_len]


def _metadata_value(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_METADATA_STRING_LEN]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:MAX_METADATA_STRING_LEN]


def sanitize_metadata(event_type: str, metadata: dict | None) -> dict:
    metadata = metadata or {}
    allowed = AUDIT_METADATA_WHITELIST.get(event_type, set())

    clean = {}
    for key in allowed:
        if key in metadata:
            clean[key] = _metadata_value(metadata[key])
    return clean


def _request_context(request: Any | None) -> tuple[str, str, str, str]:
    if request is None:
        return "", "", "", ""

    method = _truncate(getattr(request, "method", ""), 20)
    path = _truncate(getattr(getattr(request, "url", None), "path", ""), 500)

    headers = getattr(request, "headers", {}) or {}
    actor_ip = ""
    for header in ("x-forwarded-for", "x-real-ip"):
        value = headers.get(header) if hasattr(headers, "get") else ""
        if value:
            actor_ip = str(value).split(",")[0].strip()
            break
    if not actor_ip:
        actor_ip = getattr(getattr(request, "client", None), "host", "") or ""

    user_agent = headers.get("user-agent", "") if hasattr(headers, "get") else ""
    return method, path, _truncate(actor_ip, 100), _truncate(user_agent, 500)


def registrar_audit_event(
    event_type: str,
    *,
    action_status: str = "success",
    actor_user: dict | None = None,
    actor_mail: str = "",
    actor_role: str = "",
    request: Any | None = None,
    entity_type: str = "",
    entity_id: str = "",
    entity_ref: str = "",
    reason: str = "",
    correlation_id: str = "",
    metadata: dict | None = None,
) -> None:
    if action_status not in VALID_ACTION_STATUSES:
        action_status = "info"

    actor_user = actor_user or {}
    method, path, actor_ip, user_agent = _request_context(request)
    clean_metadata = sanitize_metadata(event_type, metadata)

    resolved_actor_mail = actor_mail or actor_user.get("mail", "") or ""
    resolved_actor_role = actor_role
    if not resolved_actor_role and actor_user:
        resolved_actor_role = "admin" if actor_user.get("admin") else "user"

    try:
        import auth

        auth.db_query(
            """
            INSERT INTO audit_log (
                event_type, action_status,
                actor_user_id, actor_mail, actor_role,
                actor_ip, user_agent,
                entity_type, entity_id, entity_ref,
                reason, correlation_id,
                request_method, request_path,
                metadata
            ) VALUES (
                %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s,
                %s
            )
            """,
            (
                _truncate(event_type, 200),
                action_status,
                actor_user.get("id"),
                _truncate(resolved_actor_mail, 320),
                _truncate(resolved_actor_role, 50),
                actor_ip,
                user_agent,
                _truncate(entity_type, 100),
                _truncate(entity_id, 200),
                _truncate(entity_ref, 200),
                _truncate(reason, 500),
                _truncate(correlation_id, 100),
                method,
                path,
                json.dumps(clean_metadata, ensure_ascii=False),
            ),
        )
    except Exception as exc:
        log.warning("[audit_log] no se pudo registrar evento %s: %s", event_type, exc)
