"""
backend.py — Endpoint HTTP para recibir pedidos del catalogo y enviarlos por mail.

Arranque en dev:
    python backend.py        # levanta uvicorn en http://127.0.0.1:5174

El catalogo (Vite en :5173) hace POST /api/pedido con:
    {
      "cliente": "Juan Perez",
      "notas": "urgente",
      "items": [ {"c": "ARI137", "d": "...", "m": "ARIEL", "t": "POP LIVIANO", "qty": 50}, ... ]
    }

Respuesta OK:
    200 {"status": "ok", "backup": "data/pedidos/...json", "items": 5}

Respuesta error:
    400 pedido invalido (vacio, falta cliente)
    502 backup guardado pero fallo el envio de mail

Cada pedido se guarda en data/pedidos/{timestamp}_{cliente_slug}.json como backup
antes de intentar el envio — si el SMTP falla, el pedido no se pierde.
"""

import os
import json
import logging
import re
import smtplib
import sys
from io import BytesIO
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

load_dotenv()

from backend_app.schemas import (
    DepositoCreateIn,
    DepositoUpdateIn,
    ForgotPasswordIn,
    ItemPedido,
    LoginIn,
    Pedido,
    ProductoPopCreateIn,
    ProductoPopUpdateIn,
    RegisterIn,
    ResetPasswordIn,
    StockMovimientoIn,
    StockTransferenciaIn,
    VerifyOtpIn,
    WhitelistBulkIn,
    WhitelistEntradaIn,
    ConfigAlertaIn,
)
from backend_app import security_config
from backend_app.utils import _item_raw_a_slim, _slug, html_escape, html_escape_br
from backend_app.workflow_tokens import create_workflow_token, verify_workflow_token

# Auth module (Supabase + JWT + bcrypt)
import auth
# Persistencia de pedidos en Supabase (reemplaza data/pedidos/*.json como fuente de verdad).
import pedidos_db
import stock_db
import stock_depositos
import stock_movimientos
import stock_productos
import stock_reservas
import stock_transferencias

# URLs publicas (para armar links en el mail y referenciar logo/fotos).
# En dev caen a los defaults de localhost; en prod se setean via env.
FRONTEND_URL = os.environ.get("FRONTEND_PUBLIC_URL", "http://localhost:5173").rstrip("/")
BACKEND_URL  = os.environ.get("BACKEND_PUBLIC_URL",  "http://localhost:5174").rstrip("/")
WORKFLOW_TOKEN_TTL_SECONDS = security_config.workflow_link_ttl_seconds()

# Whitelist de usuarios (misma fuente que el frontend: catalogo/src/usuarios.json).
# Se carga una vez al arranque. Para refrescar: reiniciar el backend.
USUARIOS_WHITELIST_PATH = Path("catalogo/src/usuarios.json")


