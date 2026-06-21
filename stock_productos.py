"""
stock_productos.py - Alta y edicion de productos POP/WMS.

Gestiona datos maestros de productos. No pisa stock_actual: si el alta trae
stock inicial, lo registra como movimiento ENTRADA.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any
import re
import unicodedata


CLIENTE_ID_DEFAULT = 2
DEPOSITO_ID_DEFAULT = 1
ESTADOS_PRODUCTO = {"BORRADOR", "ACTIVO", "INACTIVO"}
ORIGENES_CODIGO = {"PROVEEDOR_PEDEVE", "INTERNO_DREAMCO"}
FOTO_EXTS_PERMITIDAS = {"", "jpg", "jpeg", "png", "webp"}
CATEGORIAS_BASE = [
    "CUIDADO DE LA PIEL",
    "CUIDADO DEL CABELLO",
    "DETERGENTE EN POLVO",
    "DETERGENTE LÍQUIDO",
    "JABONES LIQUIDOS",
    "LAVAVAJILLAS",
    "PEQUEÑAS SUPERFICIES",
    "SIN ASIGNAR",
]
RUBROS_BASE = ["ESENCIA", "ESENCIA 700 ML", "SIN ASIGNAR", "ULTRA"]
SUBRUBROS_BASE = [
    "4000004644 THE CREATIVE GROUP S.A.",
    "ALICORP",
    "BASICOS LATAM",
    "CERVETTI",
    "DREAMCO",
    "FORMATO SA",
    "LILIANA FERNANDEZ",
    "LIPIN RAMIRO EZEQUIEL",
    "NEW BAG",
    "POYNT SRL",
    "SARASQUETA",
    "THE CREATIVE GROUP S.A.",
]
MOTIVOS_PRODUCTO_BASE = [
    "Alta producto",
    "Edicion datos maestros",
    "Correccion categoria/rubro",
    "Carga foto",
    "Correccion operativa",
]
PREFIJOS_MARCA = {
    "ACE": "ACE",
    "ARIEL": "ARI",
    "PLUSBELLE": "PLU",
    "ZORRO": "ZOR",
    "DREAMCO": "DRE",
}


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _fetchone(cur) -> dict[str, Any] | None:
    rows = cur.fetchall()
    return rows[0] if rows else None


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


def _row_producto(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "producto_id": str(row.get("producto_id") or row.get("id") or ""),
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
    }


def _validar_motivo(motivo: str) -> str:
    motivo = _clean_text(motivo)
    if not motivo:
        raise ValueError("motivo_obligatorio")
    return motivo


def _validar_codigo(codigo_externo: str) -> str:
    codigo = _clean_text(codigo_externo)
    if not codigo:
        raise ValueError("codigo_externo_obligatorio")
    return codigo


def _validar_descripcion(descripcion: str) -> str:
    descripcion = _clean_text(descripcion)
    if not descripcion:
        raise ValueError("descripcion_obligatoria")
    return descripcion


def _validar_estado(estado_producto: str, activo: bool) -> tuple[str, bool]:
    estado = _clean_text(estado_producto).upper() or "BORRADOR"
    if estado not in ESTADOS_PRODUCTO:
        raise ValueError("estado_producto_invalido")
    return estado, estado == "ACTIVO" and bool(activo)


def _validar_origen_codigo(origen_codigo: str) -> str:
    origen = _clean_text(origen_codigo).upper() or "INTERNO_DREAMCO"
    if origen == "PROVEEDOR_SULG":
        origen = "PROVEEDOR_PEDEVE"
    if origen not in ORIGENES_CODIGO:
        raise ValueError("origen_codigo_invalido")
    return origen


def _validar_sulg_articulo_id(value: Any) -> int | None:
    if value in (None, ""):
        return None
    sulg_id = int(value)
    if sulg_id <= 0:
        raise ValueError("sulg_articulo_id_invalido")
    return sulg_id


def _validar_foto_ext(foto_ext: str) -> str:
    ext = _clean_text(foto_ext).lower().lstrip(".")
    if ext not in FOTO_EXTS_PERMITIDAS:
        raise ValueError("foto_ext_invalida")
    return ext


def _normalizar_prefijo(value: str) -> str:
    value = _clean_text(value).upper()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"[^A-Z0-9]", "", value)
    return value[:3] or "POP"


def _prefijo_para(marca: str, tipo: str = "") -> str:
    marca_clean = _clean_text(marca).upper()
    if marca_clean in PREFIJOS_MARCA:
        return PREFIJOS_MARCA[marca_clean]
    return _normalizar_prefijo(marca_clean or tipo or "POP")


def listar_opciones_producto(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    db_query: Any | None = None,
) -> dict[str, Any]:
    if db_query is None:
        import auth

        db_query = auth.db_query

    rows = db_query(
        """
        SELECT
            COALESCE(NULLIF(trim(marca), ''), '') AS marca,
            COALESCE(NULLIF(trim(tipo), ''), '') AS tipo,
            COALESCE(NULLIF(trim(categoria), ''), '') AS categoria,
            COALESCE(NULLIF(trim(rubro), ''), '') AS rubro,
            COALESCE(NULLIF(trim(subrubro), ''), '') AS subrubro,
            COALESCE(NULLIF(trim(canal), ''), '') AS canal,
            COALESCE(NULLIF(trim(unidad), ''), '') AS unidad
        FROM productos_pop
        WHERE cliente_id = %s
        """,
        (cliente_id,),
    )

    def unique(key: str, base: list[str] | None = None) -> list[str]:
        values = {_clean_text(row.get(key)) for row in rows if _clean_text(row.get(key))}
        values.update(base or [])
        values = sorted({value for value in values if value})
        return values

    unidades = unique("unidad")
    if "Unidades" not in unidades:
        unidades.insert(0, "Unidades")

    return {
        "marcas": unique("marca"),
        "tipos": unique("tipo"),
        "categorias": unique("categoria", CATEGORIAS_BASE),
        "rubros": unique("rubro", RUBROS_BASE),
        "subrubros": unique("subrubro", SUBRUBROS_BASE),
        "canales": unique("canal"),
        "unidades": unidades,
        "estados": ["BORRADOR", "ACTIVO", "INACTIVO"],
        "motivos_producto": MOTIVOS_PRODUCTO_BASE,
    }


def sugerir_codigo_producto(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    marca: str = "",
    tipo: str = "",
    origen_codigo: str = "INTERNO_DREAMCO",
    db_query: Any | None = None,
) -> dict[str, str]:
    if db_query is None:
        import auth

        db_query = auth.db_query

    origen = _clean_text(origen_codigo).upper() or "INTERNO_DREAMCO"
    prefijo = _prefijo_para(marca, tipo)
    rows = db_query(
        """
        SELECT codigo_externo
        FROM productos_pop
        WHERE cliente_id = %s
          AND upper(codigo_externo) LIKE %s
        """,
        (cliente_id, f"{prefijo}%"),
    )
    max_num = 0
    pattern = re.compile(rf"^{re.escape(prefijo)}(\d+)$", re.IGNORECASE)
    for row in rows:
        match = pattern.match(_clean_text(row.get("codigo_externo")))
        if match:
            max_num = max(max_num, int(match.group(1)))

    return {
        "codigo_sugerido": f"{prefijo}{max_num + 1:04d}",
        "prefijo": prefijo,
        "origen_codigo": origen,
    }


def crear_producto_pop(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int = DEPOSITO_ID_DEFAULT,
    codigo_externo: str,
    descripcion: str,
    marca: str = "",
    tipo: str = "",
    categoria: str = "",
    rubro: str = "",
    subrubro: str = "",
    medidas: str = "",
    canal: str = "",
    unidad: str = "Unidades",
    activo: bool = True,
    estado_producto: str = "BORRADOR",
    origen_codigo: str = "INTERNO_DREAMCO",
    sku_interno: str = "",
    sulg_articulo_id: int | None = None,
    foto_url: str = "",
    foto_ext: str = "",
    stock_inicial: int = 0,
    motivo: str,
    usuario: str,
    actor_user: dict | None = None,
    request: Any | None = None,
    conn: Any | None = None,
) -> dict[str, Any]:
    codigo = _validar_codigo(codigo_externo)
    descripcion = _validar_descripcion(descripcion)
    motivo = _validar_motivo(motivo)
    estado_producto, activo = _validar_estado(estado_producto, activo)
    origen_codigo = _validar_origen_codigo(origen_codigo)
    sulg_articulo_id = _validar_sulg_articulo_id(sulg_articulo_id)
    foto_ext = _validar_foto_ext(foto_ext)
    usuario = _clean_text(usuario)
    if not usuario:
        raise ValueError("usuario_obligatorio")

    stock_inicial = int(stock_inicial or 0)
    if stock_inicial < 0:
        raise ValueError("stock_inicial_invalido")

    if conn is None:
        import auth

        conn = auth.get_db()

    with _transaction(conn):
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM productos_pop
                WHERE cliente_id = %s AND codigo_externo = %s
                """,
                (cliente_id, codigo),
            )
            if _fetchone(cur):
                raise ValueError("codigo_externo_duplicado")

        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO productos_pop (
                    cliente_id, codigo_externo, sku_interno, sulg_articulo_id, descripcion,
                    marca, tipo, categoria, rubro, subrubro, medidas, canal, unidad, activo,
                    estado_producto, origen_codigo, foto_url, foto_ext,
                    actualizado_en
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    NOW()
                )
                RETURNING id::text AS producto_id, codigo_externo, sku_interno, sulg_articulo_id,
                    descripcion, marca, tipo, categoria, rubro, subrubro, medidas, canal, unidad, activo,
                    estado_producto, origen_codigo, foto_url, foto_ext
                """,
                (
                    cliente_id,
                    codigo,
                    _clean_text(sku_interno),
                    sulg_articulo_id,
                    descripcion,
                    _clean_text(marca),
                    _clean_text(tipo),
                    _clean_text(categoria),
                    _clean_text(rubro),
                    _clean_text(subrubro),
                    _clean_text(medidas),
                    _clean_text(canal),
                    _clean_text(unidad) or "Unidades",
                    bool(activo),
                    estado_producto,
                    origen_codigo,
                    _clean_text(foto_url),
                    foto_ext,
                ),
            )
            producto = _fetchone(cur)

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
                (cliente_id, deposito_id, producto["producto_id"]),
            )

        movimiento = None
        if stock_inicial > 0:
            import stock_movimientos

            movimiento = stock_movimientos.registrar_movimiento_stock(
                cliente_id=cliente_id,
                deposito_id=deposito_id,
                producto_id=producto["producto_id"],
                tipo_movimiento="ENTRADA",
                cantidad=stock_inicial,
                motivo=motivo,
                usuario=usuario,
                referencia_externa="admin_producto_alta",
                metadata={"source": "admin_producto_alta"},
                actor_user=actor_user,
                request=request,
                conn=conn,
            )

    try:
        import audit_log

        audit_log.registrar_audit_event(
            "stock.product_created",
            actor_user=actor_user,
            actor_mail=usuario,
            request=request,
            entity_type="producto_pop",
            entity_id=producto["producto_id"],
            entity_ref=producto["codigo_externo"],
            reason=motivo,
            metadata={
                "codigo_externo": producto["codigo_externo"],
                "stock_inicial": stock_inicial,
                "activo": bool(activo),
                "estado_producto": estado_producto,
                "origen_codigo": origen_codigo,
                "sku_interno": _clean_text(sku_interno),
                "sulg_articulo_id": sulg_articulo_id,
                "categoria": _clean_text(categoria),
                "rubro": _clean_text(rubro),
                "subrubro": _clean_text(subrubro),
                "medidas": _clean_text(medidas),
            },
        )
    except Exception:
        pass

    return {
        "ok": True,
        "producto": _row_producto(producto),
        "movimiento": movimiento,
    }


def actualizar_producto_pop(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    codigo_externo: str,
    descripcion: str,
    marca: str = "",
    tipo: str = "",
    categoria: str = "",
    rubro: str = "",
    subrubro: str = "",
    medidas: str = "",
    canal: str = "",
    unidad: str = "Unidades",
    activo: bool = True,
    estado_producto: str = "BORRADOR",
    origen_codigo: str = "INTERNO_DREAMCO",
    sku_interno: str = "",
    sulg_articulo_id: int | None = None,
    foto_url: str = "",
    foto_ext: str = "",
    motivo: str,
    usuario: str,
    actor_user: dict | None = None,
    request: Any | None = None,
    conn: Any | None = None,
) -> dict[str, Any]:
    codigo = _validar_codigo(codigo_externo)
    descripcion = _validar_descripcion(descripcion)
    motivo = _validar_motivo(motivo)
    estado_producto, activo = _validar_estado(estado_producto, activo)
    origen_codigo = _validar_origen_codigo(origen_codigo)
    sulg_articulo_id = _validar_sulg_articulo_id(sulg_articulo_id)
    foto_ext = _validar_foto_ext(foto_ext)
    usuario = _clean_text(usuario)
    if not usuario:
        raise ValueError("usuario_obligatorio")

    if conn is None:
        import auth

        conn = auth.get_db()

    with _transaction(conn):
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE productos_pop
                SET descripcion = %s,
                    sku_interno = %s,
                    sulg_articulo_id = %s,
                    marca = %s,
                    tipo = %s,
                    categoria = %s,
                    rubro = %s,
                    subrubro = %s,
                    medidas = %s,
                    canal = %s,
                    unidad = %s,
                    activo = %s,
                    estado_producto = %s,
                    origen_codigo = %s,
                    foto_url = %s,
                    foto_ext = %s,
                    actualizado_en = NOW()
                WHERE cliente_id = %s
                  AND codigo_externo = %s
                RETURNING id::text AS producto_id, codigo_externo, sku_interno, sulg_articulo_id,
                    descripcion, marca, tipo, categoria, rubro, subrubro, medidas, canal, unidad, activo,
                    estado_producto, origen_codigo, foto_url, foto_ext
                """,
                (
                    descripcion,
                    _clean_text(sku_interno),
                    sulg_articulo_id,
                    _clean_text(marca),
                    _clean_text(tipo),
                    _clean_text(categoria),
                    _clean_text(rubro),
                    _clean_text(subrubro),
                    _clean_text(medidas),
                    _clean_text(canal),
                    _clean_text(unidad) or "Unidades",
                    bool(activo),
                    estado_producto,
                    origen_codigo,
                    _clean_text(foto_url),
                    foto_ext,
                    cliente_id,
                    codigo,
                ),
            )
            producto = _fetchone(cur)

        if not producto:
            raise ValueError("producto_no_encontrado")

    try:
        import audit_log

        audit_log.registrar_audit_event(
            "stock.product_updated",
            actor_user=actor_user,
            actor_mail=usuario,
            request=request,
            entity_type="producto_pop",
            entity_id=producto["producto_id"],
            entity_ref=producto["codigo_externo"],
            reason=motivo,
            metadata={
                "codigo_externo": producto["codigo_externo"],
                "activo": bool(activo),
                "estado_producto": estado_producto,
                "origen_codigo": origen_codigo,
                "sku_interno": _clean_text(sku_interno),
                "sulg_articulo_id": sulg_articulo_id,
                "categoria": _clean_text(categoria),
                "rubro": _clean_text(rubro),
                "subrubro": _clean_text(subrubro),
                "medidas": _clean_text(medidas),
            },
        )
    except Exception:
        pass

    return {
        "ok": True,
        "producto": _row_producto(producto),
    }
