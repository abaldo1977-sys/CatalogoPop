"""
importar_stock_inicial.py - Importador manual de stock.json al modelo WMS.

Lee el snapshot local generado por sulg_sync.py y carga productos_pop +
stock_actual. No ejecuta sulg_sync.py ni se conecta a servicios externos.
"""

from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

CLIENTE_ID_DEFAULT = 2
DEPOSITO_ID_DEFAULT = 1
STOCK_JSON_DEFAULT = Path("catalogo/public/data/stock.json")


def _as_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def leer_stock_json(path: str | Path = STOCK_JSON_DEFAULT) -> list[dict[str, Any]]:
    path = Path(path)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    items = data.get("items", data) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("stock_json_formato_invalido")
    return items


def normalizar_item_stock(item: dict[str, Any]) -> dict[str, Any] | None:
    codigo = _clean_text(item.get("c"))
    if not codigo:
        return None

    return {
        "codigo_externo": codigo,
        "sulg_articulo_id": _as_int(item.get("id")) or None,
        "descripcion": _clean_text(item.get("d")),
        "marca": _clean_text(item.get("m")),
        "tipo": _clean_text(item.get("t")),
        "categoria": _clean_text(item.get("g")),
        "rubro": _clean_text(item.get("r")),
        "subrubro": _clean_text(item.get("b")),
        "medidas": _clean_text(item.get("x")),
        "canal": _clean_text(item.get("k")),
        "unidad": _clean_text(item.get("u")) or "Unidades",
        "stock_total": max(_as_int(item.get("s")), 0),
        "metadata": {
            "rubro": _clean_text(item.get("r")),
            "medidas": _clean_text(item.get("x")),
            "fecha_ingreso": _clean_text(item.get("n")),
            "foto_url": _clean_text(item.get("f")),
            "foto_ext": _clean_text(item.get("e")),
            "stock_disponible_origen": max(_as_int(item.get("a")), 0),
        },
    }


def planificar_importacion(items: list[dict[str, Any]]) -> dict[str, Any]:
    validos = []
    omitidos = 0
    codigos_vistos = set()
    duplicados = 0

    for item in items:
        normalizado = normalizar_item_stock(item)
        if normalizado is None:
            omitidos += 1
            continue
        codigo = normalizado["codigo_externo"]
        if codigo in codigos_vistos:
            duplicados += 1
            continue
        codigos_vistos.add(codigo)
        validos.append(normalizado)

    return {
        "total_items": len(items),
        "items_validos": validos,
        "omitidos": omitidos,
        "duplicados": duplicados,
    }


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


def _upsert_producto(conn, *, cliente_id: int, item: dict[str, Any]) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO productos_pop (
                cliente_id, codigo_externo, sulg_articulo_id,
                descripcion, marca, tipo, categoria, rubro, subrubro, medidas, canal, unidad,
                foto_url, foto_ext, metadata,
                actualizado_en
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s,
                NOW()
            )
            ON CONFLICT (cliente_id, codigo_externo) DO UPDATE SET
                sulg_articulo_id = EXCLUDED.sulg_articulo_id,
                descripcion = EXCLUDED.descripcion,
                marca = EXCLUDED.marca,
                tipo = EXCLUDED.tipo,
                categoria = EXCLUDED.categoria,
                rubro = EXCLUDED.rubro,
                subrubro = EXCLUDED.subrubro,
                medidas = EXCLUDED.medidas,
                canal = EXCLUDED.canal,
                unidad = EXCLUDED.unidad,
                foto_url = EXCLUDED.foto_url,
                foto_ext = EXCLUDED.foto_ext,
                metadata = EXCLUDED.metadata,
                activo = true,
                actualizado_en = NOW()
            RETURNING id, codigo_externo
            """,
            (
                cliente_id,
                item["codigo_externo"],
                item["sulg_articulo_id"],
                item["descripcion"],
                item["marca"],
                item["tipo"],
                item["categoria"],
                item["rubro"],
                item["subrubro"],
                item["medidas"],
                item["canal"],
                item["unidad"],
                item["metadata"]["foto_url"],
                item["metadata"]["foto_ext"],
                json.dumps(item["metadata"], ensure_ascii=False),
            ),
        )
        return _fetchone(cur)


def _obtener_stock(conn, *, cliente_id: int, deposito_id: int, producto_id: str) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT stock_total, stock_reservado, stock_disponible
            FROM stock_actual
            WHERE cliente_id = %s AND deposito_id = %s AND producto_id = %s
            FOR UPDATE
            """,
            (cliente_id, deposito_id, producto_id),
        )
        return _fetchone(cur)