def _cargar_whitelist() -> dict[str, dict]:
    """Devuelve {mail_lower: registro_dict} a partir de usuarios.json. Dict vacio si no existe."""
    if not USUARIOS_WHITELIST_PATH.exists():
        return {}
    try:
        with open(USUARIOS_WHITELIST_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        return {
            (u.get("mail") or "").strip().lower(): u
            for u in data.get("usuarios", [])
            if u.get("mail")
        }
    except (json.JSONDecodeError, OSError):
        return {}


WHITELIST = _cargar_whitelist()

PEDIDOS_DIR = Path("data/pedidos")
PEDIDOS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(Path("data") / "backend.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("backend")


def _workflow_token(action: str, pedido_id: str) -> str:
    return create_workflow_token(
        action=action,
        pedido_id=pedido_id,
        ttl_seconds=WORKFLOW_TOKEN_TTL_SECONDS,
    )


def _workflow_link(action: str, pedido_id: str) -> str:
    token = _workflow_token(action, pedido_id)
    if action == "editar":
        return f"{FRONTEND_URL}/?edit={pedido_id}&token={token}"
    return f"{BACKEND_URL}/api/pedido/{pedido_id}/{action}?token={token}"


def _validar_workflow_token(token: str, action: str, pedido_id: str) -> tuple[bool, str]:
    return verify_workflow_token(token=token, action=action, pedido_id=pedido_id)


def _respuesta_workflow_invalido() -> HTMLResponse:
    return HTMLResponse(
        _pagina_confirmacion(
            "Link invalido o vencido",
            "Este link de accion ya no es valido o vencio. Pedi que reenvien el pedido.",
            accent="#DC2626",
        ),
        status_code=403,
    )


def generar_numero_pedido() -> str:
    """
    Devuelve 'YYYYMMDD-NNN' incrementando el contador diario (1-indexed, padding
    minimo 3 digitos; si pasa de 999 crece a 4+ digitos sin romper el formato).

    Reserva el numero con un UPSERT atomico en Supabase. Si la DB no responde,
    el pedido no se crea: es preferible fallar antes que emitir un numero
    publico duplicado.
    """
    hoy = datetime.now().strftime("%Y%m%d")
    return pedidos_db.siguiente_numero_pedido(hoy)


ESTADOS_EDITABLES = {"pendiente"}


def _estado_pedido(data: dict) -> str:
    return (data.get("estado") or "pendiente").strip().lower()


def validar_pedido_editable(data: dict) -> None:
    """
    Defensa del workflow EDITAR: solo un pedido pendiente puede abrirse o
    reenviarse como edicion. Evita que links viejos generen reemplazos sobre
    pedidos ya aprobados, rechazados o reemplazados.
    """
    estado = _estado_pedido(data)
    if estado in ESTADOS_EDITABLES:
        return

    numero = data.get("numero_pedido") or data.get("pedido_id") or "sin numero"
    raise HTTPException(
        status_code=409,
        detail=f"El pedido {numero} esta en estado '{estado}' y no se puede editar.",
    )


def validar_original_editable(numero_pedido: str) -> dict:
    """
    Valida editado_de antes de reservar numero o guardar un pedido nuevo.
    Devuelve el row original si existe y sigue pendiente.
    """
    numero = (numero_pedido or "").strip()
    if not numero:
        raise HTTPException(status_code=400, detail="Falta el numero del pedido original a editar.")

    original = pedidos_db.buscar_por_numero(numero)
    if not original:
        raise HTTPException(status_code=404, detail=f"Pedido original {numero} no encontrado.")

    validar_pedido_editable(original)
    return original


def _respuesta_accion_no_disponible(data: dict, accion: str, accent: str) -> HTMLResponse:
    numero = data.get("numero_pedido") or data.get("pedido_id") or "sin numero"
    estado = _estado_pedido(data)
    cliente = data.get("cliente", "-")
    return HTMLResponse(_pagina_confirmacion(
        f"No se puede {accion}",
        f"El pedido n° {html_escape(numero)} de {html_escape(cliente)} esta en estado '{html_escape(estado)}' y no se puede {html_escape(accion)}.",
        accent=accent,
    ))


def guardar_backup(pedido: Pedido, conn=None, reserva_estado: str = "reservado") -> tuple[Path, str]:
    """
    Persiste el pedido + metadatos (numero_pedido, estado, prefijo_evento).
    Escribe en dos lugares:
      1. Tabla `pedidos` en Supabase (fuente de verdad).
      2. JSON en data/pedidos/ (backup de auditoria local — se pierde en redeploys de Render).

    Si es una edicion (editado_de != ''), marca el pedido original como 'editado'.
    Devuelve (path_del_backup, numero_pedido).
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    pedido_id = f"{ts}_{_slug(pedido.cliente)}"
    path = PEDIDOS_DIR / f"{pedido_id}.json"
    numero_pedido = generar_numero_pedido()

    es_edicion = bool((pedido.editado_de or "").strip())
    prefijo = "E" if es_edicion else "P"
    payload = pedido.model_dump()
    payload["cliente_id"] = 2
    payload["deposito_id"] = int(pedido.deposito_id or 1)
    payload["pedido_id"] = pedido_id
    payload["numero_pedido"] = numero_pedido
    payload["recibido_en"] = datetime.now().isoformat()
    payload["creado_en"] = payload["recibido_en"]
    payload["estado"] = "pendiente"
    payload["reserva_estado"] = reserva_estado
    payload["prefijo_evento"] = prefijo
    payload["prefijo_evento_actual"] = prefijo  # compat con backups viejos

    # 1) Persistir en Supabase (fuente de verdad).
    pedidos_db.guardar_pedido(payload, conn=conn)

    # 2) Backup redundante en disco.
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    # Si es edicion, marcar el pedido original como 'editado'.
    if es_edicion:
        try:
            orig_row = pedidos_db.buscar_por_numero(pedido.editado_de)
            if orig_row and orig_row.get("estado") == "pendiente":
                pedidos_db.actualizar_estado(
                    orig_row["pedido_id"], "editado",
                    mensaje=f"Reemplazado por {numero_pedido}",
                )
                liberar_reserva_si_corresponde(
                    pedidos_db.pedido_row_a_dict_legacy(orig_row),
                    motivo=f"Reemplazado por {numero_pedido}",
                    usuario=pedido.solicitante_mail or "sistema@dreamco.com.ar",
                    actor_user={"mail": pedido.solicitante_mail} if pedido.solicitante_mail else None,
                )
                # Replicar el cambio al JSON local si existe.
                orig_path, orig_data = _buscar_backup_por_numero(pedido.editado_de)
                if orig_path:
                    orig_data["estado"] = "editado"
                    orig_data["editado_en"] = datetime.now().isoformat()
                    orig_data["editado_mensaje"] = f"Reemplazado por {numero_pedido}"
                    with open(orig_path, "w", encoding="utf-8") as fh:
                        json.dump(orig_data, fh, ensure_ascii=False, indent=2)
                log.info(f"[E] Pedido {pedido.editado_de} marcado como editado por {numero_pedido}")
        except Exception as e:
            log.warning(f"No se pudo marcar original {pedido.editado_de} como editado: {e}")

    return path, numero_pedido


def _buscar_backup_por_numero(numero_pedido: str) -> tuple[Path | None, dict]:
    """Busca el backup cuyo JSON tenga 'numero_pedido' igual al pasado. Devuelve (path, data) o (None, {})."""
    numero = (numero_pedido or "").strip()
    if not numero:
        return None, {}
    # Optimizacion: solo abrir los del mismo dia (el numero empieza con YYYYMMDD-)
    prefix_fecha = numero.split("-", 1)[0]
    for p in PEDIDOS_DIR.glob(f"{prefix_fecha}_*.json"):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
            if d.get("numero_pedido") == numero:
                return p, d
        except (json.JSONDecodeError, OSError):
            continue
    return None, {}


_PEDIDO_ID_RE = re.compile(r"^[a-zA-Z0-9_]+$")

def cargar_pedido_backup(pedido_id: str) -> tuple[Path, dict]:
    """
    Lee un pedido por su ID. Orden de prioridad:
      1. Tabla `pedidos` en Supabase (persistente).
      2. JSON local (fallback — puede no existir tras redeploy de Render).
    Devuelve (path, data). `path` puede apuntar a un archivo inexistente si
    el pedido vino solo de la DB; callers que escriben al disco deben
    verificar path.exists() antes.
    """
    if not _PEDIDO_ID_RE.match(pedido_id):
        raise HTTPException(400, "Pedido ID invalido")

    try:
        row = pedidos_db.buscar_por_pedido_id(pedido_id)
    except Exception as e:
        log.warning(f"DB no responde para cargar {pedido_id}, voy al disco: {e}")
        row = None

    path = PEDIDOS_DIR / f"{pedido_id}.json"
    if row:
        return path, pedidos_db.pedido_row_a_dict_legacy(row)

    if not path.exists():
        raise HTTPException(404, f"Pedido {pedido_id} no encontrado.")
    with open(path, encoding="utf-8") as fh:
        return path, json.load(fh)


def actualizar_estado_backup(path: Path, data: dict, nuevo_estado: str, mensaje: str = "") -> None:
    """
    Actualiza el estado del pedido en Supabase (fuente de verdad) y en el
    JSON local si existe. Idempotente via key 'estado'.
    """
    data["estado"] = nuevo_estado
    data[f"{nuevo_estado}_en"] = datetime.now().isoformat()
    if mensaje:
        data[f"{nuevo_estado}_mensaje"] = mensaje

    pedido_id = data.get("pedido_id") or (path.stem if path else "")
    if pedido_id:
        try:
            pedidos_db.actualizar_estado(pedido_id, nuevo_estado, mensaje)
        except Exception as e:
            log.error(f"[DB] Fallo actualizar_estado({pedido_id}, {nuevo_estado}): {e}")

    if path and path.exists():
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)


def armar_html(pedido: Pedido, pedido_id: str = "", numero_pedido: str = "") -> str:
    """
    HTML del mail forzando colores Dreamco (#2E2E7F azul, #E85050 rojo, #FAFAF7 beige).
    Agrega:
    - Logo Dreamco como imagen (desde Cloudflare Pages, HTTPS+CDN).
    - Miniatura por item (columna izquierda de la tabla) desde /fotos/{codigo}.jpg.
    - Label "SOLICITANTE" en vez de "Cliente".
    - 3 botones clickeables: APROBAR, EDITAR, RECHAZAR (si se provee pedido_id).

    Trucos de compat email client:
    - <meta color-scheme: light only> y supported-color-schemes previenen dark-mode.
    - Selectors [data-ogsc] / [data-ogsb] para Outlook.com.
    - Table layout (no flex).
    - Backgrounds hex solidos en todas las celdas.
    """
    total_u = sum(i.qty for i in pedido.items)
    fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
    cliente_safe = html_escape(pedido.cliente)
    numero_pedido_safe = html_escape(numero_pedido)
    editado_de_safe = html_escape(pedido.editado_de)
    solicitante_nombre_safe = html_escape(pedido.solicitante_nombre or pedido.solicitante_mail)
    solicitante_mail_safe = html_escape(pedido.solicitante_mail)
    solicitante_tel_safe = html_escape(pedido.solicitante_tel)

    # Colores Dreamco — paleta forzada a fondo blanco + texto oscuro.
    # #fefefe en vez de #ffffff evita el auto-invert agresivo de Gmail dark mode.
    C_AZUL = "#2E2E7F"
    C_ROJO = "#E85050"
    C_VERDE = "#059669"
    C_GRIS = "#6B7280"
    C_TXT = "#1A1A40"
    C_BG = "#FEFEFE"
    C_BG_NOTAS = "#F5F3ED"
    C_BG_ZEBRA = "#F9F8F4"
    C_BORDE = "#E0DED8"
    C_MUTED = "#6B6B7E"
    C_WHITE = "#FEFEFE"

    logo_url = f"{FRONTEND_URL}/LOGO_DREAMCO.png"
    fotos_base = f"{FRONTEND_URL}/fotos"

    # Alternamos el background de las filas para diferenciarlas sin necesidad
    # de bordes (que en Outlook dark-mode se ven como lineas blancas feas).
    def _row_bg(idx: int) -> str:
        return C_WHITE if idx % 2 == 0 else C_BG_ZEBRA
    rows = "\n".join(
        f'<tr>'
        f'<td style="padding:8px;background:{_row_bg(idx)};width:52px;border-bottom:1px solid {C_BORDE}">'
        f'<img src="{fotos_base}/{i.c}.{(i.e or "jpg").lower()}" alt="{i.c}" width="44" height="44" '
        f'style="width:44px;height:44px;object-fit:contain;display:block;background:{C_WHITE};border:1px solid {C_BORDE}" />'
        f'</td>'
        f'<td style="padding:10px 12px;font-family:Consolas,monospace;color:{C_AZUL};background:{_row_bg(idx)};font-size:13px;font-weight:700;border-bottom:1px solid {C_BORDE}">{i.c}</td>'
        f'<td style="padding:10px 12px;color:{C_TXT};background:{_row_bg(idx)};font-size:13px;border-bottom:1px solid {C_BORDE}">{i.d}</td>'
        f'<td style="padding:10px 12px;color:{C_MUTED};font-size:11px;background:{_row_bg(idx)};border-bottom:1px solid {C_BORDE}">{i.m or "—"}</td>'
        f'<td style="padding:10px 12px;color:{C_MUTED};font-size:11px;background:{_row_bg(idx)};border-bottom:1px solid {C_BORDE}">{i.t or "—"}</td>'
        f'<td style="padding:10px 12px;text-align:right;font-weight:700;color:{C_AZUL};background:{_row_bg(idx)};border-bottom:1px solid {C_BORDE}">{i.qty}</td>'
        f'</tr>'
        for idx, i in enumerate(pedido.items)
    )
    def _item_row_safe(idx: int, i: ItemPedido) -> str:
        row_bg = _row_bg(idx)
        codigo = html_escape(i.c)
        descripcion = html_escape(i.d)
        marca = html_escape(i.m or "â€”")
        tipo = html_escape(i.t or "â€”")
        ext = html_escape((i.e or "jpg").lower())
        return (
            f'<tr>'
            f'<td style="padding:8px;background:{row_bg};width:52px;border-bottom:1px solid {C_BORDE}">'
            f'<img src="{fotos_base}/{codigo}.{ext}" alt="{codigo}" width="44" height="44" '
            f'style="width:44px;height:44px;object-fit:contain;display:block;background:{C_WHITE};border:1px solid {C_BORDE}" />'
            f'</td>'
            f'<td style="padding:10px 12px;font-family:Consolas,monospace;color:{C_AZUL};background:{row_bg};font-size:13px;font-weight:700;border-bottom:1px solid {C_BORDE}">{codigo}</td>'
            f'<td style="padding:10px 12px;color:{C_TXT};background:{row_bg};font-size:13px;border-bottom:1px solid {C_BORDE}">{descripcion}</td>'
            f'<td style="padding:10px 12px;color:{C_MUTED};font-size:11px;background:{row_bg};border-bottom:1px solid {C_BORDE}">{marca}</td>'
            f'<td style="padding:10px 12px;color:{C_MUTED};font-size:11px;background:{row_bg};border-bottom:1px solid {C_BORDE}">{tipo}</td>'
            f'<td style="padding:10px 12px;text-align:right;font-weight:700;color:{C_AZUL};background:{row_bg};border-bottom:1px solid {C_BORDE}">{i.qty}</td>'
            f'</tr>'
        )
    rows = "\n".join(_item_row_safe(idx, i) for idx, i in enumerate(pedido.items))
    notas_html = ""
    if pedido.notas.strip():
        notas_safe = html_escape_br(pedido.notas)
        notas_html = (
            f'<tr><td style="padding:14px 20px;background:{C_BG_NOTAS};border-left:4px solid {C_ROJO};'
            f'color:{C_TXT};font-size:14px">'
            f'<span style="color:{C_ROJO};text-transform:uppercase;font-size:11px;letter-spacing:0.1em;'
            f'font-weight:700;display:block;margin-bottom:4px">Observaciones</span>'
            f'{notas_safe}</td></tr>'
        )

    # Datos de entrega (siempre se muestran — son obligatorios)
    def _row(label: str, valor: str) -> str:
        return (
            f'<tr>'
            f'<td style="padding:6px 14px 6px 0;vertical-align:top;font-family:Consolas,monospace;'
            f'font-size:10px;letter-spacing:0.12em;color:{C_MUTED};text-transform:uppercase;'
            f'font-weight:700;width:180px;white-space:nowrap">{label}</td>'
            f'<td style="padding:6px 0;color:{C_TXT};font-size:13px;font-weight:500">{html_escape(valor or "—")}</td>'
            f'</tr>'
        )
    franja = ""
    if pedido.franja_desde and pedido.franja_hasta:
        franja = f"{pedido.franja_desde} hs a {pedido.franja_hasta} hs"
    elif pedido.franja_desde:
        franja = f"Desde {pedido.franja_desde} hs"
    entrega_html = (
        f'<tr><td style="padding-top:16px">'
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" '
        f'style="background:{C_WHITE};border-left:4px solid {C_AZUL}">'
        f'<tr><td style="padding:14px 18px;background:{C_WHITE}">'
        f'<div style="font-size:10px;letter-spacing:0.2em;color:{C_AZUL};text-transform:uppercase;'
        f'font-weight:700;margin-bottom:10px">Datos de entrega</div>'
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">'
        f'{_row("Dirección", pedido.direccion)}'
        f'{_row("Contacto", pedido.contacto_nombre)}'
        f'{_row("Teléfono", pedido.contacto_tel)}'
        f'{_row("Días", pedido.dias_entrega)}'
        f'{_row("Franja horaria", franja)}'
        f'</table>'
        f'</td></tr></table></td></tr>'
    )

    # Botones de workflow (solo si hay pedido_id; sin ID no hay endpoint destino)
    botones_html = ""
    if pedido_id:
        link_aprobar = _workflow_link("aprobar", pedido_id)
        link_rechazar = _workflow_link("rechazar", pedido_id)
        link_editar = _workflow_link("editar", pedido_id)
        botones_html = f'''
          <tr>
            <td style="padding:28px 0 0">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                <tr>
                  <td align="center" style="padding-bottom:12px">
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td style="padding:0 6px">
                          <a href="{link_aprobar}"
                             style="display:inline-block;background:{C_VERDE};color:{C_WHITE};
                             padding:14px 28px;font-family:Consolas,monospace;font-size:13px;
                             font-weight:700;letter-spacing:0.1em;text-decoration:none;
                             border:2px solid {C_VERDE}">✓ APROBAR</a>
                        </td>
                        <td style="padding:0 6px">
                          <a href="{link_editar}"
                             style="display:inline-block;background:{C_AZUL};color:{C_WHITE};
                             padding:14px 28px;font-family:Consolas,monospace;font-size:13px;
                             font-weight:700;letter-spacing:0.1em;text-decoration:none;
                             border:2px solid {C_AZUL}">✎ EDITAR</a>
                        </td>
                        <td style="padding:0 6px">
                          <a href="{link_rechazar}"
                             style="display:inline-block;background:{C_WHITE};color:{C_ROJO};
                             padding:14px 28px;font-family:Consolas,monospace;font-size:13px;
                             font-weight:700;letter-spacing:0.1em;text-decoration:none;
                             border:2px solid {C_ROJO}">✗ RECHAZAR</a>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>
                <tr>
                  <td align="center" style="font-size:11px;color:{C_MUTED};font-family:Consolas,monospace;letter-spacing:0.05em">
                    CLICK → DISPARA LA ACCIÓN · N° {numero_pedido_safe or html_escape(pedido_id[:15])}
                  </td>
                </tr>
              </table>
            </td>
          </tr>
        '''

    return f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" lang="es">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Type" content="text/html; charset=UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light only">
  <meta name="supported-color-schemes" content="light only">
  <title>Pedido Dreamco POP</title>
  <style>
    :root {{ color-scheme: light only; supported-color-schemes: light only; }}
    body, table, td {{ font-family: -apple-system, 'Segoe UI', Roboto, system-ui, sans-serif; }}
    [data-ogsc] body, [data-ogsb] body {{ background: {C_BG} !important; color: {C_TXT} !important; }}
    [data-ogsc] .dreamco-card, [data-ogsb] .dreamco-card {{ background: {C_WHITE} !important; }}
    [data-ogsc] .dreamco-azul, [data-ogsb] .dreamco-azul {{ background: {C_AZUL} !important; color: {C_WHITE} !important; }}
    [data-ogsc] .dreamco-rojo, [data-ogsb] .dreamco-rojo {{ color: {C_ROJO} !important; }}
    [data-ogsc] .dreamco-txt, [data-ogsb] .dreamco-txt {{ color: {C_TXT} !important; }}
    [data-ogsc] .dreamco-muted, [data-ogsb] .dreamco-muted {{ color: {C_MUTED} !important; }}
  </style>
</head>
<body style="margin:0;padding:0;background:{C_BG};color:{C_TXT}">
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background:{C_BG}">
    <tr>
      <td align="center" style="padding:28px 16px;background:{C_BG}">
        <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="720" style="max-width:720px;background:{C_BG}">

          <!-- Header: logo + titulo + PDV/destinatario -->
          <tr>
            <td style="padding:0 0 16px;border-bottom:3px solid {C_AZUL};background:{C_BG}">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                <tr>
                  <td style="width:60px;vertical-align:middle;padding-right:14px">
                    <img src="{logo_url}" alt="Dreamco" width="52" height="52"
                         style="width:52px;height:52px;display:block;object-fit:contain" />
                  </td>
                  <td style="vertical-align:middle">
                    <h1 style="font-size:24px;margin:0 0 4px;color:{C_AZUL};font-weight:700;line-height:1.2">Pedido de Material POP</h1>
                    {f'<div style="font-family:Consolas,monospace;font-size:12px;letter-spacing:0.1em;color:{C_AZUL};font-weight:700;margin:2px 0 6px"><span style="background:{C_AZUL};color:{C_WHITE};padding:2px 8px;margin-right:6px">{"E" if pedido.editado_de else "P"}</span>N° {numero_pedido_safe}{f" <span style=\"color:{C_MUTED};font-weight:400;font-size:11px;letter-spacing:0.02em\">(edita {editado_de_safe})</span>" if pedido.editado_de else ""}</div>' if numero_pedido else ''}
                    <div class="dreamco-muted" style="font-size:12px;color:{C_MUTED};letter-spacing:0.02em">
                      <b style="color:{C_ROJO};text-transform:uppercase;letter-spacing:0.15em;font-size:11px;font-weight:700">PDV / DESTINATARIO:</b>
                      <b class="dreamco-txt" style="color:{C_TXT}">{cliente_safe}</b> · {fecha}
                    </div>
                    {f'<div class="dreamco-muted" style="font-size:11px;color:{C_MUTED};margin-top:4px;letter-spacing:0.02em"><b style="color:{C_AZUL};text-transform:uppercase;letter-spacing:0.15em;font-size:10px;font-weight:700">SOLICITANTE:</b> {solicitante_nombre_safe} <span style="color:{C_MUTED};font-family:Consolas,monospace">&lt;{solicitante_mail_safe}&gt;</span>{f" · tel {solicitante_tel_safe}" if pedido.solicitante_tel else ""}</div>' if pedido.solicitante_mail else ''}
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Datos de entrega (obligatorios) -->
          {entrega_html}

          <!-- Observaciones (opcional) -->
          {f'<tr><td style="padding-top:16px"><table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">{notas_html}</table></td></tr>' if notas_html else ''}

          <!-- Tabla items con miniaturas -->
          <tr>
            <td style="padding-top:16px">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" class="dreamco-card" style="border-collapse:collapse;background:{C_WHITE}">
                <thead>
                  <tr class="dreamco-azul" style="background:{C_AZUL};color:{C_WHITE}">
                    <th style="padding:12px 8px;text-align:center;font-size:10px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL};width:52px">&nbsp;</th>
                    <th style="padding:12px;text-align:left;font-size:11px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL}">CÓDIGO</th>
                    <th style="padding:12px;text-align:left;font-size:11px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL}">DESCRIPCIÓN</th>
                    <th style="padding:12px;text-align:left;font-size:11px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL}">MARCA</th>
                    <th style="padding:12px;text-align:left;font-size:11px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL}">TIPO</th>
                    <th style="padding:12px;text-align:right;font-size:11px;letter-spacing:0.08em;color:{C_WHITE};background:{C_AZUL}">CANT.</th>
                  </tr>
                </thead>
                <tbody>{rows}</tbody>
                <tfoot>
                  <tr style="background:{C_BG_NOTAS}">
                    <td colspan="5" style="padding:14px 12px;text-align:right;color:{C_TXT};background:{C_BG_NOTAS}"><b>Total</b></td>
                    <td style="padding:14px 12px;text-align:right;font-weight:700;color:{C_AZUL};background:{C_BG_NOTAS}">{total_u} u. · {len(pedido.items)} items</td>
                  </tr>
                </tfoot>
              </table>
            </td>
          </tr>

          <!-- Botones workflow -->
          {botones_html}

          <!-- Footer corporativo -->
          <tr>
            <td style="padding:28px 0 0">
              <div style="padding:14px 16px;background:{C_BG_NOTAS}">
                <div class="dreamco-txt" style="font-size:12px;color:{C_TXT};font-weight:700;letter-spacing:0.02em">
                  Dreamco S.A. <span style="color:{C_MUTED};font-weight:400">·</span> Trade Marketing
                </div>
                <div class="dreamco-muted" style="font-size:11px;color:{C_MUTED};margin-top:4px;font-family:Consolas,monospace;letter-spacing:0.03em">
                  Documento interno confidencial{f' — N° {numero_pedido_safe}' if numero_pedido else ''}
                </div>
              </div>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def enviar_mail(pedido: Pedido, pedido_id: str, numero_pedido: str) -> None:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587") or 587)
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip().replace(" ", "")
    sender = os.environ.get("PEDIDO_FROM", user).strip() or user
    to_raw = os.environ.get("PEDIDO_TO", "").strip()

    if not all([host, user, password, to_raw]):
        raise RuntimeError(
            "Faltan vars SMTP en .env (SMTP_HOST/SMTP_USER/SMTP_PASSWORD/PEDIDO_TO)."
        )

    destinatarios = [addr.strip() for addr in to_raw.split(",") if addr.strip()]
    es_edicion = bool((pedido.editado_de or "").strip())
    prefijo = "E" if es_edicion else "P"
    suffix = f" (edita {pedido.editado_de})" if es_edicion else ""
    subject = f"[Dreamco POP] {prefijo} · Pedido n° {numero_pedido}{suffix}"

    msg = MIMEMultipart("alternative")
    msg["From"] = sender
    msg["To"] = ", ".join(destinatarios)
    msg["Subject"] = subject
    msg.attach(MIMEText(armar_html(pedido, pedido_id, numero_pedido), "html", "utf-8"))

    with smtplib.SMTP(host, port, timeout=30) as s:
        s.ehlo()
        s.starttls()
        s.ehlo()
        s.login(user, password)
        s.send_message(msg, from_addr=sender, to_addrs=destinatarios)

    log.info(f"Mail [{prefijo}] {numero_pedido} enviado a {destinatarios} desde {sender}")


def enviar_mail_estado(pedido_data: dict, estado: str, mensaje: str = "") -> None:
    """
    Manda mail de confirmacion cuando un pedido cambia de estado (aprobado/rechazado).
    Reutiliza PEDIDO_TO y SMTP_* de las env vars.
    """
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587") or 587)
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip().replace(" ", "")
    sender = os.environ.get("PEDIDO_FROM", user).strip() or user
    to_raw = os.environ.get("PEDIDO_TO", "").strip()

    if not all([host, user, password, to_raw]):
        log.warning("No se puede mandar mail de estado: faltan vars SMTP")
        return

    destinatarios = [addr.strip() for addr in to_raw.split(",") if addr.strip()]
    cliente = pedido_data.get("cliente", "-")
    cliente_safe = html_escape(cliente)
    numero_pedido = pedido_data.get("numero_pedido", "")
    numero_pedido_safe = html_escape(numero_pedido)
    total_u = sum(it.get("qty", 0) for it in pedido_data.get("items", []))
    n_items = len(pedido_data.get("items", []))
    verbo = {"aprobado": "APROBADO", "rechazado": "RECHAZADO", "despachado": "DESPACHADO"}.get(estado, estado.upper())
    prefijo = {"aprobado": "A", "rechazado": "R", "despachado": "D"}.get(estado, "?")

    C_OK = "#DC2626" if estado == "rechazado" else ("#2E2E7F" if estado == "despachado" else "#059669")
    C_BG = "#FEFEFE"
    C_TXT = "#1A1A40"
    C_MUTED = "#6B6B7E"
    label_msg = "Motivo del rechazo" if estado == "rechazado" else "Mensaje"
    mensaje_safe = html_escape_br(mensaje or "")
    mensaje_html = (
        f'<div style="background:#F3EEE0;border-left:4px solid {C_OK};padding:14px 18px;margin:16px 0 0">'
        f'<div style="font-size:10px;letter-spacing:0.15em;color:{C_OK};text-transform:uppercase;font-weight:700;margin-bottom:6px">{label_msg}</div>'
        f'<div style="color:{C_TXT};font-size:14px;line-height:1.4">{mensaje_safe}</div>'
        f'</div>'
    ) if mensaje else ""

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="color-scheme" content="light only"></head>
<body style="margin:0;padding:28px;background:{C_BG};font-family:-apple-system,Segoe UI,system-ui,sans-serif;color:{C_TXT}">
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" style="max-width:600px;margin:0 auto;background:#FFFFFF;border:1px solid #E0DED8">
    <tr>
      <td style="padding:24px 28px;border-top:4px solid {C_OK}">
        <div style="font-size:11px;letter-spacing:0.25em;color:{C_OK};text-transform:uppercase;font-weight:700">PEDIDO {verbo}{(" N° " + numero_pedido_safe) if numero_pedido else ""}</div>
        <h1 style="font-size:22px;margin:8px 0 4px;color:{C_TXT};font-weight:700">Solicitud de {cliente_safe}</h1>
        <div style="font-size:13px;color:{C_MUTED}">{n_items} items · {total_u} unidades</div>
        {mensaje_html}
      </td>
    </tr>
  </table>
  <p style="text-align:center;font-size:11px;color:{C_MUTED};margin-top:16px">Notificación automática del catálogo Dreamco POP.</p>
</body></html>"""

    msg = MIMEMultipart("alternative")
    msg["From"] = sender
    msg["To"] = ", ".join(destinatarios)
    subject_num = f" n° {numero_pedido_safe}" if numero_pedido else ""
    msg["Subject"] = f"[Dreamco POP] {prefijo} · {verbo}: Pedido{subject_num}"
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.ehlo(); s.starttls(); s.ehlo()
            s.login(user, password)
            s.send_message(msg, from_addr=sender, to_addrs=destinatarios)
        log.info(f"Mail [{prefijo}] {numero_pedido or cliente} enviado a {destinatarios}")
    except Exception as e:
        log.error(f"Fallo envio de mail [{prefijo}] {numero_pedido}: {e}")


# ==================== App ====================
app = FastAPI(**security_config.fastapi_app_kwargs())

# CORS: permitir localhost en dev y el dominio de producción via FRONTEND_URL.
# En prod (ej Cloudflare Pages) el frontend vive en otro dominio y necesita CORS.
_cors = security_config.cors_config()

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors["allow_origins"],
    allow_origin_regex=_cors["allow_origin_regex"],
    allow_methods=_cors["allow_methods"],
    allow_headers=_cors["allow_headers"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for key, value in security_config.security_headers().items():
        response.headers.setdefault(key, value)
    return response


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "dreamco-pop-backend"}


# ==================== AUTH ENDPOINTS ====================

def _user_to_public_dict(u: dict) -> dict:
    """Version segura para mandar al frontend (sin password_hash)."""
    return {
        "id": str(u["id"]),
        "mail": u["mail"],
        "nombre": u["nombre"],
        "telefono": u["telefono"],
        "admin": bool(u["admin"]),
        "canales": list(u.get("canales") or []),
        "tipos": list(u.get("tipos") or []),
        "depositos_operador": [int(x) for x in (u.get("depositos_operador") or []) if str(x).strip()],
    }


@app.post("/api/auth/register")
def auth_register(body: RegisterIn):
    """
    Paso 1 del registro: valida whitelist + crea user pendiente + manda OTP.
    El usuario despues manda el OTP a /api/auth/verify-otp para completar.
    """
    mail = body.mail.strip().lower()
    if not mail or "@" not in mail:
        raise HTTPException(400, "Mail inválido.")
    if not body.nombre.strip():
        raise HTTPException(400, "Falta el nombre completo.")
    if not body.telefono.strip():
        raise HTTPException(400, "Falta el teléfono.")

    err = auth.password_strength_error(body.password)
    if err:
        raise HTTPException(400, err)

    wl = auth.buscar_en_whitelist(mail)
    if not wl:
        log.warning(f"Intento de registro con mail no autorizado: {mail!r}")
        raise HTTPException(403, "Tu mail no está autorizado. Pedí acceso al administrador antes de registrarte.")

    existing = auth.buscar_usuario(mail)
    if existing and existing["verified"]:
        raise HTTPException(409, "Ya existe una cuenta verificada con ese mail. Usá login o recuperá tu contraseña.")

    try:
        auth.crear_o_actualizar_usuario_pendiente(mail, body.nombre, body.telefono, body.password)
        codigo = auth.crear_otp(mail)
        auth.mail_otp(mail, codigo)
        log.info(f"[AUTH] Registro iniciado + OTP enviado a {mail}")
    except Exception as e:
        log.error(f"[AUTH] Fallo en registro {mail}: {e}")
        raise HTTPException(500, f"No se pudo completar el registro: {e}")

    return {"status": "ok", "mensaje": f"Enviamos un código de verificación a {mail}. Ingresalo para completar el registro."}


@app.post("/api/auth/verify-otp")
def auth_verify_otp(body: VerifyOtpIn):
    """Paso 2 del registro: valida OTP, marca user verified, devuelve JWT."""
    mail = body.mail.strip().lower()
    codigo = body.codigo.strip()

    ok, err_msg = auth.verificar_otp(mail, codigo)
    if not ok:
        raise HTTPException(400, err_msg)

    user = auth.marcar_usuario_verificado(mail)
    if not user:
        raise HTTPException(500, "Error interno: usuario no encontrado tras verificación.")
    user = auth.sincronizar_rol_desde_whitelist(user)

    token = auth.crear_jwt(user)
    log.info(f"[AUTH] Registro verificado y sesión iniciada para {mail}")
    return {"token": token, "user": _user_to_public_dict(user)}


@app.post("/api/auth/resend-otp")
def auth_resend_otp(body: ForgotPasswordIn):
    """Re-genera el OTP si expiró o el user lo perdió. Solo para usuarios no-verificados."""
    mail = body.mail.strip().lower()
    user = auth.buscar_usuario(mail)
    if not user:
        raise HTTPException(404, "No hay registro pendiente con ese mail.")
    if user["verified"]:
        raise HTTPException(400, "Tu cuenta ya está verificada. Podés loguearte directamente.")
    try:
        codigo = auth.crear_otp(mail)
        auth.mail_otp(mail, codigo)
        log.info(f"[AUTH] OTP reenviado a {mail}")
    except Exception as e:
        log.error(f"[AUTH] Fallo reenvío OTP {mail}: {e}")
        raise HTTPException(500, "No se pudo reenviar el código.")
    return {"status": "ok", "mensaje": f"Enviamos un código nuevo a {mail}."}


@app.post("/api/auth/login")
def auth_login(body: LoginIn, request: Request):
    """Login con mail + password. Devuelve JWT si matcheó."""
    mail = body.mail.strip().lower()
    ip = request.client.host if request.client else ""

    allowed, mins = auth.rate_limit_login(mail, ip)
    if not allowed:
        raise HTTPException(429, f"Demasiados intentos fallidos. Esperá {mins} min antes de volver a intentar.")

    user = auth.buscar_usuario(mail)
    if not user:
        auth.registrar_intento_login(mail, ip, exito=False)
        raise HTTPException(401, "Mail o contraseña incorrectos.")
    if not user["verified"]:
        raise HTTPException(403, "Tu cuenta no está verificada. Completá el registro con el código que te enviamos por mail.")

    if not auth.check_password(body.password, user["password_hash"]):
        auth.registrar_intento_login(mail, ip, exito=False)
        raise HTTPException(401, "Mail o contraseña incorrectos.")

    auth.registrar_intento_login(mail, ip, exito=True)
    auth.tocar_ultimo_login(user["id"])
    # Cada login refresca admin/canales/tipos/depositos_operador desde whitelist
    # asi cambios del admin aplican al proximo ingreso sin re-registro.
    user = auth.sincronizar_rol_desde_whitelist(user)
    token = auth.crear_jwt(user)
    log.info(f"[AUTH] Login OK: {mail}")
    return {"token": token, "user": _user_to_public_dict(user)}


@app.post("/api/auth/forgot-password")
def auth_forgot_password(body: ForgotPasswordIn):
    """Manda mail con link de reset. Responde 200 aunque el mail no exista (no revela qué mails están registrados)."""
    mail = body.mail.strip().lower()
    user = auth.buscar_usuario(mail)
    if user and user["verified"]:
        try:
            token = auth.crear_reset_token(mail)
            auth.mail_reset_password(mail, token)
            log.info(f"[AUTH] Reset link enviado a {mail}")
        except Exception as e:
            log.error(f"[AUTH] Fallo reset link {mail}: {e}")
    # Respuesta genérica siempre:
    return {"status": "ok", "mensaje": "Si el mail existe en el sistema, te enviamos un link para recuperar la contraseña."}


@app.post("/api/auth/reset-password")
def auth_reset_password(body: ResetPasswordIn):
    mail, err = auth.usar_reset_token(body.token)
    if not mail:
        raise HTTPException(400, err)
    err_pw = auth.password_strength_error(body.new_password)
    if err_pw:
        raise HTTPException(400, err_pw)
    auth.actualizar_password(mail, body.new_password)
    log.info(f"[AUTH] Password restablecido para {mail}")
    return {"status": "ok", "mensaje": "Contraseña actualizada. Ya podés iniciar sesión con la nueva."}


@app.get("/api/auth/me")
def auth_me(authorization: str = Header(default="")):
    """Devuelve los datos del user actual si el JWT es válido."""
    payload = auth.extraer_jwt_del_header(authorization)
    if not payload:
        raise HTTPException(401, "Token inválido o expirado.")
    user = auth.buscar_usuario(payload["mail"])
    if not user or not user["verified"]:
        raise HTTPException(401, "Usuario no encontrado o no verificado.")
    return {"user": _user_to_public_dict(user)}


def requerir_usuario_jwt(authorization: str) -> dict:
    """Helper: extrae y valida JWT. Lanza HTTPException si no hay sesion valida."""
    payload = auth.extraer_jwt_del_header(authorization)
    if not payload:
        raise HTTPException(401, "Sesión inválida o expirada. Ingresá de nuevo.")
    user = auth.buscar_usuario(payload["mail"])
    if not user or not user["verified"]:
        raise HTTPException(401, "Usuario no encontrado o no verificado.")
    return user


def requerir_admin(authorization: str) -> dict:
    """Helper: como requerir_usuario_jwt pero ademas exige admin=true."""
    user = requerir_usuario_jwt(authorization)
    if not user.get("admin"):
        raise HTTPException(403, "Esta operación requiere permisos de administrador.")
    return user


def requerir_admin_o_operador(authorization: str) -> dict:
    """
    Permite a admins y a cualquier user con depositos_operador no vacio. Scope
    para paneles de pedidos: el admin ve todo, el operador ve los suyos.
    """
    user = requerir_usuario_jwt(authorization)
    if user.get("admin"):
        return user
    permitidos = [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()]
    if permitidos:
        return user
    raise HTTPException(
        403,
        "Esta operación requiere permisos de administrador o de operador de depósito.",
    )


def requerir_operador_de_deposito(authorization: str, deposito_id: int) -> dict:
    """
    Permite la operacion si el user es admin (override total) o si el deposito
    objetivo esta en su lista de depositos_operador. Para acciones de despacho
    fisico que solo el operador del deposito puede ejecutar.
    """
    user = requerir_usuario_jwt(authorization)
    if user.get("admin"):
        return user
    permitidos = [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()]
    if int(deposito_id) in permitidos:
        return user
    raise HTTPException(
        403,
        "No tenés permiso para operar el depósito de este pedido. Contactá al admin si esto es un error.",
    )


def _xlsx_response(filename: str, sheets: list[tuple[str, list[str], list[list]]]):
    wb = Workbook()
    first = True
    header_fill = PatternFill("solid", fgColor="2E2E7F")
    header_font = Font(color="FFFFFF", bold=True)

    for title, headers, rows in sheets:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = title[:31]
        ws.append(headers)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        for row in rows:
            ws.append(row)
        ws.freeze_panes = "A2"
        for idx, header in enumerate(headers, start=1):
            values = [str(header)] + [str(row[idx - 1] or "") for row in rows[:200]]
            width = min(max(len(value) for value in values) + 2, 48)
            ws.column_dimensions[get_column_letter(idx)].width = width

    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    return StreamingResponse(
        bio,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _fecha_export() -> str:
    return datetime.now().strftime("%Y%m%d")


@app.get("/api/pedidos")
def listar_pedidos(
    authorization: str = Header(default=""),
    limit: int = 200,
    offset: int = 0,
    estado: str | None = None,
    solicitante: str | None = None,
    deposito_id: int | None = None,
):
    """
    Listado para dashboard interno: admins ven todo, operadores ven solo
    pedidos de sus depositos asignados (scope server-side).
    Filtros opcionales: estado, solicitante (mail exacto), deposito_id.
    """
    user = requerir_admin_o_operador(authorization)
    limit = max(1, min(int(limit or 200), 1000))
    offset = max(0, int(offset or 0))
    deposito_ids_scope = None
    if not user.get("admin"):
        permitidos = [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()]
        if deposito_id and int(deposito_id) not in permitidos:
            raise HTTPException(403, "No podés filtrar por un depósito que no operás.")
        deposito_ids_scope = permitidos
    rows = pedidos_db.listar(
        limit=limit, offset=offset,
        estado=estado.strip() if estado else None,
        solicitante_mail=solicitante.strip() if solicitante else None,
        deposito_id=int(deposito_id) if deposito_id else None,
        deposito_ids=deposito_ids_scope,
    )
    pedidos = [pedidos_db.pedido_row_a_dict_legacy(r) for r in rows]
    return {
        "count": len(rows),
        "limit": limit,
        "offset": offset,
        "resumen": _resumen_operativo_pedidos(pedidos),
        "items": pedidos,
    }


def _resumen_operativo_pedidos(pedidos: list[dict]) -> dict:
    resumen = {
        "total_pedidos": len(pedidos),
        "total_items": 0,
        "total_unidades": 0,
        "por_estado": {},
        "por_deposito": [],
        "acciones": {
            "pendientes_aprobacion": 0,
            "aprobados_para_despachar": 0,
            "reservas_vigentes": 0,
        },
    }
    depositos: dict[str, dict] = {}

    for pedido in pedidos:
        estado = (pedido.get("estado") or "pendiente").strip().lower()
        reserva_estado = (pedido.get("reserva_estado") or "").strip().lower()
        items = pedido.get("items") or []
        total_items = int(pedido.get("total_items") or len(items) or 0)
        total_unidades = int(
            pedido.get("total_unidades")
            or sum(int(item.get("qty") or 0) for item in items)
            or 0
        )
        deposito_id = int(pedido.get("deposito_id") or 0)
        deposito_label = (
            pedido.get("deposito_codigo")
            or pedido.get("deposito_nombre")
            or (f"Deposito {deposito_id}" if deposito_id else "Sin deposito")
        )
        deposito_key = str(deposito_id or deposito_label)

        resumen["total_items"] += total_items
        resumen["total_unidades"] += total_unidades
        resumen["por_estado"][estado] = int(resumen["por_estado"].get(estado, 0)) + 1

        if estado == "pendiente":
            resumen["acciones"]["pendientes_aprobacion"] += 1
        if estado == "aprobado" and reserva_estado == "reservado":
            resumen["acciones"]["aprobados_para_despachar"] += 1
        if reserva_estado == "reservado":
            resumen["acciones"]["reservas_vigentes"] += 1

        dep = depositos.setdefault(
            deposito_key,
            {
                "deposito_id": deposito_id or None,
                "deposito": deposito_label,
                "pedidos": 0,
                "unidades": 0,
                "pendientes": 0,
                "para_despachar": 0,
            },
        )
        dep["pedidos"] += 1
        dep["unidades"] += total_unidades
        if estado == "pendiente":
            dep["pendientes"] += 1
        if estado == "aprobado" and reserva_estado == "reservado":
            dep["para_despachar"] += 1

    resumen["por_deposito"] = sorted(
        depositos.values(),
        key=lambda dep: (dep["para_despachar"], dep["pendientes"], dep["pedidos"]),
        reverse=True,
    )
    return resumen


@app.get("/api/pedidos/export.xlsx")
def exportar_pedidos_xlsx(
    authorization: str = Header(default=""),
    limit: int = 200,
    offset: int = 0,
    estado: str | None = None,
    solicitante: str | None = None,
    deposito_id: int | None = None,
):
    """Exporta a XLSX el historial de solicitudes segun los filtros del panel."""
    user = requerir_admin_o_operador(authorization)
    limit = max(1, min(int(limit or 200), 10000))
    offset = max(0, int(offset or 0))
    deposito_ids_scope = None
    if not user.get("admin"):
        permitidos = [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()]
        if deposito_id and int(deposito_id) not in permitidos:
            raise HTTPException(403, "No podés exportar pedidos de un depósito que no operás.")
        deposito_ids_scope = permitidos
    rows = pedidos_db.listar(
        limit=limit,
        offset=offset,
        estado=estado.strip() if estado else None,
        solicitante_mail=solicitante.strip() if solicitante else None,
        deposito_id=int(deposito_id) if deposito_id else None,
        deposito_ids=deposito_ids_scope,
    )
    pedidos = [pedidos_db.pedido_row_a_dict_legacy(r) for r in rows]

    resumen_headers = [
        "Pedido ID", "Numero", "Fecha", "Cliente/PDV", "Solicitante", "Estado",
        "Deposito", "Reserva", "Items", "Unidades", "Direccion", "Contacto", "Telefono", "Notas",
        "Editado de", "Mensaje estado", "Aprobado en", "Rechazado en", "Editado en",
    ]
    resumen_rows = [[
        p.get("pedido_id", ""),
        p.get("numero_pedido", ""),
        p.get("creado_en", ""),
        p.get("cliente", ""),
        p.get("solicitante_mail", ""),
        p.get("estado", ""),
        p.get("deposito_nombre") or p.get("deposito_codigo") or f"Deposito {p.get('deposito_id', 1)}",
        p.get("reserva_estado", "sin_reserva"),
        len(p.get("items") or []),
        sum(int(it.get("qty") or 0) for it in (p.get("items") or [])),
        p.get("direccion", ""),
        p.get("contacto_nombre", ""),
        p.get("contacto_tel", ""),
        p.get("notas", ""),
        p.get("editado_de", ""),
        p.get("estado_mensaje", ""),
        p.get("aprobado_en", ""),
        p.get("rechazado_en", ""),
        p.get("editado_en", ""),
    ] for p in pedidos]

    item_headers = ["Pedido ID", "Numero", "Codigo", "Descripcion", "Marca", "Tipo", "Cantidad"]
    item_rows = []
    for p in pedidos:
        for item in p.get("items") or []:
            item_rows.append([
                p.get("pedido_id", ""),
                p.get("numero_pedido", ""),
                item.get("c", ""),
                item.get("d", ""),
                item.get("m", ""),
                item.get("t", ""),
                int(item.get("qty") or 0),
            ])

    return _xlsx_response(
        f"historial_solicitudes_{_fecha_export()}.xlsx",
        [
            ("Solicitudes", resumen_headers, resumen_rows),
            ("Items", item_headers, item_rows),
        ],
    )


def _validar_deposito_pedido(deposito_id: int) -> dict:
    deposito_id = int(deposito_id or 0)
    if deposito_id <= 0:
        raise HTTPException(400, "Selecciona un deposito valido para el pedido.")

    depositos = stock_db.listar_depositos(cliente_id=2, solo_activos=True)
    for dep in depositos:
        if int(dep.get("id") or 0) == deposito_id:
            return dep
    raise HTTPException(400, f"Deposito {deposito_id} inexistente o inactivo.")


def _validar_deposito_admin(deposito_id: int) -> int:
    deposito_id = int(deposito_id or 0)
    if deposito_id <= 0:
        raise HTTPException(400, "Selecciona un deposito valido para operar stock.")

    depositos = stock_db.listar_depositos(cliente_id=2, solo_activos=True)
    if not any(int(dep.get("id") or 0) == deposito_id for dep in depositos):
        raise HTTPException(400, f"Deposito {deposito_id} inexistente o inactivo.")
    return deposito_id


@app.get("/api/admin/stock")
def admin_listar_stock(
    authorization: str = Header(default=""),
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    marca: str | None = None,
    tipo: str | None = None,
    canal: str | None = None,
    solo_disponible: bool = False,
    deposito_id: int = 1,
    vista: str = "deposito",
):
    """
    Listado admin-only de stock WMS.
    Solo lectura: no reserva, no ajusta y no toca pedidos.
    """
    requerir_admin(authorization)
    limit = max(1, min(int(limit or 200), 1000))
    offset = max(0, int(offset or 0))
    consolidado = (vista or "").strip().lower() == "consolidado" or int(deposito_id or 0) == 0
    deposito_param = None if consolidado else max(1, int(deposito_id or 1))
    rows = stock_db.listar_stock(
        cliente_id=2,
        deposito_id=deposito_param,
        consolidado=consolidado,
        limit=limit,
        offset=offset,
        q=q,
        marca=marca,
        tipo=tipo,
        canal=canal,
        solo_disponible=bool(solo_disponible),
    )
    return {
        "count": len(rows),
        "limit": limit,
        "offset": offset,
        "deposito_id": deposito_param,
        "vista": "consolidado" if consolidado else "deposito",
        "items": rows,
    }


@app.get("/api/admin/stock/export.xlsx")
def admin_exportar_stock_xlsx(
    authorization: str = Header(default=""),
    limit: int = 300,
    offset: int = 0,
    q: str | None = None,
    marca: str | None = None,
    tipo: str | None = None,
    canal: str | None = None,
    solo_disponible: bool = False,
    deposito_id: int = 1,
    vista: str = "deposito",
):
    """Exporta a XLSX el inventario WMS segun filtros visibles del panel admin."""
    requerir_admin(authorization)
    limit = max(1, min(int(limit or 300), 10000))
    offset = max(0, int(offset or 0))
    consolidado = (vista or "").strip().lower() == "consolidado" or int(deposito_id or 0) == 0
    deposito_param = None if consolidado else max(1, int(deposito_id or 1))
    rows = stock_db.listar_stock(
        cliente_id=2,
        deposito_id=deposito_param,
        consolidado=consolidado,
        limit=limit,
        offset=offset,
        q=q,
        marca=marca,
        tipo=tipo,
        canal=canal,
        solo_disponible=bool(solo_disponible),
    )

    headers = [
        "Codigo", "Descripcion", "Marca", "Tipo", "Categoria", "Rubro", "Subrubro",
        "Medidas", "Canal", "Unidad de medida", "Deposito", "Stock total",
        "Reservado", "Disponible", "Estado", "Origen codigo", "ID PEDEVE", "Foto",
    ]
    data_rows = [[
        row.get("codigo_externo", ""),
        row.get("descripcion", ""),
        row.get("marca", ""),
        row.get("tipo", ""),
        row.get("categoria", ""),
        row.get("rubro", ""),
        row.get("subrubro", ""),
        row.get("medidas", ""),
        row.get("canal", ""),
        row.get("unidad", ""),
        row.get("deposito_nombre", "Consolidado" if consolidado else ""),
        int(row.get("stock_total") or 0),
        int(row.get("stock_reservado") or 0),
        int(row.get("stock_disponible") or 0),
        row.get("estado_producto", "ACTIVO"),
        row.get("origen_codigo", ""),
        row.get("sulg_articulo_id", ""),
        row.get("foto_url", ""),
    ] for row in rows]

    return _xlsx_response(
        f"inventario_wms_{_fecha_export()}.xlsx",
        [("Inventario WMS", headers, data_rows)],
    )


def _row_stock_a_slim(row: dict) -> dict:
    """
    Convierte un row del listado de stock de Supabase al shape slim que consume
    el catalogo (mismo shape que stock.json para que el JSX no tenga que decidir
    fuente). El id debe ser numerico porque el frontend usa parseInt en handlers.
    Para productos sin sulg_articulo_id (origen Dreamco interno), derivamos un
    int estable desde los primeros 12 hex del UUID -> cabe en JS Number (max 2^53).
    """
    sulg_id = row.get("sulg_articulo_id")
    producto_id = str(row.get("producto_id") or "")
    if sulg_id is None:
        sulg_id = int(producto_id.replace("-", "")[:12], 16) if producto_id else 0
    fecha = row.get("fecha_ingreso")
    fecha_iso = fecha.isoformat() if hasattr(fecha, "isoformat") else (str(fecha) if fecha else "")
    foto_ext = (row.get("foto_ext") or "jpg").lower().lstrip(".") or "jpg"
    return {
        "id": int(sulg_id),
        "c": row.get("codigo_externo") or "",
        "d": row.get("descripcion") or "",
        "s": int(row.get("stock_total") or 0),
        "a": int(row.get("stock_disponible") or 0),
        "m": (row.get("marca") or "").strip() or "Sin marca",
        "t": (row.get("tipo") or "").strip() or "Sin tipo",
        "r": row.get("rubro") or "",
        "u": row.get("unidad") or "Unidades",
        "f": row.get("foto_url") or "",
        "x": row.get("medidas") or "",
        "n": fecha_iso,
        "k": row.get("canal") or "",
        "e": foto_ext,
    }


def _ultimo_snapshot_sulg_iso() -> str | None:
    snapshots = sorted(Path("data").glob("sulg_stock_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not snapshots:
        return None
    return datetime.fromtimestamp(snapshots[0].stat().st_mtime).isoformat()


@app.get("/api/catalogo/stock")
def catalogo_stock(
    deposito_id: int,
    authorization: str = Header(default=""),
):
    """
    Stock disponible en un deposito, en shape slim para el catalogo.
    Reemplaza /data/stock.json cuando el frontend tiene selector de deposito.
    Solo items con stock_total > 0; el JSX filtra ademas por disponible > 0.
    """
    requerir_usuario_jwt(authorization)
    _validar_deposito_pedido(deposito_id)
    rows = stock_db.listar_stock(
        cliente_id=2,
        deposito_id=int(deposito_id),
        limit=10000,
        offset=0,
    )
    # Devolvemos todos los productos del deposito (incluso con stock=0). El frontend
    # filtra "disponibles" para la grilla, pero necesita el universo completo para
    # resolver IDs en modo EDITAR cuando un item del backup ya quedo en cero.
    items = [_row_stock_a_slim(r) for r in rows]
    return {
        "count": len(items),
        "items": items,
        "deposito_id": int(deposito_id),
        "stock_updated_at": _ultimo_snapshot_sulg_iso(),
    }


@app.get("/api/depositos")
def listar_depositos_publico(authorization: str = Header(default="")):
    """
    Listado de depositos activos disponibles para crear pedidos.
    Requiere sesion (cualquier usuario verificado), no admin.
    Devuelve solo los campos minimos necesarios para el selector.
    """
    requerir_usuario_jwt(authorization)
    rows = stock_db.listar_depositos(cliente_id=2, solo_activos=True)
    items = [{"id": r["id"], "codigo": r["codigo"], "nombre": r["nombre"]} for r in rows]
    return {"count": len(items), "items": items}


@app.get("/api/admin/depositos")
def admin_listar_depositos(
    authorization: str = Header(default=""),
    solo_activos: bool = True,
):
    """Listado admin-only de depositos para filtros y gestion de stock."""
    requerir_admin(authorization)
    rows = stock_db.listar_depositos(cliente_id=2, solo_activos=bool(solo_activos))
    return {
        "count": len(rows),
        "items": rows,
    }


@app.post("/api/admin/depositos")
def admin_crear_deposito(
    body: DepositoCreateIn,
    authorization: str = Header(default=""),
):
    """Crea un deposito admin-only para stock POP."""
    requerir_admin(authorization)
    try:
        item = stock_depositos.crear_deposito(
            cliente_id=2,
            nombre=body.nombre,
            codigo=body.codigo,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True, "item": item}


@app.put("/api/admin/depositos/{deposito_id}")
def admin_actualizar_deposito(
    deposito_id: int,
    body: DepositoUpdateIn,
    authorization: str = Header(default=""),
):
    """Edita nombre/codigo/estado de un deposito admin-only."""
    requerir_admin(authorization)
    try:
        item = stock_depositos.actualizar_deposito(
            cliente_id=2,
            deposito_id=deposito_id,
            nombre=body.nombre,
            codigo=body.codigo,
            activo=bool(body.activo),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True, "item": item}


@app.post("/api/admin/stock/transferencias")
def admin_transferir_stock(
    body: StockTransferenciaIn,
    request: Request,
    authorization: str = Header(default=""),
):
    """Transfiere stock disponible entre dos depositos."""
    user = requerir_admin(authorization)
    try:
        return stock_transferencias.transferir_stock(
            cliente_id=2,
            producto_codigo=body.codigo_externo,
            deposito_origen_id=body.deposito_origen_id,
            deposito_destino_id=body.deposito_destino_id,
            cantidad=int(body.cantidad),
            motivo=body.motivo,
            usuario=user.get("mail", ""),
            actor_user=user,
            request=request,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/admin/stock/transferencias")
def admin_listar_transferencias_stock(
    authorization: str = Header(default=""),
    limit: int = 50,
    offset: int = 0,
    producto_codigo: str | None = None,
    deposito_origen_id: int | None = None,
    deposito_destino_id: int | None = None,
):
    """Historial admin-only de transferencias entre depositos."""
    requerir_admin(authorization)
    limit = max(1, min(int(limit or 50), 500))
    offset = max(0, int(offset or 0))
    rows = stock_transferencias.listar_transferencias(
        cliente_id=2,
        producto_codigo=producto_codigo,
        deposito_origen_id=deposito_origen_id,
        deposito_destino_id=deposito_destino_id,
        limit=limit,
        offset=offset,
    )
    return {
        "count": len(rows),
        "limit": limit,
        "offset": offset,
        "items": rows,
    }


@app.get("/api/admin/stock/{codigo_externo}/movimientos")
def admin_listar_movimientos_stock(
    codigo_externo: str,
    authorization: str = Header(default=""),
    limit: int = 100,
    offset: int = 0,
    deposito_id: int = 1,
    vista: str = "deposito",
):
    """
    Historial admin-only de movimientos para un codigo externo.
    En Fase 6C puede devolver lista vacia porque la carga inicial no genera movimientos.
    """
    requerir_admin(authorization)
    codigo = (codigo_externo or "").strip()
    if not codigo:
        raise HTTPException(400, "Falta codigo_externo.")
    limit = max(1, min(int(limit or 100), 500))
    offset = max(0, int(offset or 0))
    consolidado = (vista or "").strip().lower() == "consolidado" or int(deposito_id or 0) == 0
    deposito_param = None if consolidado else max(1, int(deposito_id or 1))
    rows = stock_db.listar_movimientos_producto(
        cliente_id=2,
        deposito_id=deposito_param,
        codigo_externo=codigo,
        limit=limit,
        offset=offset,
    )
    return {
        "codigo_externo": codigo,
        "count": len(rows),
        "limit": limit,
        "offset": offset,
        "deposito_id": deposito_param,
        "vista": "consolidado" if consolidado else "deposito",
        "items": rows,
    }


@app.post("/api/admin/productos")
def admin_crear_producto_pop(
    body: ProductoPopCreateIn,
    request: Request,
    authorization: str = Header(default=""),
    deposito_id: int = 1,
):
    """
    Alta admin de ficha maestra POP.
    Si trae stock_inicial, lo registra como movimiento ENTRADA.
    """
    user = requerir_admin(authorization)
    deposito_id = _validar_deposito_admin(deposito_id)
    try:
        return stock_productos.crear_producto_pop(
            cliente_id=2,
            deposito_id=deposito_id,
            codigo_externo=body.codigo_externo,
            sku_interno=body.sku_interno,
            sulg_articulo_id=body.sulg_articulo_id,
            descripcion=body.descripcion,
            marca=body.marca,
            tipo=body.tipo,
            categoria=body.categoria,
            rubro=body.rubro,
            subrubro=body.subrubro,
            medidas=body.medidas,
            canal=body.canal,
            unidad=body.unidad,
            activo=body.activo,
            estado_producto=body.estado_producto,
            origen_codigo=body.origen_codigo,
            foto_url=body.foto_url,
            foto_ext=body.foto_ext,
            stock_inicial=int(body.stock_inicial or 0),
            motivo=body.motivo,
            usuario=user.get("mail", ""),
            actor_user=user,
            request=request,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/admin/productos/opciones")
def admin_producto_opciones(
    authorization: str = Header(default=""),
):
    """Opciones existentes para selects de ficha producto."""
    requerir_admin(authorization)
    return stock_productos.listar_opciones_producto(cliente_id=2)


@app.get("/api/admin/productos/sugerir-codigo")
def admin_sugerir_codigo_producto(
    authorization: str = Header(default=""),
    marca: str = "",
    tipo: str = "",
    origen_codigo: str = "INTERNO_DREAMCO",
):
    """Sugiere un codigo no reservado; la DB sigue validando unicidad al guardar."""
    requerir_admin(authorization)
    return stock_productos.sugerir_codigo_producto(
        cliente_id=2,
        marca=marca,
        tipo=tipo,
        origen_codigo=origen_codigo,
    )


@app.put("/api/admin/productos/{codigo_externo}")
def admin_actualizar_producto_pop(
    codigo_externo: str,
    body: ProductoPopUpdateIn,
    request: Request,
    authorization: str = Header(default=""),
):
    """
    Edicion admin de datos maestros POP. No modifica stock_actual.
    """
    user = requerir_admin(authorization)
    try:
        return stock_productos.actualizar_producto_pop(
            cliente_id=2,
            codigo_externo=codigo_externo,
            sku_interno=body.sku_interno,
            sulg_articulo_id=body.sulg_articulo_id,
            descripcion=body.descripcion,
            marca=body.marca,
            tipo=body.tipo,
            categoria=body.categoria,
            rubro=body.rubro,
            subrubro=body.subrubro,
            medidas=body.medidas,
            canal=body.canal,
            unidad=body.unidad,
            activo=body.activo,
            estado_producto=body.estado_producto,
            origen_codigo=body.origen_codigo,
            foto_url=body.foto_url,
            foto_ext=body.foto_ext,
            motivo=body.motivo,
            usuario=user.get("mail", ""),
            actor_user=user,
            request=request,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/admin/stock/{codigo_externo}/movimientos")
def admin_crear_movimiento_stock(
    codigo_externo: str,
    body: StockMovimientoIn,
    request: Request,
    authorization: str = Header(default=""),
    deposito_id: int = 1,
):
    """
    Crea un movimiento manual admin de stock.
    Fase 6E: solo ENTRADA y ajustes. No reservas, liberaciones ni salidas.
    """
    user = requerir_admin(authorization)
    codigo = (codigo_externo or "").strip()
    if not codigo:
        raise HTTPException(400, "Falta codigo_externo.")

    tipo = (body.tipo_movimiento or "").strip().upper()
    if tipo not in {"ENTRADA", "AJUSTE_POSITIVO", "AJUSTE_NEGATIVO"}:
        raise HTTPException(
            400,
            "tipo_movimiento invalido para ajuste manual. Permitidos: ENTRADA, AJUSTE_POSITIVO, AJUSTE_NEGATIVO.",
        )

    motivo = (body.motivo or "").strip()
    if not motivo:
        raise HTTPException(400, "El motivo es obligatorio.")

    deposito_id = _validar_deposito_admin(deposito_id)

    try:
        return stock_movimientos.registrar_movimiento_stock(
            cliente_id=2,
            deposito_id=deposito_id,
            producto_codigo=codigo,
            tipo_movimiento=tipo,
            cantidad=int(body.cantidad),
            motivo=motivo,
            usuario=user.get("mail", ""),
            referencia_externa="admin_manual",
            actor_user=user,
            request=request,
            metadata={"source": "admin_stock_panel"},
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ==================== WHITELIST ADMIN (Fase 6K-D) ====================

@app.get("/api/admin/whitelist")
def admin_listar_whitelist(
    authorization: str = Header(default=""),
    limit: int = 100,
    offset: int = 0,
):
    """Lista registros de whitelist con paginación. Solo admin."""
    requerir_admin(authorization)
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    rows = auth.db_query(
        """SELECT mail, nombre_sugerido, telefono_sugerido, admin,
                  canales, tipos, depositos_operador, notas, agregado_en
           FROM whitelist
           ORDER BY agregado_en DESC
           LIMIT %s OFFSET %s""",
        (limit, offset),
    )
    total_row = auth.db_query_one("SELECT COUNT(*) AS n FROM whitelist", ())
    return {"items": rows or [], "total": (total_row["n"] if total_row else 0)}


@app.post("/api/admin/whitelist")
def admin_crear_whitelist(
    body: WhitelistEntradaIn,
    authorization: str = Header(default=""),
):
    """
    Crea entrada en whitelist.
    - Si el usuario ya existe: sincroniza permisos, NO manda invitación.
    - Si no existe y enviar_invitacion=True: manda mail de bienvenida.
    """
    requerir_admin(authorization)
    mail_l = body.mail.strip().lower()
    existing = auth.db_query_one(
        "SELECT mail FROM whitelist WHERE lower(mail) = %s", (mail_l,)
    )
    if existing:
        raise HTTPException(400, "El mail ya está en la whitelist.")
    auth.db_query(
        """INSERT INTO whitelist
               (mail, nombre_sugerido, telefono_sugerido, admin,
                canales, tipos, depositos_operador, notas)
           VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s)""",
        (
            mail_l,
            body.nombre_sugerido.strip(),
            body.telefono_sugerido.strip(),
            body.admin,
            json.dumps(body.canales),
            json.dumps(body.tipos),
            json.dumps(body.depositos_operador),
            body.notas.strip(),
        ),
    )
    user = auth.buscar_usuario(mail_l)
    if user:
        auth.sincronizar_rol_desde_whitelist(user)
    elif body.enviar_invitacion:
        auth.mail_invitacion(mail_l, body.nombre_sugerido.strip())
    return {"ok": True, "mail": mail_l}


@app.put("/api/admin/whitelist/{mail}")
def admin_actualizar_whitelist(
    mail: str,
    body: WhitelistEntradaIn,
    authorization: str = Header(default=""),
):
    """Actualiza whitelist. Sincroniza permisos al usuario si ya se registró."""
    requerir_admin(authorization)
    mail_l = mail.strip().lower()
    existing = auth.db_query_one(
        "SELECT mail FROM whitelist WHERE lower(mail) = %s", (mail_l,)
    )
    if not existing:
        raise HTTPException(404, "El mail no está en la whitelist.")
    auth.db_query(
        """UPDATE whitelist
           SET nombre_sugerido = %s, telefono_sugerido = %s, admin = %s,
               canales = %s::jsonb, tipos = %s::jsonb,
               depositos_operador = %s::jsonb, notas = %s
           WHERE lower(mail) = %s""",
        (
            body.nombre_sugerido.strip(),
            body.telefono_sugerido.strip(),
            body.admin,
            json.dumps(body.canales),
            json.dumps(body.tipos),
            json.dumps(body.depositos_operador),
            body.notas.strip(),
            mail_l,
        ),
    )
    user = auth.buscar_usuario(mail_l)
    if user:
        auth.sincronizar_rol_desde_whitelist(user)
    return {"ok": True}


@app.delete("/api/admin/whitelist/{mail}")
def admin_eliminar_whitelist(
    mail: str,
    authorization: str = Header(default=""),
):
    """
    Elimina de whitelist. No toca la tabla users — el usuario conserva su cuenta
    pero no podrá registrarse de nuevo ni renovar permisos por whitelist.
    """
    requerir_admin(authorization)
    mail_l = mail.strip().lower()
    existing = auth.db_query_one(
        "SELECT mail FROM whitelist WHERE lower(mail) = %s", (mail_l,)
    )
    if not existing:
        raise HTTPException(404, "El mail no está en la whitelist.")
    auth.db_query("DELETE FROM whitelist WHERE lower(mail) = %s", (mail_l,))
    return {"ok": True}


@app.post("/api/admin/whitelist/bulk")
def admin_whitelist_bulk(
    body: WhitelistBulkIn,
    authorization: str = Header(default=""),
):
    """
    Agrega o quita un valor de canales/tipos en TODAS las entradas que ya
    tienen lista explícita (array no vacío). Las entradas con [] quedan
    intactas — ya tienen acceso irrestricto y no deben convertirse en
    restringidas.
    Después de cada UPDATE, sincroniza los usuarios ya registrados.
    """
    requerir_admin(authorization)
    if body.campo not in ("canales", "tipos"):
        raise HTTPException(400, "campo debe ser 'canales' o 'tipos'.")
    if body.operacion not in ("agregar", "quitar"):
        raise HTTPException(400, "operacion debe ser 'agregar' o 'quitar'.")

    valor_json = json.dumps([body.valor])

    if body.operacion == "agregar":
        auth.db_query(
            f"""UPDATE whitelist
                SET {body.campo} = {body.campo} || %s::jsonb
                WHERE jsonb_array_length({body.campo}) > 0
                  AND NOT {body.campo} @> %s::jsonb""",
            (valor_json, valor_json),
        )
    else:  # quitar
        auth.db_query(
            f"""UPDATE whitelist
                SET {body.campo} = (
                    SELECT COALESCE(jsonb_agg(v), '[]'::jsonb)
                    FROM jsonb_array_elements({body.campo}) v
                    WHERE v::text != %s
                )
                WHERE {body.campo} @> %s::jsonb""",
            (json.dumps(body.valor), valor_json),
        )

    # Sincronizar usuarios afectados
    afectados = auth.db_query(
        f"""SELECT mail FROM whitelist
            WHERE jsonb_array_length({body.campo}) > 0""",
        (),
    )
    for row in (afectados or []):
        user = auth.buscar_usuario(row["mail"])
        if user:
            auth.sincronizar_rol_desde_whitelist(user)

    total_row = auth.db_query_one(
        "SELECT COUNT(*) AS n FROM whitelist", ()
    )
    return {"ok": True, "afectadas": total_row["n"] if total_row else 0}


@app.get("/api/diff/latest")
def get_latest_diff():
    """
    Devuelve el diff_*.json mas reciente de data/, con altas y bajas transformadas
    al shape slim (mismo que stock.json) para que el frontend las muestre igual
    que cualquier item del catalogo.

    Si no hay diff todavia (proyecto recien instalado o primera corrida),
    devuelve {disponible: false}.
    """
    diffs = sorted(Path("data").glob("diff_*.json"), reverse=True)
    if not diffs:
        return {"disponible": False}

    try:
        with open(diffs[0], encoding="utf-8") as fh:
            diff = json.load(fh)
    except (json.JSONDecodeError, OSError) as e:
        log.warning(f"No pude leer {diffs[0].name}: {e}")
        return {"disponible": False, "error": str(e)}

    return {
        "disponible": True,
        "archivo": diffs[0].name,
        "corrida_actual": diff.get("corrida_actual"),
        "corrida_anterior": diff.get("corrida_anterior"),
        "fecha_diff": diff.get("fecha_diff"),
        "totales": diff.get("totales", {"altas": 0, "bajas": 0, "cambios_stock": 0}),
        "altas": [_item_raw_a_slim(it) for it in diff.get("altas", [])],
        "bajas": [_item_raw_a_slim(it) for it in diff.get("bajas", [])],
        "cambios_stock": diff.get("cambios_stock", []),
    }


def _pagina_confirmacion(titulo: str, mensaje_html: str, accent: str = "#2E2E7F") -> str:
    """
    Mini HTML de respuesta al aprobador/rechazador cuando clickea un link del mail.
    `mensaje_html` se renderiza tal cual (acepta <b>, <br>, etc.) — los callers
    DEBEN escapar las partes dinamicas con html_escape antes de pasarlo.
    """
    back_url = f"{FRONTEND_URL}/"
    titulo_safe = html_escape(titulo)
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo_safe} · Dreamco POP</title></head>
<body style="margin:0;padding:0;background:#FAFAF7;font-family:-apple-system,'Segoe UI',system-ui,sans-serif;color:#1A1A40;min-height:100vh;display:flex;align-items:center;justify-content:center">
  <div style="max-width:520px;padding:40px 32px;background:#FFFFFF;border:1px solid #E0DED8;border-top:4px solid {accent};text-align:center">
    <img src="{FRONTEND_URL}/LOGO_DREAMCO.png" alt="Dreamco" width="56" height="56" style="display:block;margin:0 auto 16px" />
    <div style="font-size:10px;letter-spacing:0.25em;color:{accent};text-transform:uppercase;font-weight:700;margin-bottom:8px">Dreamco POP</div>
    <h1 style="font-size:24px;margin:0 0 14px;color:{accent};font-weight:700">{titulo_safe}</h1>
    <p style="color:#1A1A40;font-size:14px;line-height:1.5;margin:0 0 24px">{mensaje_html}</p>
    <a href="{back_url}" style="display:inline-block;padding:12px 24px;background:{accent};color:#FFFFFF;text-decoration:none;font-family:Consolas,monospace;font-size:12px;font-weight:700;letter-spacing:0.08em">← VOLVER AL CATÁLOGO</a>
  </div>
</body></html>"""


@app.get("/api/pedido/{pedido_id}")
def obtener_pedido(pedido_id: str, token: str = ""):
    """
    Devuelve el JSON del pedido para que el frontend lo cargue en el carrito
    cuando el aprobador clickea EDITAR → /?edit={pedido_id}.
    """
    ok, _ = _validar_workflow_token(token, "editar", pedido_id)
    if not ok:
        raise HTTPException(403, "Link de edicion invalido o vencido.")
    _, data = cargar_pedido_backup(pedido_id)
    validar_pedido_editable(data)
    return data


@app.get("/api/pedido/{pedido_id}/aprobar", response_class=HTMLResponse)
def aprobar_pedido(pedido_id: str, token: str = ""):
    ok, _ = _validar_workflow_token(token, "aprobar", pedido_id)
    if not ok:
        return _respuesta_workflow_invalido()
    path, data = cargar_pedido_backup(pedido_id)
    estado_actual = data.get("estado", "pendiente")
    if estado_actual == "aprobado":
        return HTMLResponse(_pagina_confirmacion(
            "Ya estaba aprobado",
            f"Este pedido de <b>{html_escape(data.get('cliente', '-'))}</b> ya había sido aprobado. No se duplicó la notificación.",
            accent="#059669",
        ))
    if estado_actual != "pendiente":
        return _respuesta_accion_no_disponible(data, "aprobar", "#6B6B7E")
    actualizar_estado_backup(path, data, "aprobado")
    data["prefijo_evento_actual"] = "A"
    if path and path.exists():
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    enviar_mail_estado(data, "aprobado")
    num = data.get('numero_pedido', pedido_id)
    log.info(f"[A] Pedido {num} APROBADO")
    return HTMLResponse(_pagina_confirmacion(
        f"✓ Pedido aprobado",
        f"Pedido <b>n° {html_escape(num)}</b> de <b>{html_escape(data.get('cliente', '-'))}</b> ({len(data.get('items', []))} items). "
        "Se envió mail de confirmación al equipo.",
        accent="#059669",
    ))


def liberar_reserva_si_corresponde(
    data: dict,
    *,
    motivo: str,
    usuario: str,
    actor_user: dict | None = None,
    request: Request | None = None,
) -> None:
    if (data.get("reserva_estado") or "") != "reservado":
        return

    pedido_id = data.get("pedido_id") or ""
    numero = data.get("numero_pedido") or pedido_id
    if not pedido_id or not numero:
        raise ValueError("pedido_ref_requerido")

    with pedidos_db.transaction_conn() as conn:
        stock_reservas.liberar_reserva_pedido(
            conn=conn,
            cliente_id=int(data.get("cliente_id") or 2),
            deposito_id=int(data.get("deposito_id") or 1),
            pedido_ref=numero,
            items=data.get("items") or [],
            usuario=usuario,
            motivo=motivo,
            actor_user=actor_user,
            request=request,
        )
        pedidos_db.actualizar_reserva_estado(pedido_id, "liberado", conn=conn)
    data["reserva_estado"] = "liberado"


def _pagina_form_rechazo(pedido_id: str, data: dict, token: str = "") -> str:
    """Pagina con form para que el aprobador escriba el motivo del rechazo."""
    cliente = html_escape(data.get("cliente", "-"))
    n_items = len(data.get("items", []))
    total_u = sum(it.get("qty", 0) for it in data.get("items", []))
    action_url = f"{BACKEND_URL}/api/pedido/{pedido_id}/rechazar?token={token}"
    back_url = f"{FRONTEND_URL}/"
    items_preview = "".join(
        f'<li style="padding:4px 0;font-family:Consolas,monospace;font-size:12px;color:#1A1A40">'
        f'<b>{html_escape(it.get("c",""))}</b> &middot; {html_escape((it.get("d","") or "")[:60])} '
        f'<span style="color:#E85050;font-weight:700">&times;{html_escape(it.get("qty",""))}</span>'
        f'</li>'
        for it in data.get("items", [])[:8]
    )
    mas = f'<li style="color:#888;font-size:11px;padding-top:6px">+ {len(data.get("items", []))-8} items más…</li>' if len(data.get("items", [])) > 8 else ""

    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rechazar pedido · Dreamco POP</title></head>
<body style="margin:0;padding:0;background:#FAFAF7;font-family:-apple-system,'Segoe UI',system-ui,sans-serif;color:#1A1A40;min-height:100vh">
  <div style="max-width:560px;margin:40px auto;padding:40px 32px;background:#FFFFFF;border:1px solid #E0DED8;border-top:4px solid #DC2626">
    <img src="{FRONTEND_URL}/LOGO_DREAMCO.png" alt="Dreamco" width="52" height="52" style="display:block;margin:0 auto 16px" />
    <div style="font-size:10px;letter-spacing:0.25em;color:#DC2626;text-transform:uppercase;font-weight:700;text-align:center;margin-bottom:6px">Dreamco POP · Rechazar</div>
    <h1 style="font-size:22px;margin:0 0 6px;color:#DC2626;font-weight:700;text-align:center">Rechazar pedido</h1>
    <div style="text-align:center;color:#6B6B7E;font-size:13px;margin-bottom:24px">
      <b style="color:#1A1A40">{cliente}</b> &middot; {n_items} items &middot; {total_u} u.
    </div>
    <div style="background:#F3EEE0;padding:14px 18px;border-left:4px solid #E85050;margin-bottom:24px">
      <div style="font-size:10px;letter-spacing:0.1em;color:#E85050;text-transform:uppercase;font-weight:700;margin-bottom:6px">Items del pedido</div>
      <ul style="margin:0;padding-left:18px;list-style:none">{items_preview}{mas}</ul>
    </div>
    <form method="post" action="{action_url}" style="margin:0">
      <label for="motivo" style="display:block;font-family:Consolas,monospace;font-size:11px;letter-spacing:0.1em;color:#2E2E7F;text-transform:uppercase;font-weight:700;margin-bottom:8px">
        Motivo del rechazo <span style="color:#DC2626">*</span>
      </label>
      <textarea id="motivo" name="motivo" required minlength="5" rows="4" placeholder="Ej: Stock insuficiente para la sucursal destino, se sugiere pedir ARI137 en lugar de ARI128..." style="width:100%;box-sizing:border-box;padding:12px 14px;font-family:inherit;font-size:14px;border:1.5px solid #2E2E7F;color:#1A1A40;background:#FAFAF7;resize:vertical;outline:none"></textarea>
      <div style="display:flex;gap:10px;margin-top:20px">
        <a href="{back_url}" style="flex:1;text-align:center;padding:14px 16px;background:#FFFFFF;color:#6B6B7E;text-decoration:none;font-family:Consolas,monospace;font-size:12px;font-weight:500;letter-spacing:0.08em;border:1.5px solid #E0DED8;text-transform:uppercase">Cancelar</a>
        <button type="submit" style="flex:2;padding:14px 16px;background:#DC2626;color:#FFFFFF;border:1.5px solid #DC2626;font-family:Consolas,monospace;font-size:12px;font-weight:700;letter-spacing:0.08em;cursor:pointer;text-transform:uppercase">Confirmar rechazo</button>
      </div>
    </form>
    <p style="font-size:11px;color:#6B6B7E;margin:18px 0 0;text-align:center">El motivo se incluye en el mail de notificación al equipo.</p>
  </div>
</body></html>"""


@app.get("/api/pedido/{pedido_id}/rechazar", response_class=HTMLResponse)
def rechazar_pedido_form(pedido_id: str, token: str = ""):
    """GET → muestra formulario para que el aprobador ingrese el motivo del rechazo."""
    ok, _ = _validar_workflow_token(token, "rechazar", pedido_id)
    if not ok:
        return _respuesta_workflow_invalido()
    path, data = cargar_pedido_backup(pedido_id)
    estado_actual = data.get("estado", "pendiente")
    if estado_actual == "rechazado":
        motivo_prev = data.get("rechazado_mensaje", "")
        mensaje = f"Este pedido de <b>{html_escape(data.get('cliente', '-'))}</b> ya había sido rechazado."
        if motivo_prev:
            mensaje += f'<br><br><b>Motivo registrado:</b><br><span style="color:#6B6B7E;font-style:italic">{html_escape(motivo_prev)}</span>'
        return HTMLResponse(_pagina_confirmacion("Ya estaba rechazado", mensaje, accent="#DC2626"))
    if estado_actual != "pendiente":
        return _respuesta_accion_no_disponible(data, "rechazar", "#6B6B7E")
    return HTMLResponse(_pagina_form_rechazo(pedido_id, data, token))


@app.post("/api/pedido/{pedido_id}/rechazar", response_class=HTMLResponse)
def rechazar_pedido_post(pedido_id: str, token: str = "", motivo: str = Form("")):
    """POST → procesa el form: valida motivo, rechaza el pedido y manda mail."""
    ok, _ = _validar_workflow_token(token, "rechazar", pedido_id)
    if not ok:
        return _respuesta_workflow_invalido()
    path, data = cargar_pedido_backup(pedido_id)
    estado_actual = data.get("estado", "pendiente")
    if estado_actual == "rechazado":
        return HTMLResponse(_pagina_confirmacion(
            "Ya estaba rechazado",
            f"Este pedido de <b>{html_escape(data.get('cliente', '-'))}</b> ya había sido rechazado.",
            accent="#DC2626",
        ))
    if estado_actual != "pendiente":
        return _respuesta_accion_no_disponible(data, "rechazar", "#6B6B7E")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        return HTMLResponse(
            _pagina_form_rechazo(pedido_id, data, token).replace(
                '<form method="post"',
                '<div style="background:#FEE2E2;color:#991B1B;padding:12px 14px;margin-bottom:14px;font-size:13px;border-left:3px solid #DC2626"><b>⚠ Motivo muy corto</b> (mínimo 5 caracteres).</div><form method="post"',
                1,
            ),
            status_code=400,
        )
    liberar_reserva_si_corresponde(
        data,
        motivo=f"Rechazo pedido {data.get('numero_pedido', pedido_id)}: {motivo}",
        usuario=data.get("solicitante_mail") or "sistema@dreamco.com.ar",
    )
    actualizar_estado_backup(path, data, "rechazado", mensaje=motivo)
    data["prefijo_evento_actual"] = "R"
    if path and path.exists():
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    enviar_mail_estado(data, "rechazado", mensaje=motivo)
    num = data.get('numero_pedido', pedido_id)
    log.info(f"[R] Pedido {num} RECHAZADO — motivo: {motivo!r}")
    return HTMLResponse(_pagina_confirmacion(
        "✗ Pedido rechazado",
        f"Pedido <b>n° {html_escape(num)}</b> de <b>{html_escape(data.get('cliente', '-'))}</b>.<br><br>"
        f"<b>Motivo registrado:</b><br><span style=\"color:#6B6B7E;font-style:italic\">{html_escape(motivo)}</span><br><br>"
        "Se envió mail de notificación al equipo con el motivo incluido.",
        accent="#DC2626",
    ))


@app.post("/api/pedido/{pedido_id}/despachar")
def despachar_pedido(pedido_id: str, authorization: str = Header(default="")):
    """
    Marca un pedido como despachado: registra SALIDA por cada item (consume la
    reserva) y cambia estado a 'despachado'. Solo puede ejecutarse por el
    operador del deposito o por un admin. Requiere estado='aprobado' y
    reserva_estado='reservado' (defensa contra doble despacho).
    """
    path, data = cargar_pedido_backup(pedido_id)

    deposito_id = int(data.get("deposito_id") or 1)
    user = requerir_operador_de_deposito(authorization, deposito_id)

    estado_actual = (data.get("estado") or "").lower()
    if estado_actual != "aprobado":
        raise HTTPException(400, f"Solo se pueden despachar pedidos aprobados. Estado actual: {estado_actual or 'desconocido'}.")

    reserva_actual = (data.get("reserva_estado") or "").lower()
    if reserva_actual != "reservado":
        raise HTTPException(400, f"La reserva del pedido no esta vigente (estado de reserva: {reserva_actual or 'desconocido'}).")

    numero = data.get("numero_pedido") or pedido_id
    items = data.get("items") or []
    if not items:
        raise HTTPException(400, "El pedido no tiene items que despachar.")

    despachado_por = user.get("mail", "") or "sistema@dreamco.com.ar"

    try:
        with pedidos_db.transaction_conn() as conn:
            stock_reservas.consumir_reserva_pedido(
                conn=conn,
                cliente_id=int(data.get("cliente_id") or 2),
                deposito_id=deposito_id,
                pedido_ref=numero,
                items=items,
                usuario=despachado_por,
                motivo=f"Despacho pedido {numero}",
                actor_user=user,
            )
            pedidos_db.actualizar_reserva_estado(data.get("pedido_id") or pedido_id, "consumido", conn=conn)
            pedidos_db.marcar_despachado(
                data.get("pedido_id") or pedido_id,
                despachado_por=despachado_por,
                conn=conn,
            )
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    # Sincronizar el JSON local (fuente de respaldo) si existe.
    data["estado"] = "despachado"
    data["reserva_estado"] = "consumido"
    data["despachado_en"] = datetime.now().isoformat()
    data["despachado_por"] = despachado_por
    data["prefijo_evento_actual"] = "D"
    if path and path.exists():
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    log.info(f"[D] Pedido {numero} DESPACHADO — operador={despachado_por} deposito={deposito_id}")

    # Notificacion opcional al solicitante (best-effort, no rompe si SMTP falla).
    try:
        enviar_mail_estado(data, "despachado", mensaje=f"Despachado por {despachado_por}")
    except Exception as e:
        log.warning(f"[D] No se pudo enviar mail de despacho para {numero}: {e}")

    return {
        "ok": True,
        "status": "despachado",
        "numero_pedido": numero,
        "despachado_por": despachado_por,
    }


@app.post("/api/pedido")
def crear_pedido(pedido: Pedido, authorization: str = Header(default="")):
    if not pedido.items:
        raise HTTPException(status_code=400, detail="El pedido esta vacio.")

    # Seguridad: requerir JWT. El backend extrae mail/nombre/tel del token
    # firmado, ignorando cualquier valor que venga en el body (no falsificable).
    user = requerir_usuario_jwt(authorization)
    pedido.solicitante_mail = user["mail"]
    pedido.solicitante_nombre = user.get("nombre", "") or pedido.solicitante_nombre
    pedido.solicitante_tel = user.get("telefono", "") or pedido.solicitante_tel

    # Validacion de campos obligatorios (defensa en profundidad — el frontend
    # ya los requiere pero un cliente malicioso podria saltearse eso).
    faltantes: list[str] = []
    if not pedido.cliente.strip():           faltantes.append("PDV/destinatario")
    if not pedido.direccion.strip():         faltantes.append("direccion")
    if not pedido.contacto_nombre.strip():   faltantes.append("nombre de contacto")
    if not pedido.contacto_tel.strip():      faltantes.append("telefono de contacto")
    if not pedido.dias_entrega.strip():      faltantes.append("dias de entrega")
    if not pedido.franja_desde.strip():      faltantes.append("franja horaria desde")
    if not pedido.franja_hasta.strip():      faltantes.append("franja horaria hasta")
    if faltantes:
        raise HTTPException(status_code=400, detail=f"Faltan campos obligatorios: {', '.join(faltantes)}.")

    es_edicion = bool((pedido.editado_de or "").strip())
    if es_edicion:
        validar_original_editable(pedido.editado_de)

    _validar_deposito_pedido(pedido.deposito_id)
    try:
        with pedidos_db.transaction_conn() as conn:
            backup, numero_pedido = guardar_backup(pedido, conn=conn, reserva_estado="reservado")
            stock_reservas.reservar_pedido(
                conn=conn,
                cliente_id=2,
                deposito_id=int(pedido.deposito_id or 1),
                pedido_ref=numero_pedido,
                items=[i.model_dump() for i in pedido.items],
                usuario=pedido.solicitante_mail,
                actor_user=user,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    pedido_id = backup.stem  # nombre sin .json, usado en URLs de workflow
    prefijo = "E" if es_edicion else "P"
    total_u = sum(i.qty for i in pedido.items)
    log.info(
        f"[{prefijo}] Pedido {numero_pedido} recibido — cliente={pedido.cliente!r} "
        f"items={len(pedido.items)} unidades={total_u} solicitante={pedido.solicitante_mail}"
        + (f" editado_de={pedido.editado_de}" if es_edicion else "")
    )

    try:
        enviar_mail(pedido, pedido_id=pedido_id, numero_pedido=numero_pedido)
    except Exception as e:
        log.error(f"[{prefijo}] Fallo envio SMTP {numero_pedido}: {e}")
        raise HTTPException(
            status_code=502,
            detail=f"Pedido guardado en backup ({numero_pedido}) pero fallo el envio por mail: {e}",
        )

    return {
        "status": "ok",
        "numero_pedido": numero_pedido,
        "backup": str(backup.relative_to(Path('.'))).replace("\\", "/"),
        "items": len(pedido.items),
        "unidades": total_u,
    }


# ================================================================
# CONFIG ALERTAS STOCK — umbrales por tipo
# ================================================================

@app.get("/api/admin/config/alertas")
def admin_config_alertas_listar(authorization: str = Header(default="")):
    """Lista configuración de umbrales por tipo."""
    requerir_admin(authorization)
    rows = auth.db_query(
        "SELECT tipo, stock_minimo, stock_critico, notas FROM config_alertas_stock "
        "WHERE cliente_id = %s ORDER BY tipo",
        (2,),
    )
    return {"items": rows}


@app.put("/api/admin/config/alertas/{tipo}")
def admin_config_alertas_upsert(
    tipo: str,
    body: ConfigAlertaIn,
    authorization: str = Header(default=""),
):
    """Crea o actualiza el umbral para un tipo."""
    requerir_admin(authorization)
    tipo = tipo.strip()
    if not tipo:
        raise HTTPException(400, "El tipo no puede estar vacío.")
    if body.stock_critico > body.stock_minimo and body.stock_minimo > 0:
        raise HTTPException(400, "stock_critico debe ser <= stock_minimo.")
    auth.db_query(
        """INSERT INTO config_alertas_stock (cliente_id, tipo, stock_minimo, stock_critico, notas, actualizado_en)
           VALUES (%s, %s, %s, %s, %s, NOW())
           ON CONFLICT (cliente_id, tipo)
           DO UPDATE SET stock_minimo  = EXCLUDED.stock_minimo,
                         stock_critico = EXCLUDED.stock_critico,
                         notas         = EXCLUDED.notas,
                         actualizado_en = NOW()""",
        (2, tipo, body.stock_minimo, body.stock_critico, body.notas),
    )
    return {"ok": True, "tipo": tipo}


@app.delete("/api/admin/config/alertas/{tipo}")
def admin_config_alertas_eliminar(
    tipo: str,
    authorization: str = Header(default=""),
):
    """Elimina la configuración de un tipo (ya no genera alertas)."""
    requerir_admin(authorization)
    auth.db_query(
        "DELETE FROM config_alertas_stock WHERE cliente_id = %s AND tipo = %s",
        (2, tipo.strip()),
    )
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    # En prod (Render/Railway) se setea PORT; en dev default 5174.
    port = int(os.environ.get("PORT", "5174"))
    # host 0.0.0.0 en prod para que Render exponga; en dev 127.0.0.1.
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    uvicorn.run(app, host=host, port=port, log_level="info")
