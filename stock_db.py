"""
stock_db.py - Consultas read-only para stock POP/WMS.

No registra movimientos ni modifica stock. Se usa para endpoints admin.
"""

from __future__ import annotations

from typing import Any, Callable

CLIENTE_ID_DEFAULT = 2
DEPOSITO_ID_DEFAULT = 1


def _db_query_default(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    import auth

    return auth.db_query(sql, params)


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _int(value: Any) -> int:
    return int(value or 0)


def _row_stock(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "producto_id": str(row.get("producto_id") or ""),
        "deposito_id": row.get("deposito_id"),
        "deposito_nombre": _clean_text(row.get("deposito_nombre")),
        "deposito_codigo": _clean_text(row.get("deposito_codigo")),
        "depositos_count": _int(row.get("depositos_count")),
        "codigo_externo": _clean_text(row.get("codigo_externo")),
        "sku_interno": _clean_text(row.get("sku_interno")),
        "sulg_articulo_id": row.get("sulg_articulo_id"),
        "descripcion": _clean_text(row.get("descripcion")),
        "marca": _clean_text(row.get("marca")),
        "tipo": _clean_text(row.get("tipo")),
        "categoria": _clean_text(row.get("categoria")),
        "rubro": _clean_text(row.get("rubro")),
        "subrubro": _clean_text(row.get("subrubro") or row.get("sub_rubro")),
        "medidas": _clean_text(row.get("medidas") or row.get("dimensiones")),
        "canal": _clean_text(row.get("canal")),
        "unidad": _clean_text(row.get("unidad")) or "Unidades",
        "activo": bool(row.get("activo", True)),
        "estado_producto": _clean_text(row.get("estado_producto")) or "ACTIVO",
        "origen_codigo": _clean_text(row.get("origen_codigo")) or "INTERNO_DREAMCO",
        "foto_url": _clean_text(row.get("foto_url")),
        "foto_ext": _clean_text(row.get("foto_ext")),
        "stock_total": _int(row.get("stock_total")),
        "stock_reservado": _int(row.get("stock_reservado")),
        "stock_disponible": _int(row.get("stock_disponible")),
        "fecha_ingreso": _clean_text(row.get("fecha_ingreso")),
        "actualizado_en": row.get("actualizado_en"),
    }


def _row_movimiento(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row.get("id") or ""),
        "deposito_id": row.get("deposito_id"),
        "deposito_nombre": _clean_text(row.get("deposito_nombre")),
        "deposito_codigo": _clean_text(row.get("deposito_codigo")),
        "codigo_externo": _clean_text(row.get("codigo_externo")),
        "descripcion": _clean_text(row.get("descripcion")),
        "tipo_movimiento": _clean_text(row.get("tipo_movimiento")),
        "cantidad": _int(row.get("cantidad")),
        "motivo": _clean_text(row.get("motivo")),
        "usuario": _clean_text(row.get("usuario")),
        "fecha": row.get("fecha"),
        "pedido_ref": _clean_text(row.get("pedido_ref")),
        "referencia_externa": _clean_text(row.get("referencia_externa")),
        "stock_total_antes": _int(row.get("stock_total_antes")),
        "stock_total_despues": _int(row.get("stock_total_despues")),
        "stock_reservado_antes": _int(row.get("stock_reservado_antes")),
        "stock_reservado_despues": _int(row.get("stock_reservado_despues")),
    }


