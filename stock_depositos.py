"""
stock_depositos.py - Gestion admin de depositos POP.

Centraliza validaciones y escrituras sobre depositos. No borra depositos:
solo crea, edita y activa/desactiva con controles de stock.
"""

from __future__ import annotations

import re
from typing import Any, Callable

CLIENTE_ID_DEFAULT = 2
DEPOSITO_ID_PRINCIPAL = 1
CODIGO_RE = re.compile(r"^[A-Z0-9_-]{2,30}$")


def _db_query_one_default(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    import auth

    return auth.db_query_one(sql, params)


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _row_deposito(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row.get("id") or 0),
        "nombre": _clean_text(row.get("nombre")),
        "codigo": _clean_text(row.get("codigo")),
        "activo": bool(row.get("activo", True)),
    }


def _validar_nombre(nombre: str) -> str:
    nombre = _clean_text(nombre)
    if len(nombre) < 3:
        raise ValueError("deposito_nombre_invalido")
    if len(nombre) > 80:
        raise ValueError("deposito_nombre_muy_largo")
    return nombre


def _validar_codigo(codigo: str) -> str:
    codigo = _clean_text(codigo).upper()
    if not CODIGO_RE.match(codigo):
        raise ValueError("deposito_codigo_invalido")
    return codigo


def crear_deposito(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    nombre: str,
    codigo: str,
    db_query_one: Callable[[str, tuple], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    db_query_one = db_query_one or _db_query_one_default
    nombre = _validar_nombre(nombre)
    codigo = _validar_codigo(codigo)

    existente = db_query_one(
        """
        SELECT id
        FROM depositos
        WHERE cliente_id = %s AND upper(codigo) = upper(%s)
        """,
        (cliente_id, codigo),
    )
    if existente:
        raise ValueError("deposito_codigo_duplicado")

    row = db_query_one(
        """
        INSERT INTO depositos (cliente_id, nombre, codigo)
        VALUES (%s, %s, %s)
        RETURNING id, nombre, codigo, activo
        """,
        (cliente_id, nombre, codigo),
    )
    return _row_deposito(row or {})


def actualizar_deposito(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    nombre: str,
    codigo: str,
    activo: bool,
    db_query_one: Callable[[str, tuple], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    db_query_one = db_query_one or _db_query_one_default
    deposito_id = int(deposito_id or 0)
    if deposito_id <= 0:
        raise ValueError("deposito_id_invalido")

    nombre = _validar_nombre(nombre)
    codigo = _validar_codigo(codigo)
    activo = bool(activo)

    actual = db_query_one(
        """
        SELECT id
        FROM depositos
        WHERE cliente_id = %s AND id = %s
        """,
        (cliente_id, deposito_id),
    )
    if not actual:
        raise ValueError("deposito_no_encontrado")

    duplicado = db_query_one(
        """
        SELECT id
        FROM depositos
        WHERE cliente_id = %s AND upper(codigo) = upper(%s) AND id <> %s
        """,
        (cliente_id, codigo, deposito_id),
    )
    if duplicado:
        raise ValueError("deposito_codigo_duplicado")

    if not activo:
        if deposito_id == DEPOSITO_ID_PRINCIPAL:
            raise ValueError("deposito_principal_no_desactivable")
        stock = db_query_one(
            """
            SELECT
                COALESCE(SUM(stock_total), 0) AS stock_total,
                COALESCE(SUM(stock_reservado), 0) AS stock_reservado
            FROM stock_actual
            WHERE cliente_id = %s AND deposito_id = %s
            """,
            (cliente_id, deposito_id),
        ) or {}
        if int(stock.get("stock_total") or 0) > 0 or int(stock.get("stock_reservado") or 0) > 0:
            raise ValueError("deposito_con_stock_no_desactivable")

    row = db_query_one(
        """
        UPDATE depositos
        SET nombre = %s,
            codigo = %s,
            activo = %s,
            actualizado_en = NOW()
        WHERE cliente_id = %s AND id = %s
        RETURNING id, nombre, codigo, activo
        """,
        (nombre, codigo, activo, cliente_id, deposito_id),
    )
    return _row_deposito(row or {})
