"""
stock_transferencias.py - Transferencias atomicas entre depositos POP.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Callable

CLIENTE_ID_DEFAULT = 2


def _db_query_default(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    import auth

    return auth.db_query(sql, params)


def _fetchone(cur) -> dict[str, Any] | None:
    rows = cur.fetchall()
    return rows[0] if rows else None


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _int(value: Any) -> int:
    return int(value or 0)


def _row_transferencia(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row.get("id") or ""),
        "fecha": row.get("fecha"),
        "codigo_externo": _clean_text(row.get("codigo_externo")),
        "descripcion": _clean_text(row.get("descripcion")),
        "deposito_origen_id": _int(row.get("deposito_origen_id")),
        "deposito_origen_codigo": _clean_text(row.get("deposito_origen_codigo")),
        "deposito_origen_nombre": _clean_text(row.get("deposito_origen_nombre")),
        "deposito_destino_id": _int(row.get("deposito_destino_id")),
        "deposito_destino_codigo": _clean_text(row.get("deposito_destino_codigo")),
        "deposito_destino_nombre": _clean_text(row.get("deposito_destino_nombre")),
        "cantidad": _int(row.get("cantidad")),
        "motivo": _clean_text(row.get("motivo")),
        "usuario": _clean_text(row.get("usuario")),
    }


def listar_transferencias(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    producto_codigo: str | None = None,
    deposito_origen_id: int | None = None,
    deposito_destino_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
    db_query: Callable[[str, tuple], list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    db_query = db_query or _db_query_default
    where = ["t.cliente_id = %s"]
    params: list[Any] = [cliente_id]

    codigo = _clean_text(producto_codigo)
    if codigo:
        where.append("p.codigo_externo = %s")
        params.append(codigo)

    if deposito_origen_id:
        where.append("t.deposito_origen_id = %s")
        params.append(int(deposito_origen_id))

    if deposito_destino_id:
        where.append("t.deposito_destino_id = %s")
        params.append(int(deposito_destino_id))

    params.extend([limit, offset])
    rows = db_query(
        f"""
        SELECT
            t.id::text AS id,
            t.fecha,
            p.codigo_externo,
            p.descripcion,
            t.deposito_origen_id,
            d_origen.codigo AS deposito_origen_codigo,
            d_origen.nombre AS deposito_origen_nombre,
            t.deposito_destino_id,
            d_destino.codigo AS deposito_destino_codigo,
            d_destino.nombre AS deposito_destino_nombre,
            t.cantidad,
            t.motivo,
            t.usuario
        FROM transferencias_stock t
        JOIN productos_pop p
            ON p.id = t.producto_id
           AND p.cliente_id = t.cliente_id
        LEFT JOIN depositos d_origen
            ON d_origen.id = t.deposito_origen_id
           AND d_origen.cliente_id = t.cliente_id
        LEFT JOIN depositos d_destino
            ON d_destino.id = t.deposito_destino_id
           AND d_destino.cliente_id = t.cliente_id
        WHERE {" AND ".join(where)}
        ORDER BY t.fecha DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )
    return [_row_transferencia(row) for row in rows]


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


def _resolver_producto(conn, *, cliente_id: int, producto_codigo: str) -> dict[str, Any]:
    codigo = _clean_text(producto_codigo)
    if not codigo:
        raise ValueError("producto_requerido")
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, codigo_externo
            FROM productos_pop
            WHERE cliente_id = %s AND codigo_externo = %s
            """,
            (cliente_id, codigo),
        )
        row = _fetchone(cur)
    if not row:
        raise ValueError("producto_no_encontrado")
    return row


def _validar_deposito_activo(conn, *, cliente_id: int, deposito_id: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, codigo, nombre, activo
            FROM depositos
            WHERE cliente_id = %s AND id = %s
            """,
            (cliente_id, deposito_id),
        )
        row = _fetchone(cur)
    if not row:
        raise ValueError("deposito_no_encontrado")
    if not bool(row.get("activo", True)):
        raise ValueError("deposito_inactivo")
    return row