def listar_depositos(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    solo_activos: bool = True,
    db_query: Callable[[str, tuple], list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    db_query = db_query or _db_query_default
    where = ["cliente_id = %s"]
    if solo_activos:
        where.append("activo = true")

    rows = db_query(
        f"""
        SELECT id, nombre, codigo, activo
        FROM depositos
        WHERE {" AND ".join(where)}
        ORDER BY id
        """,
        (cliente_id,),
    )
    return [
        {
            "id": _int(row.get("id")),
            "nombre": _clean_text(row.get("nombre")),
            "codigo": _clean_text(row.get("codigo")),
            "activo": bool(row.get("activo", True)),
        }
        for row in rows
    ]


def listar_stock(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int | None = DEPOSITO_ID_DEFAULT,
    consolidado: bool = False,
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    marca: str | None = None,
    tipo: str | None = None,
    canal: str | None = None,
    solo_disponible: bool = False,
    db_query: Callable[[str, tuple], list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    db_query = db_query or _db_query_default

    where = ["s.cliente_id = %s"]
    params: list[Any] = [cliente_id]
    if not consolidado:
        where.append("s.deposito_id = %s")
        params.append(deposito_id if deposito_id is not None else DEPOSITO_ID_DEFAULT)

    q = _clean_text(q)
    if q:
        where.append("(lower(p.codigo_externo) LIKE lower(%s) OR lower(p.descripcion) LIKE lower(%s))")
        like = f"%{q}%"
        params.extend([like, like])

    marca = _clean_text(marca)
    if marca:
        where.append("lower(p.marca) = lower(%s)")
        params.append(marca)

    tipo = _clean_text(tipo)
    if tipo:
        where.append("lower(p.tipo) = lower(%s)")
        params.append(tipo)

    canal = _clean_text(canal)
    if canal:
        where.append("lower(p.canal) = lower(%s)")
        params.append(canal)

    if solo_disponible:
        where.append("s.stock_disponible > 0")

    params.extend([limit, offset])

    if consolidado:
        rows = db_query(
            f"""
            SELECT
                p.id::text AS producto_id,
                NULL::int AS deposito_id,
                'Consolidado' AS deposito_nombre,
                'CONSOLIDADO' AS deposito_codigo,
                COUNT(DISTINCT s.deposito_id) AS depositos_count,
                p.codigo_externo,
                p.sku_interno,
                p.sulg_articulo_id,
                p.descripcion,
                p.marca,
                p.tipo,
                p.categoria,
                p.rubro,
                p.subrubro,
                p.medidas,
                p.canal,
                p.unidad,
                p.activo,
                p.estado_producto,
                p.origen_codigo,
                COALESCE(NULLIF(p.foto_url, ''), NULLIF(p.metadata->>'foto_url', ''), '') AS foto_url,
                COALESCE(NULLIF(p.foto_ext, ''), NULLIF(p.metadata->>'foto_ext', ''), '') AS foto_ext,
                NULLIF(p.metadata->>'fecha_ingreso', '') AS fecha_ingreso,
                SUM(s.stock_total) AS stock_total,
                SUM(s.stock_reservado) AS stock_reservado,
                SUM(s.stock_disponible) AS stock_disponible,
                MAX(s.actualizado_en) AS actualizado_en
            FROM stock_actual s
            JOIN productos_pop p
                ON p.id = s.producto_id
               AND p.cliente_id = s.cliente_id
            WHERE {" AND ".join(where)}
            GROUP BY
                p.id, p.codigo_externo, p.sku_interno, p.sulg_articulo_id, p.descripcion,
                p.marca, p.tipo, p.categoria, p.rubro, p.subrubro, p.medidas,
                p.canal, p.unidad, p.activo,
                p.estado_producto, p.origen_codigo, p.foto_url, p.foto_ext, p.metadata
            ORDER BY p.codigo_externo
            LIMIT %s OFFSET %s
            """,
            tuple(params),
        )
        return [_row_stock(row) for row in rows]

    rows = db_query(
        f"""
        SELECT
            p.id::text AS producto_id,
            s.deposito_id,
            d.nombre AS deposito_nombre,
            d.codigo AS deposito_codigo,
            1 AS depositos_count,
            p.codigo_externo,
            p.sku_interno,
            p.sulg_articulo_id,
            p.descripcion,
            p.marca,
            p.tipo,
            p.categoria,
            p.rubro,
            p.subrubro,
            p.medidas,
            p.canal,
            p.unidad,
            p.activo,
            p.estado_producto,
            p.origen_codigo,
            COALESCE(NULLIF(p.foto_url, ''), NULLIF(p.metadata->>'foto_url', ''), '') AS foto_url,
            COALESCE(NULLIF(p.foto_ext, ''), NULLIF(p.metadata->>'foto_ext', ''), '') AS foto_ext,
            NULLIF(p.metadata->>'fecha_ingreso', '') AS fecha_ingreso,
            s.stock_total,
            s.stock_reservado,
            s.stock_disponible,
            s.actualizado_en
        FROM stock_actual s
        JOIN productos_pop p
            ON p.id = s.producto_id
           AND p.cliente_id = s.cliente_id
        LEFT JOIN depositos d
            ON d.id = s.deposito_id
           AND d.cliente_id = s.cliente_id
        WHERE {" AND ".join(where)}
        ORDER BY p.codigo_externo
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )
    return [_row_stock(row) for row in rows]


def listar_movimientos_producto(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int | None = DEPOSITO_ID_DEFAULT,
    codigo_externo: str,
    limit: int = 100,
    offset: int = 0,
    db_query: Callable[[str, tuple], list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    db_query = db_query or _db_query_default
    codigo = _clean_text(codigo_externo)
    where = ["m.cliente_id = %s", "p.codigo_externo = %s"]
    params: list[Any] = [cliente_id, codigo]
    if deposito_id is not None:
        where.insert(1, "m.deposito_id = %s")
        params.insert(1, deposito_id)
    params.extend([limit, offset])
    rows = db_query(
        f"""
        SELECT
            m.id::text AS id,
            m.deposito_id,
            d.nombre AS deposito_nombre,
            d.codigo AS deposito_codigo,
            p.codigo_externo,
            p.descripcion,
            m.tipo_movimiento,
            m.cantidad,
            m.motivo,
            m.usuario,
            m.fecha,
            m.pedido_ref,
            m.referencia_externa,
            m.stock_total_antes,
            m.stock_total_despues,
            m.stock_reservado_antes,
            m.stock_reservado_despues
        FROM movimientos_stock m
        JOIN productos_pop p
            ON p.id = m.producto_id
           AND p.cliente_id = m.cliente_id
        LEFT JOIN depositos d
            ON d.id = m.deposito_id
           AND d.cliente_id = m.cliente_id
        WHERE {" AND ".join(where)}
        ORDER BY m.fecha DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )
    return [_row_movimiento(row) for row in rows]
