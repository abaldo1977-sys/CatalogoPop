"""
pedidos_db.py — Persistencia de pedidos en Supabase (Postgres).

Reemplaza el storage anterior basado en data/pedidos/*.json, que se
perdia en cada redeploy de Render (disco efimero). El JSON en disco
se mantiene como backup redundante, pero la fuente de verdad es la
tabla `pedidos` en Supabase.

El schema de la tabla esta en supabase_schema.sql (tabla 6).

Todas las queries reusan el singleton de conexion de auth.get_db()
para no multiplicar conexiones contra el Transaction Pooler.
"""

from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import auth

log = logging.getLogger("pedidos_db")


def _fetchone(cur) -> dict[str, Any] | None:
    rows = cur.fetchall()
    return rows[0] if rows else None


def _query_one(sql: str, params: tuple = (), conn: Any | None = None) -> dict[str, Any] | None:
    if conn is None:
        return auth.db_query_one(sql, params)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return _fetchone(cur)


@contextmanager
def transaction_conn():
    conn = auth.get_db()
    if hasattr(conn, "transaction"):
        with conn.transaction():
            yield conn
        return

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# ==================== WRITE ====================
def siguiente_numero_pedido(yyyymmdd: str) -> str:
    """
    Reserva y devuelve el siguiente numero publico para una fecha.

    El contador vive en DB y se incrementa con un UPSERT atomico, evitando
    duplicados cuando entran dos pedidos al mismo tiempo.
    """
    fecha = (yyyymmdd or "").strip()
    if not fecha:
        raise ValueError("Fecha requerida para numerar pedido")

    row = auth.db_query_one(
        """
        INSERT INTO pedido_counters (fecha, ultimo)
        VALUES (%s, 1)
        ON CONFLICT (fecha)
        DO UPDATE SET
            ultimo = pedido_counters.ultimo + 1,
            actualizado_en = NOW()
        RETURNING ultimo
        """,
        (fecha,),
    )
    ultimo = int((row or {}).get("ultimo", 0))
    if ultimo <= 0:
        raise RuntimeError("No se pudo reservar numero de pedido")
    return f"{fecha}-{ultimo:03d}"


def guardar_pedido(data: dict, conn: Any | None = None) -> dict:
    """
    Inserta un pedido. `data` tiene el shape del JSON de backup:
    keys: pedido_id, numero_pedido, cliente, notas, direccion,
          contacto_nombre, contacto_tel, dias_entrega, franja_desde,
          franja_hasta, solicitante_mail, solicitante_nombre,
          solicitante_tel, editado_de, prefijo_evento, items (list),
          estado, creado_en (opcional, default NOW()).

    Si `pedido_id` ya existe, hace UPSERT (idempotente para retries).
    Devuelve el row insertado.
    """
    items = data.get("items") or []
    total_u = sum(int(it.get("qty", 0)) for it in items)
    total_items = len(items)
    cliente_id = int(data.get("cliente_id") or 2)
    deposito_id = int(data.get("deposito_id") or 1)
    reserva_estado = (data.get("reserva_estado") or "sin_reserva").strip() or "sin_reserva"

    solicitante_mail = (data.get("solicitante_mail") or "").strip().lower()
    solicitante_user_id = None
    if solicitante_mail:
        u = _query_one("SELECT id FROM users WHERE lower(mail) = %s", (solicitante_mail,), conn=conn)
        if u:
            solicitante_user_id = u["id"]

    creado_en = data.get("creado_en") or data.get("timestamp")
    if isinstance(creado_en, str):
        try:
            creado_en = datetime.fromisoformat(creado_en.replace("Z", "+00:00"))
        except ValueError:
            creado_en = None

    sql = """
        INSERT INTO pedidos (
            pedido_id, numero_pedido, cliente_id, deposito_id, reserva_estado,
            cliente, notas,
            direccion, contacto_nombre, contacto_tel, dias_entrega,
            franja_desde, franja_hasta,
            solicitante_mail, solicitante_nombre, solicitante_tel, solicitante_user_id,
            editado_de, prefijo_evento,
            items, total_unidades, total_items,
            estado, creado_en
        ) VALUES (
            %s, %s, %s, %s, %s,
            %s, %s,
            %s, %s, %s, %s,
            %s, %s,
            %s, %s, %s, %s,
            %s, %s,
            %s::jsonb, %s, %s,
            %s, COALESCE(%s, NOW())
        )
        ON CONFLICT (pedido_id) DO UPDATE SET
            numero_pedido = EXCLUDED.numero_pedido,
            cliente_id = EXCLUDED.cliente_id,
            deposito_id = EXCLUDED.deposito_id,
            reserva_estado = EXCLUDED.reserva_estado,
            cliente = EXCLUDED.cliente,
            notas = EXCLUDED.notas,
            direccion = EXCLUDED.direccion,
            contacto_nombre = EXCLUDED.contacto_nombre,
            contacto_tel = EXCLUDED.contacto_tel,
            dias_entrega = EXCLUDED.dias_entrega,
            franja_desde = EXCLUDED.franja_desde,
            franja_hasta = EXCLUDED.franja_hasta,
            solicitante_mail = EXCLUDED.solicitante_mail,
            solicitante_nombre = EXCLUDED.solicitante_nombre,
            solicitante_tel = EXCLUDED.solicitante_tel,
            solicitante_user_id = EXCLUDED.solicitante_user_id,
            editado_de = EXCLUDED.editado_de,
            prefijo_evento = EXCLUDED.prefijo_evento,
            items = EXCLUDED.items,
            total_unidades = EXCLUDED.total_unidades,
            total_items = EXCLUDED.total_items
        RETURNING *
    """
    params = (
        data["pedido_id"], data["numero_pedido"], cliente_id, deposito_id, reserva_estado,
        data.get("cliente", ""), data.get("notas", ""),
        data.get("direccion", ""), data.get("contacto_nombre", ""), data.get("contacto_tel", ""), data.get("dias_entrega", ""),
        data.get("franja_desde", ""), data.get("franja_hasta", ""),
        solicitante_mail, data.get("solicitante_nombre", ""), data.get("solicitante_tel", ""), solicitante_user_id,
        data.get("editado_de", ""), data.get("prefijo_evento", "P"),
        json.dumps(items, ensure_ascii=False), total_u, total_items,
        data.get("estado", "pendiente"), creado_en,
    )
    row = _query_one(sql, params, conn=conn)
    log.info(f"[pedidos_db] guardado {data['pedido_id']} ({data.get('numero_pedido')}) estado={data.get('estado', 'pendiente')}")
    return row or {}


