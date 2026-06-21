"""
migrate_pedidos_to_db.py — Importa los JSONs historicos de data/pedidos/
a la tabla `pedidos` en Supabase.

Uso:
    python migrate_pedidos_to_db.py          # dry-run (lista lo que haria, sin insertar)
    python migrate_pedidos_to_db.py --apply  # ejecuta los inserts de verdad

Idempotente: usa ON CONFLICT (pedido_id) en pedidos_db.guardar_pedido.

Solo se corre una vez (o las veces que necesites despues de re-hacer la tabla).
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import pedidos_db  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("migrate")

PEDIDOS_DIR = Path(__file__).parent / "data" / "pedidos"


def infer_pedido_id(path: Path, data: dict) -> str:
    """Si el JSON no trae pedido_id explicito, usar el nombre del archivo sin .json."""
    return data.get("pedido_id") or path.stem


def normalizar(data: dict, path: Path) -> dict:
    """Adapta un backup viejo al shape que espera pedidos_db.guardar_pedido."""
    data = dict(data)  # copia
    data["pedido_id"] = infer_pedido_id(path, data)
    if not data.get("numero_pedido"):
        # Backups pre-Sprint no tenian numero_pedido: fabricar uno a partir del nombre.
        ts = path.stem.split("_", 1)[0]  # "20260422"
        if len(ts) == 8 and ts.isdigit():
            data["numero_pedido"] = f"{ts}-000"
        else:
            data["numero_pedido"] = "00000000-000"
    # Timestamps varios → creado_en
    if not data.get("creado_en"):
        data["creado_en"] = data.get("recibido_en") or data.get("timestamp") or ""
    # prefijo_evento viene con varios nombres en backups viejos.
    data["prefijo_evento"] = (
        data.get("prefijo_evento")
        or data.get("prefijo_evento_actual")
        or ("E" if data.get("editado_de") else "P")
    )
    data["estado"] = data.get("estado", "pendiente")
    return data


def main(apply: bool) -> int:
    if not PEDIDOS_DIR.exists():
        log.error(f"No existe {PEDIDOS_DIR}")
        return 1

    archivos = sorted(PEDIDOS_DIR.glob("*.json"))
    if not archivos:
        log.info("No hay JSONs en data/pedidos/ — nada que migrar.")
        return 0

    log.info(f"Encontrados {len(archivos)} pedidos en disco.")
    ok = 0
    fail = 0
    for path in archivos:
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            data = normalizar(raw, path)
        except Exception as e:
            log.error(f"  [SKIP] {path.name}: no pude parsear: {e}")
            fail += 1
            continue

        numero = data.get("numero_pedido", "?")
        cliente = data.get("cliente", "?")
        estado = data.get("estado", "pendiente")

        if not apply:
            log.info(f"  [DRY] {path.name} → pedido_id={data['pedido_id']} numero={numero} cliente={cliente!r} estado={estado}")
            ok += 1
            continue

        try:
            pedidos_db.guardar_pedido(data)
            # Si el estado no es pendiente, necesitamos setear los timestamps.
            if estado in ("aprobado", "rechazado", "editado"):
                mensaje = data.get(f"{estado}_mensaje", "")
                pedidos_db.actualizar_estado(data["pedido_id"], estado, mensaje)
            log.info(f"  [OK]  {path.name} → numero={numero} estado={estado}")
            ok += 1
        except Exception as e:
            log.error(f"  [ERR] {path.name}: {e}")
            fail += 1

    mode = "APPLIED" if apply else "DRY-RUN"
    log.info(f"--- {mode}: {ok} ok · {fail} fail · {len(archivos)} total ---")
    if not apply:
        log.info("Volvelo a correr con --apply para ejecutar los inserts de verdad.")
    return 0 if fail == 0 else 2


if __name__ == "__main__":
    apply = "--apply" in sys.argv
    sys.exit(main(apply))