def _stock_for_update(conn, *, cliente_id: int, deposito_id: int, producto_id: str) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT stock_total, stock_reservado
            FROM stock_actual
            WHERE cliente_id = %s AND deposito_id = %s AND producto_id = %s
            FOR UPDATE
            """,
            (cliente_id, deposito_id, producto_id),
        )
        return _fetchone(cur)


def _ensure_stock_row(conn, *, cliente_id: int, deposito_id: int, producto_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO stock_actual (
                cliente_id, deposito_id, producto_id,
                stock_total, stock_reservado, actualizado_en
            ) VALUES (
                %s, %s, %s,
                0, 0, NOW()
            )
            ON CONFLICT (cliente_id, deposito_id, producto_id) DO NOTHING
            """,
            (cliente_id, deposito_id, producto_id),
        )


def _actualizar_stock(
    conn,
    *,
    cliente_id: int,
    deposito_id: int,
    producto_id: str,
    stock_total: int,
    stock_reservado: int,
) -> dict[str, Any]:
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
            (stock_total, stock_reservado, cliente_id, deposito_id, producto_id),
        )
        return _fetchone(cur) or {}


def _insertar_movimiento(
    conn,
    *,
    cliente_id: int,
    deposito_id: int,
    producto_id: str,
    tipo_movimiento: str,
    cantidad: int,
    motivo: str,
    usuario: str,
    transferencia_id: str,
    antes_total: int,
    despues_total: int,
    antes_reservado: int,
    despues_reservado: int,
    metadata: dict[str, Any],
) -> str:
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
                producto_id,
                tipo_movimiento,
                cantidad,
                motivo,
                usuario,
                transferencia_id,
                "transferencia",
                antes_total,
                despues_total,
                antes_reservado,
                despues_reservado,
                json.dumps(metadata, ensure_ascii=False),
            ),
        )
        row = _fetchone(cur) or {}
    return str(row.get("id") or "")


