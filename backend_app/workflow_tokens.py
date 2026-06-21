from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone


DEFAULT_TTL_SECONDS = 72 * 60 * 60


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _secret(secret: str | None = None) -> str:
    value = (secret or os.environ.get("WORKFLOW_LINK_SECRET") or os.environ.get("JWT_SECRET") or "").strip()
    if not value:
        raise RuntimeError("Falta WORKFLOW_LINK_SECRET o JWT_SECRET para firmar links de workflow.")
    return value


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + padding).encode("ascii"))


def create_workflow_token(
    action: str,
    pedido_id: str,
    *,
    secret: str | None = None,
    now: datetime | None = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> str:
    issued_at = now or _now_utc()
    expires_at = issued_at + timedelta(seconds=ttl_seconds)
    payload = {
        "a": action,
        "p": pedido_id,
        "e": int(expires_at.timestamp()),
    }
    payload_raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(_secret(secret).encode("utf-8"), payload_raw, hashlib.sha256).digest()
    return f"{_b64url_encode(payload_raw)}.{_b64url_encode(sig)}"


def verify_workflow_token(
    token: str,
    action: str,
    pedido_id: str,
    *,
    secret: str | None = None,
    now: datetime | None = None,
) -> tuple[bool, str]:
    if not token or "." not in token:
        return False, "token invalido"

    payload_part, sig_part = token.split(".", 1)
    try:
        payload_raw = _b64url_decode(payload_part)
        sig = _b64url_decode(sig_part)
        payload = json.loads(payload_raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return False, "token invalido"

    expected_sig = hmac.new(_secret(secret).encode("utf-8"), payload_raw, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expected_sig):
        return False, "firma invalida"
    if payload.get("a") != action:
        return False, "accion invalida"
    if payload.get("p") != pedido_id:
        return False, "pedido invalido"

    current_ts = int((now or _now_utc()).timestamp())
    if int(payload.get("e") or 0) < current_ts:
        return False, "token expirado"

    return True, ""
