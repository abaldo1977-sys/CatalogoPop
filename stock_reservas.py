"""
stock_reservas.py - Reservas de stock vinculadas a pedidos POP.

Centraliza RESERVA y LIBERACION_RESERVA para que pedidos y stock queden
trazables por el mismo pedido_ref.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import stock_movimientos

CLIENTE_ID_DEFAULT = 2


@contextmanager
def _transaction(conn):
    if hasattr(conn, "transaction"):
        with conn.transaction():
            yield
        return

    try:
        yield
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _clean_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for item in items or []:
        codigo = str(item.get("c") or item.get("codigo_externo") or "").strip()
        qty = int(item.get("qty") or item.get("cantidad") or 0)
        if not codigo:
            raise ValueError("producto_requerido")
        if qty <= 0:
            raise ValueError("cantidad_invalida")
        cleaned.append({"codigo": codigo, "qty": qty})
    if not cleaned:
        raise ValueError("pedido_sin_items")
    return cleaned


def reservar_pedido(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    pedido_ref: str,
    items: list[dict[str, Any]],
    usuario: str,
    conn: Any,
    actor_user: dict | None = None,
    request: Any | None = None,
) -> dict[str, Any]:
    pedido_ref = str(pedido_ref or "").strip()
    if not pedido_ref:
        raise ValueError("pedido_ref_requerido")

    movimientos = []
    clean = _clean_items(items)
    with _transaction(conn):
        for item in clean:
            movimientos.append(stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=cliente_id,
                deposito_id=int(deposito_id),
                producto_codigo=item["codigo"],
                tipo_movimiento="RESERVA",
                cantidad=item["qty"],
                motivo=f"Reserva pedido {pedido_ref}",
                usuario=usuario,
                pedido_ref=pedido_ref,
                referencia_externa="pedido_reserva",
                metadata={"source": "pedido", "pedido_ref": pedido_ref},
                actor_user=actor_user,
                request=request,
            ))
    return {"ok": True, "reserva_estado": "reservado", "movimientos": movimientos}


def consumir_reserva_pedido(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    pedido_ref: str,
    items: list[dict[str, Any]],
    usuario: str,
    motivo: str,
    conn: Any,
    actor_user: dict | None = None,
    request: Any | None = None,
) -> dict[str, Any]:
    """
    Despacho fisico: convierte la reserva en SALIDA. Reduce stock_total y
    stock_reservado por la misma cantidad (no toca stock_disponible). Se usa
    cuando el operador del deposito confirma que el pedido salio.
    """
    pedido_ref = str(pedido_ref or "").strip()
    if not pedido_ref:
        raise ValueError("pedido_ref_requerido")

    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("motivo_obligatorio")

    movimientos = []
    clean = _clean_items(items)
    with _transaction(conn):
        for item in clean:
            movimientos.append(stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=cliente_id,
                deposito_id=int(deposito_id),
                producto_codigo=item["codigo"],
                tipo_movimiento="SALIDA",
                cantidad=item["qty"],
                motivo=motivo,
                usuario=usuario,
                pedido_ref=pedido_ref,
                referencia_externa="pedido_despacho",
                metadata={"source": "pedido", "pedido_ref": pedido_ref},
                actor_user=actor_user,
                request=request,
                desde_reserva=True,
            ))
    return {"ok": True, "reserva_estado": "consumido", "movimientos": movimientos}


def liberar_reserva_pedido(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    pedido_ref: str,
    items: list[dict[str, Any]],
    usuario: str,
    motivo: str,
    conn: Any,
    actor_user: dict | None = None,
    request: Any | None = None,
) -> dict[str, Any]:
    pedido_ref = str(pedido_ref or "").strip()
    if not pedido_ref:
        raise ValueError("pedido_ref_requerido")

    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("motivo_obligatorio")

    movimientos = []
    clean = _clean_items(items)
    with _transaction(conn):
        for item in clean:
            movimientos.append(stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=cliente_id,
                deposito_id=int(deposito_id),
                producto_codigo=item["codigo"],
                tipo_movimiento="LIBERACION_RESERVA",
                cantidad=item["qty"],
                motivo=motivo,
                usuario=usuario,
                pedido_ref=pedido_ref,
                referencia_externa="pedido_liberacion_reserva",
                metadata={"source": "pedido", "pedido_ref": pedido_ref},
                actor_user=actor_user,
                request=request,
            ))
    return {"ok": True, "reserva_estado": "liberado", "movimientos": movimientos}