def _crear_stock(conn, *, cliente_id: int, deposito_id: int, producto_id: str, stock_total: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO stock_actual (
                cliente_id, deposito_id, producto_id,
                stock_total, stock_reservado, actualizado_en
            ) VALUES (
                %s, %s, %s,
                %s, 0, NOW()
            )
            RETURNING stock_total, stock_reservado, stock_disponible
            """,
            (cliente_id, deposito_id, producto_id, stock_total),
        )
        return _fetchone(cur)


def _actualizar_stock(conn, *, cliente_id: int, deposito_id: int, producto_id: str, stock_total: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE stock_actual
            SET stock_total = %s,
                actualizado_en = NOW()
            WHERE cliente_id = %s AND deposito_id = %s AND producto_id = %s
            RETURNING stock_total, stock_reservado, stock_disponible
            """,
            (stock_total, cliente_id, deposito_id, producto_id),
        )
        return _fetchone(cur)


def _sin_disponible_ausentes(
    conn,
    *,
    cliente_id: int,
    deposito_id: int,
    codigos_presentes: list[str],
) -> int:
    if not codigos_presentes:
        return 0
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE stock_actual s
            SET stock_total = s.stock_reservado,
                actualizado_en = NOW()
            FROM productos_pop p
            WHERE p.id = s.producto_id
              AND p.cliente_id = s.cliente_id
              AND s.cliente_id = %s
              AND s.deposito_id = %s
              AND NOT (p.codigo_externo = ANY(%s))
              AND s.stock_total <> s.stock_reservado
            """,
            (cliente_id, deposito_id, codigos_presentes),
        )
        return int(getattr(cur, "rowcount", 0) or 0)


def importar_items_stock(
    items: list[dict[str, Any]],
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int = DEPOSITO_ID_DEFAULT,
    dry_run: bool = True,
    conn: Any | None = None,
) -> dict[str, Any]:
    plan = planificar_importacion(items)
    resumen = {
        "dry_run": dry_run,
        "total_items": plan["total_items"],
        "items_validos": len(plan["items_validos"]),
        "omitidos": plan["omitidos"],
        "duplicados": plan["duplicados"],
        "productos_procesados": 0,
        "stock_creados": 0,
        "stock_actualizados": 0,
        "stock_sin_disponible_por_baja": 0,
    }

    if dry_run:
        return resumen

    if conn is None:
        import auth

        conn = auth.get_db()

    with _transaction(conn):
        for item in plan["items_validos"]:
            producto = _upsert_producto(conn, cliente_id=cliente_id, item=item)
            resumen["productos_procesados"] += 1

            stock = _obtener_stock(
                conn,
                cliente_id=cliente_id,
                deposito_id=deposito_id,
                producto_id=producto["id"],
            )

            if stock is None:
                _crear_stock(
                    conn,
                    cliente_id=cliente_id,
                    deposito_id=deposito_id,
                    producto_id=producto["id"],
                    stock_total=item["stock_total"],
                )
                resumen["stock_creados"] += 1
                continue

            stock_reservado = int(stock["stock_reservado"])
            if item["stock_total"] < stock_reservado:
                raise ValueError(
                    "stock_import_menor_a_reservado:"
                    f"{producto['codigo_externo']}:total={item['stock_total']}:reservado={stock_reservado}"
                )

            _actualizar_stock(
                conn,
                cliente_id=cliente_id,
                deposito_id=deposito_id,
                producto_id=producto["id"],
                stock_total=item["stock_total"],
            )
            resumen["stock_actualizados"] += 1

        resumen["stock_sin_disponible_por_baja"] = _sin_disponible_ausentes(
            conn,
            cliente_id=cliente_id,
            deposito_id=deposito_id,
            codigos_presentes=[item["codigo_externo"] for item in plan["items_validos"]],
        )

    return resumen


def importar_stock_json(
    *,
    path: str | Path = STOCK_JSON_DEFAULT,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int = DEPOSITO_ID_DEFAULT,
    dry_run: bool = True,
) -> dict[str, Any]:
    return importar_items_stock(
        leer_stock_json(path),
        cliente_id=cliente_id,
        deposito_id=deposito_id,
        dry_run=dry_run,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa stock.json al modelo WMS liviano.")
    parser.add_argument("--path", default=str(STOCK_JSON_DEFAULT), help="Ruta al stock.json local.")
    parser.add_argument("--cliente-id", type=int, default=CLIENTE_ID_DEFAULT)
    parser.add_argument("--deposito-id", type=int, default=DEPOSITO_ID_DEFAULT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Valida y resume sin escribir DB.")
    mode.add_argument("--apply", action="store_true", help="Aplica cambios en DB.")

    args = parser.parse_args()
    dry_run = not args.apply
    resumen = importar_stock_json(
        path=args.path,
        cliente_id=args.cliente_id,
        deposito_id=args.deposito_id,
        dry_run=dry_run,
    )

    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