def actualizar_estado(pedido_id: str, estado: str, mensaje: str = "") -> dict | None:
    """
    Cambia el estado de un pedido. Setea el timestamp correspondiente.
    estado ∈ {'aprobado', 'rechazado', 'editado'}.
    Devuelve el row actualizado (o None si no existe).
    """
    col_ts = {
        "aprobado": "aprobado_en",
        "rechazado": "rechazado_en",
        "editado": "editado_en",
        "despachado": "despachado_en",
    }.get(estado)
    if not col_ts:
        raise ValueError(f"Estado invalido: {estado!r}")

    sql = f"""
        UPDATE pedidos
        SET estado = %s,
            estado_mensaje = %s,
            {col_ts} = NOW()
        WHERE pedido_id = %s
        RETURNING *
    """
    row = auth.db_query_one(sql, (estado, mensaje, pedido_id))
    if row:
        log.info(f"[pedidos_db] {pedido_id} -> {estado}")
    else:
        log.warning(f"[pedidos_db] actualizar_estado: pedido {pedido_id} no existe")
    return row


def actualizar_reserva_estado(pedido_id: str, reserva_estado: str, conn: Any | None = None) -> dict | None:
    estado = (reserva_estado or "").strip()
    if estado not in {"sin_reserva", "reservado", "liberado", "consumido"}:
        raise ValueError(f"Estado de reserva invalido: {reserva_estado!r}")

    sql = """
        UPDATE pedidos
        SET reserva_estado = %s
        WHERE pedido_id = %s
        RETURNING *
    """
    return _query_one(sql, (estado, pedido_id), conn=conn)


def marcar_despachado(pedido_id: str, despachado_por: str, mensaje: str = "",
                      conn: Any | None = None) -> dict | None:
    """
    Combina actualizar_estado('despachado') + persistir despachado_por en una sola
    query. estado_mensaje se sobreescribe si llega mensaje (ej: tracking, observacion).
    """
    sql = """
        UPDATE pedidos
        SET estado = 'despachado',
            estado_mensaje = COALESCE(NULLIF(%s, ''), estado_mensaje),
            despachado_por = %s,
            despachado_en = NOW()
        WHERE pedido_id = %s
        RETURNING *
    """
    row = _query_one(sql, (mensaje, despachado_por, pedido_id), conn=conn)
    if row:
        log.info(f"[pedidos_db] {pedido_id} -> despachado por {despachado_por}")
    else:
        log.warning(f"[pedidos_db] marcar_despachado: pedido {pedido_id} no existe")
    return row


# ==================== READ ====================
def buscar_por_pedido_id(pedido_id: str) -> dict | None:
    """Devuelve el pedido por su pedido_id (nombre de archivo sin .json)."""
    return auth.db_query_one(
        """
        SELECT p.*, d.codigo AS deposito_codigo, d.nombre AS deposito_nombre
        FROM pedidos p
        LEFT JOIN depositos d
            ON d.id = p.deposito_id
           AND d.cliente_id = p.cliente_id
        WHERE p.pedido_id = %s
        """,
        (pedido_id,),
    )