def transferir_stock(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    producto_codigo: str,
    deposito_origen_id: int,
    deposito_destino_id: int,
    cantidad: int,
    motivo: str,
    usuario: str,
    actor_user: dict | None = None,
    request: Any | None = None,
    conn: Any | None = None,
) -> dict[str, Any]:
    deposito_origen_id = int(deposito_origen_id or 0)
    deposito_destino_id = int(deposito_destino_id or 0)
    cantidad = int(cantidad or 0)
    motivo = _clean_text(motivo)
    usuario = _clean_text(usuario)

    if deposito_origen_id <= 0 or deposito_destino_id <= 0:
        raise ValueError("deposito_id_invalido")
    if deposito_origen_id == deposito_destino_id:
        raise ValueError("depositos_iguales")
    if cantidad <= 0:
        raise ValueError("cantidad_invalida")
    if not motivo:
        raise ValueError("motivo_obligatorio")
    if not usuario:
        raise ValueError("usuario_obligatorio")

    if conn is None:
        import auth

        conn = auth.get_db()

    with _transaction(conn):
        producto = _resolver_producto(conn, cliente_id=cliente_id, producto_codigo=producto_codigo)
        origen = _validar_deposito_activo(conn, cliente_id=cliente_id, deposito_id=deposito_origen_id)
        destino = _validar_deposito_activo(conn, cliente_id=cliente_id, deposito_id=deposito_destino_id)

        stock_origen = _stock_for_update(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_origen_id,
            producto_id=producto["id"],
        )
        if not stock_origen:
            raise ValueError("stock_origen_no_inicializado")

        _ensure_stock_row(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_destino_id,
            producto_id=producto["id"],
        )
        stock_destino = _stock_for_update(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_destino_id,
            producto_id=producto["id"],
        ) or {"stock_total": 0, "stock_reservado": 0}

        origen_total_antes = int(stock_origen["stock_total"])
        origen_reservado_antes = int(stock_origen["stock_reservado"])
        destino_total_antes = int(stock_destino["stock_total"])
        destino_reservado_antes = int(stock_destino["stock_reservado"])

        disponible_origen = origen_total_antes - origen_reservado_antes
        if disponible_origen < cantidad:
            raise ValueError("stock_insuficiente")

        origen_total_despues = origen_total_antes - cantidad
        destino_total_despues = destino_total_antes + cantidad

        stock_origen_final = _actualizar_stock(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_origen_id,
            producto_id=producto["id"],
            stock_total=origen_total_despues,
            stock_reservado=origen_reservado_antes,
        )
        stock_destino_final = _actualizar_stock(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_destino_id,
            producto_id=producto["id"],
            stock_total=destino_total_despues,
            stock_reservado=destino_reservado_antes,
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO transferencias_stock (
                    cliente_id, producto_id, deposito_origen_id, deposito_destino_id,
                    cantidad, motivo, usuario, metadata
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                RETURNING id
                """,
                (
                    cliente_id,
                    producto["id"],
                    deposito_origen_id,
                    deposito_destino_id,
                    cantidad,
                    motivo,
                    usuario,
                    json.dumps({"source": "admin_stock_transferencia"}, ensure_ascii=False),
                ),
            )
            transferencia_id = str((_fetchone(cur) or {}).get("id") or "")

        metadata = {
            "source": "admin_stock_transferencia",
            "transferencia_id": transferencia_id,
            "deposito_origen_id": deposito_origen_id,
            "deposito_destino_id": deposito_destino_id,
        }
        movimiento_salida_id = _insertar_movimiento(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_origen_id,
            producto_id=producto["id"],
            tipo_movimiento="SALIDA",
            cantidad=cantidad,
            motivo=motivo,
            usuario=usuario,
            transferencia_id=transferencia_id,
            antes_total=origen_total_antes,
            despues_total=origen_total_despues,
            antes_reservado=origen_reservado_antes,
            despues_reservado=origen_reservado_antes,
            metadata=metadata,
        )
        movimiento_entrada_id = _insertar_movimiento(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_destino_id,
            producto_id=producto["id"],
            tipo_movimiento="ENTRADA",
            cantidad=cantidad,
            motivo=motivo,
            usuario=usuario,
            transferencia_id=transferencia_id,
            antes_total=destino_total_antes,
            despues_total=destino_total_despues,
            antes_reservado=destino_reservado_antes,
            despues_reservado=destino_reservado_antes,
            metadata=metadata,
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE transferencias_stock
                SET movimiento_salida_id = %s,
                    movimiento_entrada_id = %s
                WHERE id = %s
                """,
                (movimiento_salida_id, movimiento_entrada_id, transferencia_id),
            )

    try:
        import audit_log

        audit_log.registrar_audit_event(
            "stock.transferred",
            actor_user=actor_user,
            actor_mail=usuario,
            request=request,
            entity_type="stock_transferencia",
            entity_id=transferencia_id,
            entity_ref=producto.get("codigo_externo", ""),
            reason=motivo,
            metadata={
                "codigo_externo": producto.get("codigo_externo", ""),
                "qty": cantidad,
                "deposito_origen": origen.get("codigo", ""),
                "deposito_destino": destino.get("codigo", ""),
            },
        )
    except Exception:
        pass

    return {
        "ok": True,
        "transferencia_id": transferencia_id,
        "codigo_externo": producto.get("codigo_externo", ""),
        "deposito_origen_id": deposito_origen_id,
        "deposito_destino_id": deposito_destino_id,
        "cantidad": cantidad,
        "movimiento_salida_id": movimiento_salida_id,
        "movimiento_entrada_id": movimiento_entrada_id,
        "stock_origen": {
            "stock_total": int(stock_origen_final.get("stock_total") or 0),
            "stock_reservado": int(stock_origen_final.get("stock_reservado") or 0),
            "stock_disponible": int(stock_origen_final.get("stock_disponible") or 0),
        },
        "stock_destino": {
            "stock_total": int(stock_destino_final.get("stock_total") or 0),
            "stock_reservado": int(stock_destino_final.get("stock_reservado") or 0),
            "stock_disponible": int(stock_destino_final.get("stock_disponible") or 0),
        },
    }
