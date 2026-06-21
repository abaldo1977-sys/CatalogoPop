"""
stock_movimientos.py - Helper base para movimientos de stock POP.

No esta conectado al flujo real de pedidos todavia. Expone una unidad
transaccional para actualizar stock_actual y registrar movimientos append-only.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any

TIPOS_MOVIMIENTO = {
    "ENTRADA",
    "AJUSTE_POSITIVO",
    "AJUSTE_NEGATIVO",
    "RESERVA",
    "LIBERACION_RESERVA",
    "SALIDA",
}


def _fetchone(cur) -> dict[str, Any] | None:
    rows = cur.fetchall()
    return rows[0] if rows else None


def _resolver_producto(conn, *, cliente_id: int, producto_id: str | None, producto_codigo: str | None) -> dict[str, Any]:
    if producto_id:
        sql = """
            SELECT id, codigo_externo
            FROM productos_pop
            WHERE cliente_id = %s AND id = %s
        """
        params = (cliente_id, producto_id)
    else:
        codigo = (producto_codigo or "").strip()
        if not codigo:
            raise ValueError("producto_requerido")
        sql = """
            SELECT id, codigo_externo
            FROM productos_pop
            WHERE cliente_id = %s AND codigo_externo = %s
        """
        params = (cliente_id, codigo)

    with conn.cursor() as cur:
        cur.execute(sql, params)
        producto = _fetchone(cur)

    if not producto:
        raise ValueError("producto_no_encontrado")
    return producto


def _calcular_stock(
    *,
    tipo_movimiento: str,
    cantidad: int,
    stock_total: int,
    stock_reservado: int,
    desde_reserva: bool,
) -> tuple[int, int]:
    nuevo_total = stock_total
    nuevo_reservado = stock_reservado
    disponible = stock_total - stock_reservado

    if tipo_movimiento in {"ENTRADA", "AJUSTE_POSITIVO"}:
        nuevo_total += cantidad
    elif tipo_movimiento == "AJUSTE_NEGATIVO":
        nuevo_total -= cantidad
    elif tipo_movimiento == "RESERVA":
        if disponible < cantidad:
            raise ValueError("stock_insuficiente")
        nuevo_reservado += cantidad
    elif tipo_movimiento == "LIBERACION_RESERVA":
        if stock_reservado < cantidad:
            raise ValueError("reserva_insuficiente")
        nuevo_reservado -= cantidad
    elif tipo_movimiento == "SALIDA":
        nuevo_total -= cantidad
        if desde_reserva:
            if stock_reservado < cantidad:
                raise ValueError("reserva_insuficiente")
            nuevo_reservado -= cantidad

    if nuevo_total < 0:
        raise ValueError("stock_insuficiente")
    if nuevo_reservado < 0:
        raise ValueError("reserva_insuficiente")
    if nuevo_reservado > nuevo_total:
        raise ValueError("stock_insuficiente")

    return nuevo_total, nuevo_reservado


def _audit_event_type(tipo_movimiento: str) -> str:
    if tipo_movimiento == "RESERVA":
        return "stock.reserved"
    if tipo_movimiento == "LIBERACION_RESERVA":
        return "stock.unreserved"
    if tipo_movimiento == "SALIDA":
        return "stock.dispatched"
    if tipo_movimiento == "ENTRADA":
        return "stock.entered"
    return "stock.adjusted"


@contextmanager
def _stock_transaction(conn):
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


def registrar_movimiento_stock(
    *,
    cliente_id: int,
    deposito_id: int,
    tipo_movimiento: str,
    cantidad: int,
    motivo: str,
    usuario: str,
    producto_id: str | None = None,
    producto_codigo: str | None = None,
    pedido_ref: str = "",
    referencia_externa: str = "",
    metadata: dict | None = None,
    actor_user: dict | None = None,
    request: Any | None = None,
    desde_reserva: bool = False,
    conn: Any | None = None,
) -> dict[str, Any]:
    tipo_movimiento = (tipo_movimiento or "").strip().upper()
    if tipo_movimiento not in TIPOS_MOVIMIENTO:
        raise ValueError("tipo_movimiento_invalido")
    if int(cantidad or 0) <= 0:
        raise ValueError("cantidad_invalida")

    motivo = (motivo or "").strip()
    if not motivo:
        raise ValueError("motivo_obligatorio")

    usuario = (usuario or "").strip()
    if not usuario:
        raise ValueError("usuario_obligatorio")

    if conn is None:
        import auth

        conn = auth.get_db()

    with _stock_transaction(conn):
        producto = _resolver_producto(
            conn,
            cliente_id=cliente_id,
            producto_id=producto_id,
            producto_codigo=producto_codigo,
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT stock_total, stock_reservado
                FROM stock_actual
                WHERE cliente_id = %s AND deposito_id = %s AND producto_id = %s
                FOR UPDATE
                """,
                (cliente_id, deposito_id, producto["id"]),
            )
            stock = _fetchone(cur)

        if not stock:
            raise ValueError("stock_no_inicializado")

        stock_total_antes = int(stock["stock_total"])
        stock_reservado_antes = int(stock["stock_reservado"])
        stock_total_despues, stock_reservado_despues = _calcular_stock(
            tipo_movimiento=tipo_movimiento,
            cantidad=int(cantidad),
            stock_total=stock_total_antes,
            stock_reservado=stock_reservado_antes,
            desde_reserva=desde_reserva,
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE stock_actual
                SET stock_total = %s,
                    stock_reservado = %s,
                    actualizado_en = NOW()
                WHERE cliente_id = %s AND deposito_id = %s AND producto_id = %s
                RETURNING stock_total, stock_reservado, stock_disponible
                """,
                (
                    stock_total_despues,
                    stock_reservado_despues,
                    cliente_id,
                    deposito_id,
                    producto["id"],
                ),
            )
            stock_actualizado = _fetchone(cur)

        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO movimientos_stock (
                    cliente_id, deposito_id, producto_id,
                    tipo_movimiento, cantidad, motivo, usuario,
                    pedido_ref, referencia_externa,
                    stock_total_antes, stock_total_despues,
                    stock_reservado_antes, stock_reservado_despues,
                    metadata
                ) VALUES (
                    %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s,
                    %s, %s,
                    %s, %s,
                    %s
                )
                RETURNING id
                """,
                (
                    cliente_id,
                    deposito_id,
                    producto["id"],
                    tipo_movimiento,
                    int(cantidad),
                    motivo,
                    usuario,
                    pedido_ref,
                    referencia_externa,
                    stock_total_antes,
                    stock_total_despues,
                    stock_reservado_antes,
                    stock_reservado_despues,
                    json.dumps(metadata or {}, ensure_ascii=False),
                ),
            )
            movimiento = _fetchone(cur)

        result = {
            "ok": True,
            "movimiento_id": str(movimiento["id"]),
            "producto_id": str(producto["id"]),
            "codigo_externo": producto.get("codigo_externo", ""),
            "stock_total": int(stock_actualizado["stock_total"]),
            "stock_reservado": int(stock_actualizado["stock_reservado"]),
            "stock_disponible": int(stock_actualizado["stock_disponible"]),
        }

    try:
        import audit_log

        audit_log.registrar_audit_event(
            _audit_event_type(tipo_movimiento),
            actor_user=actor_user,
            actor_mail=usuario,
            request=request,
            entity_type="stock",
            entity_id=str(producto["id"]),
            entity_ref=producto.get("codigo_externo", ""),
            reason=motivo,
            metadata={
                "codigo_externo": producto.get("codigo_externo", ""),
                "sku": producto.get("codigo_externo", ""),
                "qty": int(cantidad),
                "tipo_movimiento": tipo_movimiento,
                "warehouse": str(deposito_id),
                "pedido_ref": pedido_ref,
                "reason_code": referencia_externa,
            },
        )
    except Exception:
        pass

    return result