def buscar_por_numero(numero_pedido: str) -> dict | None:
    """Devuelve el pedido por su numero publico (YYYYMMDD-NNN)."""
    numero = (numero_pedido or "").strip()
    if not numero:
        return None
    return auth.db_query_one(
        """
        SELECT p.*, d.codigo AS deposito_codigo, d.nombre AS deposito_nombre
        FROM pedidos p
        LEFT JOIN depositos d
            ON d.id = p.deposito_id
           AND d.cliente_id = p.cliente_id
        WHERE p.numero_pedido = %s
        """,
        (numero,),
    )


def contar_pedidos_del_dia(yyyymmdd: str) -> int:
    """Cuenta pedidos creados en un dia (yyyymmdd) para numerar secuencialmente."""
    return (auth.db_query_one(
        "SELECT COUNT(*) AS n FROM pedidos WHERE to_char(creado_en, 'YYYYMMDD') = %s",
        (yyyymmdd,),
    ) or {"n": 0})["n"]


def listar(limit: int = 200, offset: int = 0, estado: str | None = None,
           solicitante_mail: str | None = None,
           deposito_id: int | None = None,
           deposito_ids: list[int] | None = None) -> list[dict]:
    """
    Listado para dashboards (admin u operador). Ordena por creado_en DESC.
    Filtros: estado, solicitante_mail, deposito_id (uno) o deposito_ids (scope
    multiple). Si pasan ambos, deposito_id gana.
    """
    where = []
    params: list[Any] = []
    if estado:
        where.append("p.estado = %s")
        params.append(estado)
    if solicitante_mail:
        where.append("lower(p.solicitante_mail) = %s")
        params.append(solicitante_mail.lower())
    if deposito_id:
        where.append("p.deposito_id = %s")
        params.append(int(deposito_id))
    elif deposito_ids:
        ids = [int(x) for x in deposito_ids if str(x).strip()]
        if ids:
            placeholders = ",".join(["%s"] * len(ids))
            where.append(f"p.deposito_id IN ({placeholders})")
            params.extend(ids)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    params.extend([limit, offset])

    sql = f"""
        SELECT p.*, d.codigo AS deposito_codigo, d.nombre AS deposito_nombre
        FROM pedidos p
        LEFT JOIN depositos d
            ON d.id = p.deposito_id
           AND d.cliente_id = p.cliente_id
        {where_sql}
        ORDER BY p.creado_en DESC
        LIMIT %s OFFSET %s
    """
    return auth.db_query(sql, tuple(params))


def pedido_row_a_dict_legacy(row: dict) -> dict:
    """
    Convierte un row de la tabla `pedidos` al shape del JSON de backup
    que espera el resto del backend (armar_html, modo EDITAR, etc).
    """
    if not row:
        return {}
    items = row.get("items") or []
    return {
        "pedido_id": row["pedido_id"],
        "numero_pedido": row["numero_pedido"],
        "cliente_id": int(row.get("cliente_id") or 2),
        "deposito_id": int(row.get("deposito_id") or 1),
        "deposito_codigo": row.get("deposito_codigo", ""),
        "deposito_nombre": row.get("deposito_nombre", ""),
        "reserva_estado": row.get("reserva_estado", "sin_reserva"),
        "cliente": row.get("cliente", ""),
        "notas": row.get("notas", ""),
        "direccion": row.get("direccion", ""),
        "contacto_nombre": row.get("contacto_nombre", ""),
        "contacto_tel": row.get("contacto_tel", ""),
        "dias_entrega": row.get("dias_entrega", ""),
        "franja_desde": row.get("franja_desde", ""),
        "franja_hasta": row.get("franja_hasta", ""),
        "solicitante_mail": row.get("solicitante_mail", ""),
        "solicitante_nombre": row.get("solicitante_nombre", ""),
        "solicitante_tel": row.get("solicitante_tel", ""),
        "editado_de": row.get("editado_de", ""),
        "prefijo_evento": row.get("prefijo_evento", "P"),
        "items": items,
        "estado": row.get("estado", "pendiente"),
        "estado_mensaje": row.get("estado_mensaje", ""),
        "creado_en": row["creado_en"].isoformat() if row.get("creado_en") else None,
        "aprobado_en": row["aprobado_en"].isoformat() if row.get("aprobado_en") else None,
        "rechazado_en": row["rechazado_en"].isoformat() if row.get("rechazado_en") else None,
        "editado_en": row["editado_en"].isoformat() if row.get("editado_en") else None,
        "despachado_en": row["despachado_en"].isoformat() if row.get("despachado_en") else None,
        "despachado_por": row.get("despachado_por", ""),
    }
