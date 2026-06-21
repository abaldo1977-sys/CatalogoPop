"""
SULG Sync v2 - Descarga stock de materiales POP desde pdv.sulg.com.ar
Autor: Javo (Dreamco Trade Marketing)

HALLAZGO CLAVE:
  El endpoint /StockReporte/GetData NO devuelve JSON puro.
  Devuelve HTML con un array JavaScript embebido (myData = [...]).
  Los campos vienen como prop_1, prop_2, ... prop_47 (ofuscados).
  Este script los mapea a nombres legibles.

USO:
    1. Refrescar cookies del navegador (DevTools -> Application -> Cookies)
    2. Pegar en COOKIES dict
    3. python sulg_sync.py

OUTPUT:
    data/sulg_stock_YYYYMMDD.xlsx       (tabular, listo para PowerBI/Excel)
    data/sulg_stock_YYYYMMDD.json       (estructurado)
    data/sulg_fotos/                    (imagenes descargadas, opcional)
    data/sulg_sync_log.csv              (historial)
"""

import os
import requests
import re
import json
import shutil
import pandas as pd
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
import logging
import sys

load_dotenv()  # lee .env del cwd si existe

# ==================== CONFIG ====================
BASE_URL = "https://pdv.sulg.com.ar"
CLIENTE_ID = 2  # Dreamco
DEPOSITO_ID = 1

# Las cookies se cargan desde .env (ver .env.example). No hardcodear nunca.
COOKIES = {
    "__RequestVerificationToken": os.environ.get("SULG_REQUEST_VERIFICATION_TOKEN", ""),
    "ASP.NET_SessionId":           os.environ.get("SULG_ASP_NET_SESSION_ID", ""),
    "SulgAuthTokenCookie":         os.environ.get("SULG_AUTH_TOKEN_COOKIE", ""),
}

if not all(COOKIES.values()):
    faltantes = [k for k, v in COOKIES.items() if not v]
    raise RuntimeError(
        f"Faltan cookies SULG en .env: {faltantes}. "
        "Copiar .env.example a .env y completar con los valores del navegador."
    )

HEADERS = {
    "accept": "*/*",
    "accept-language": "es-419,es;q=0.9",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/147.0.0.0",
    "x-requested-with": "XMLHttpRequest",
    "referer": f"{BASE_URL}/StockReporte/List",
    "origin": BASE_URL,
}

# Mapeo prop_N -> nombre legible (descubierto del gridColNames + ejemplo)
MAPEO_CAMPOS = {
    "prop_1":  "color_fila",           # metadata visual (ignorar)
    "prop_2":  "articulo_id",
    "prop_3":  "mostrar_pdv_visita",
    "prop_4":  "cliente_id",
    "prop_5":  "destinatario_id",
    "prop_6":  "numero_serie",
    # prop_7 a prop_15 son metadatos de formato (ignorar)
    "prop_16": "foto_url",
    "prop_17": "fecha",
    "prop_18": "deposito",
    "prop_19": "cliente",
    "prop_20": "codigo",
    "prop_21": "descripcion",
    "prop_22": "stock",
    "prop_23": "pend_preparar",
    "prop_24": "ped_pendientes",
    "prop_25": "disponible",
    "prop_26": "precio",
    "prop_27": "stock_valorizado",
    "prop_28": "fecha_vencimiento",
    "prop_29": "unidad_medida",
    "prop_30": "proyecto",
    "prop_31": "marca",
    "prop_32": "canal",
    "prop_33": "categoria",
    "prop_34": "tipo",
    "prop_35": "rubro",
    "prop_36": "sub_rubro",
    "prop_37": "unid_x_caja",
    "prop_38": "cajas_x_pallet",
    "prop_39": "unid_x_pallet",
    "prop_40": "unid_alternativa",
    "prop_41": "factor_conversion",
    "prop_42": "ocupacion",
    "prop_43": "dimensiones",         # "100 Cm x 130 Cm x 100 Cm"
    "prop_44": "cant_ingresos",
    "prop_45": "ult_fecha_ingreso",
    "prop_46": "ult_fecha_salida",
    "prop_47": "tiene_foto",
}

# Campos "utiles" para exportar (excluimos metadata)
CAMPOS_UTILES = [
    "articulo_id", "codigo", "descripcion", "foto_url", "tiene_foto",
    "stock", "pend_preparar", "ped_pendientes", "disponible",
    "precio", "stock_valorizado", "unidad_medida",
    "proyecto", "marca", "canal", "categoria", "tipo", "rubro", "sub_rubro",
    "unid_x_caja", "cajas_x_pallet", "unid_x_pallet", "dimensiones",
    "fecha", "ult_fecha_ingreso", "ult_fecha_salida", "deposito", "cliente",
]

OUTPUT_DIR = Path("data")
OUTPUT_DIR.mkdir(exist_ok=True)
FOTOS_DIR = OUTPUT_DIR / "fotos"
FOTOS_DIR.mkdir(exist_ok=True)
CATALOGO_FOTOS_DIR = Path("catalogo/public/fotos")
CATALOGO_DATA_DIR = Path("catalogo/public/data")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(OUTPUT_DIR / "sulg_sync.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


# ==================== FUNCIONES ====================
def crear_session() -> requests.Session:
    s = requests.Session()
    s.cookies.update(COOKIES)
    s.headers.update(HEADERS)
    return s


def _post_stock(session: requests.Session, fecha: str) -> requests.Response:
    url = f"{BASE_URL}/StockReporte/GetData"
    payload = {
        "EsCliente": "True",
        "VarianteVisualizacion": "9510",
        "DepositoId": str(DEPOSITO_ID),
        "ClienteId": str(CLIENTE_ID),
        "Fecha": fecha,
        "Consolidado": "false",
        "X-Requested-With": "XMLHttpRequest",
        # Filtros opcionales (vacios = todos)
        "ArticuloMarcaIds": "", "ArticuloProyectoIds": "",
        "ArticuloRubroIds": "", "ArticuloSubRubroIds": "", "ArticuloTipoIds": "",
        "FechaHasta": "", "PaletaId": "", "ArticuloId": "", "EstadoCodigo": "",
        "Remito": "", "OrdenDeCompra": "", "Contenedor": "", "Lote": "", "LoteRemanejo": "",
    }
    r = session.post(
        url,
        data=payload,
        headers={"content-type": "application/x-www-form-urlencoded; charset=UTF-8"},
        timeout=180,
    )
    r.raise_for_status()
    return r


def _cookies_vencidas(r: requests.Response) -> bool:
    """Respuesta ~0.1 KB (redirect) o ~9 KB (login HTML) => auth murio."""
    if len(r.content) < 50_000:
        return True
    # Defensivo: respuesta normal debe contener "myData"
    return "myData" not in r.text[:10_000]


def descargar_stock_html(session: requests.Session, fecha: str = None) -> str:
    """
    Descarga el HTML con el array JS embebido. Si detecta cookies vencidas,
    llama a refresh_cookies.py (Playwright) para renovarlas y reintenta una vez.
    """
    if fecha is None:
        fecha = datetime.now().strftime("%#d/%#m/%Y") if sys.platform == "win32" else datetime.now().strftime("%-d/%-m/%Y")

    log.info(f"Descargando SULG stock para fecha {fecha}...")
    r = _post_stock(session, fecha)
    log.info(f"Respuesta recibida: {len(r.content)/1024:.1f} KB")

    if _cookies_vencidas(r):
        log.warning("Cookies SULG vencidas (respuesta chica o sin myData). Refrescando con Playwright...")
        from refresh_cookies import refrescar_cookies_y_actualizar_env
        refrescar_cookies_y_actualizar_env()

        # Recargar cookies en la session viva
        session.cookies.clear()
        session.cookies.update({
            "__RequestVerificationToken": os.environ["SULG_REQUEST_VERIFICATION_TOKEN"],
            "ASP.NET_SessionId":           os.environ["SULG_ASP_NET_SESSION_ID"],
            "SulgAuthTokenCookie":         os.environ["SULG_AUTH_TOKEN_COOKIE"],
        })
        log.info("Cookies refrescadas. Reintentando descarga...")
        r = _post_stock(session, fecha)
        log.info(f"Respuesta reintento: {len(r.content)/1024:.1f} KB")
        if _cookies_vencidas(r):
            raise RuntimeError("Reintento con cookies refrescadas tambien fallo. Revisar SULG_USER/SULG_PASS.")

    return r.text


def parsear_mydata(html: str) -> list[dict]:
    """
    Extrae el array JavaScript myData = [...] del HTML y lo convierte a dicts.

    El formato es:
        myData = [
            { prop_1:'#81F7F3', prop_2:'538', prop_3:'N', ... , test: '' },
            { prop_1:'#81F7F3', prop_2:'3135', ... },
            ...
        ]
    """
    # Localizar el array myData
    start = html.find("myData = [")
    if start == -1:
        start = html.find("myData=[")
    if start == -1:
        raise ValueError("No se encontro myData en el HTML")

    # Balance de brackets para encontrar cierre correcto (evita "]" dentro de strings)
    i = start + html[start:].index("[")
    depth = 1
    in_string = False
    string_char = None
    i += 1

    while i < len(html) and depth > 0:
        c = html[i]
        if in_string:
            if c == string_char and html[i - 1] != "\\":
                in_string = False
        else:
            if c in ("'", '"'):
                in_string = True
                string_char = c
            elif c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    break
        i += 1

    if depth != 0:
        raise ValueError("No se encontro fin del array myData (brackets desbalanceados)")

    array_str = html[start:i + 1]

    # Extraer cada objeto { ... } individualmente
    items = []
    objetos = re.finditer(r"\{([^{}]+)\}", array_str)

    for obj_match in objetos:
        obj_content = obj_match.group(1)

        # Extraer cada prop_N: 'valor'
        props = re.findall(r"prop_(\d+)\s*:\s*'([^']*)'", obj_content)

        if not props:
            continue

        item = {}
        for prop_num, valor in props:
            key_prop = f"prop_{prop_num}"
            nombre_legible = MAPEO_CAMPOS.get(key_prop, key_prop)
            item[nombre_legible] = valor

        if item:
            items.append(item)

    log.info(f"Parseados {len(items)} articulos del HTML")
    return items


def normalizar_datos(items: list[dict]) -> pd.DataFrame:
    """Convierte a DataFrame y tipifica correctamente"""
    df = pd.DataFrame(items)

    # Filtrar solo columnas utiles
    cols_presentes = [c for c in CAMPOS_UTILES if c in df.columns]
    df = df[cols_presentes]

    # Tipificar numericos
    cols_num = ["stock", "pend_preparar", "ped_pendientes", "disponible",
                "precio", "stock_valorizado", "unid_x_caja", "cajas_x_pallet",
                "unid_x_pallet", "factor_conversion", "ocupacion", "cant_ingresos"]
    for col in cols_num:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # Tipificar fechas
    cols_fecha = ["fecha", "fecha_vencimiento", "ult_fecha_ingreso", "ult_fecha_salida"]
    for col in cols_fecha:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format="%d/%m/%Y %H:%M:%S", errors="coerce")

    return df


def guardar_outputs(df: pd.DataFrame, raw_items: list):
    """Guarda XLSX + JSON + log historico"""
    hoy = datetime.now().strftime("%Y%m%d")

    # 1. XLSX (lo mas util para Javo)
    xlsx_path = OUTPUT_DIR / f"sulg_stock_{hoy}.xlsx"
    df.to_excel(xlsx_path, index=False, sheet_name="Stock SULG")
    log.info(f"Guardado: {xlsx_path} ({len(df)} articulos)")

    # 2. JSON estructurado
    json_path = OUTPUT_DIR / f"sulg_stock_{hoy}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "fecha_sync": datetime.now().isoformat(),
            "total_items": len(raw_items),
            "items": raw_items,
        }, f, ensure_ascii=False, indent=2, default=str)
    log.info(f"Guardado: {json_path}")

    # 3. Log historico
    log_path = OUTPUT_DIR / "sulg_sync_log.csv"
    log_row = {
        "fecha": datetime.now().isoformat(),
        "total_articulos": len(df),
        "stock_total": df["stock"].sum() if "stock" in df.columns else 0,
        "disponible_total": df["disponible"].sum() if "disponible" in df.columns else 0,
        "status": "OK",
    }
    if log_path.exists():
        df_log = pd.read_csv(log_path)
        df_log = pd.concat([df_log, pd.DataFrame([log_row])], ignore_index=True)
    else:
        df_log = pd.DataFrame([log_row])
    df_log.to_csv(log_path, index=False)


def descargar_fotos(session: requests.Session, items: list[dict]) -> dict:
    """
    Descarga las fotos de los items que aun no estan en disco.
    Guarda en data/fotos/{codigo}.{ext} usando la extension de la URL.
    Devuelve contadores: {bajadas, en_cache, sin_url, fallidas}.
    """
    stats = {"bajadas": 0, "en_cache": 0, "sin_url": 0, "fallidas": 0}

    for item in items:
        codigo = (item.get("codigo") or "").strip()
        url = (item.get("foto_url") or "").strip()

        if not codigo or not url:
            stats["sin_url"] += 1
            continue

        # Extension desde la URL (.jpg / .png / .jpeg); default jpg
        m = re.search(r"\.(jpg|jpeg|png|gif|webp)(\?|$)", url, re.IGNORECASE)
        ext = m.group(1).lower() if m else "jpg"
        dest = FOTOS_DIR / f"{codigo}.{ext}"

        if dest.exists() and dest.stat().st_size > 0:
            stats["en_cache"] += 1
            continue

        try:
            r = session.get(url, timeout=30)
            if r.status_code == 200 and r.content:
                dest.write_bytes(r.content)
                stats["bajadas"] += 1
            else:
                log.warning(f"Foto {codigo}: HTTP {r.status_code} ({len(r.content)} bytes)")
                stats["fallidas"] += 1
        except Exception as e:
            log.warning(f"Foto {codigo} fallo: {e}")
            stats["fallidas"] += 1

    log.info(
        f"Fotos -> bajadas: {stats['bajadas']}, cache: {stats['en_cache']}, "
        f"sin URL: {stats['sin_url']}, fallidas: {stats['fallidas']}"
    )
    return stats


def exportar_stock_slim_al_catalogo(items: list[dict]):
    """
    Transforma los items del sync al shape que consume catalogo/src/App.jsx
    y los escribe a catalogo/public/data/stock.json.

    Mapeo de campos (JSON sync -> JSX slim):
      articulo_id       -> id    (int)
      codigo            -> c
      descripcion       -> d
      stock             -> s     (int)
      disponible        -> a     (int)
      marca             -> m     (vacio -> 'Sin marca')
      tipo              -> t     (vacio -> 'Sin tipo')
      categoria         -> g
      rubro             -> r
      sub_rubro         -> b
      unidad_medida     -> u
      foto_url          -> f
      dimensiones       -> x     (trim)
      ult_fecha_ingreso -> n     (ISO 'YYYY-MM-DDTHH:MM:SS' para sort alfabetico; '' si no hay dato)
      canal             -> k     (vacio -> 'SIN CANAL'; usado para control de acceso por usuario)
      (extension foto)  -> e     (jpg/png/jpeg/...; derivada del foto_url para que el JSX arme /fotos/{c}.{e})
    """
    if not CATALOGO_DATA_DIR.parent.exists():
        log.info("catalogo/public/ no existe; salto export de stock slim")
        return

    CATALOGO_DATA_DIR.mkdir(exist_ok=True)

    def to_int(v):
        try:
            return int(float(v)) if v not in (None, "") else 0
        except (ValueError, TypeError):
            return 0

    def _extract_ext(url: str) -> str:
        """Extrae la extension del archivo desde la URL ('...Articulo_X.20260415.png' -> 'png'). Default 'jpg'."""
        m = re.search(r"\.(jpg|jpeg|png|gif|webp)(\?|$)", url or "", re.IGNORECASE)
        return m.group(1).lower() if m else "jpg"

    def fecha_a_iso(v: str) -> str:
        """'17/4/2026 14:11:30' -> '2026-04-17T14:11:30'. Vacio si no parsea."""
        s = (v or "").strip()
        if not s:
            return ""
        try:
            return datetime.strptime(s, "%d/%m/%Y %H:%M:%S").isoformat()
        except ValueError:
            try:
                return datetime.strptime(s, "%d/%m/%Y").isoformat()
            except ValueError:
                return ""

    slim = []
    for it in items:
        slim.append({
            "id":  to_int(it.get("articulo_id")),
            "c":   (it.get("codigo") or "").strip(),
            "d":   (it.get("descripcion") or "").strip(),
            "s":   to_int(it.get("stock")),
            "a":   to_int(it.get("disponible")),
            "m":   (it.get("marca") or "").strip() or "Sin marca",
            "t":   (it.get("tipo") or "").strip() or "Sin tipo",
            "g":   (it.get("categoria") or "").strip(),
            "r":   (it.get("rubro") or "").strip(),
            "b":   (it.get("sub_rubro") or "").strip(),
            "u":   (it.get("unidad_medida") or "").strip(),
            "f":   (it.get("foto_url") or "").strip(),
            "x":   (it.get("dimensiones") or "").strip(),
            "n":   fecha_a_iso(it.get("ult_fecha_ingreso")),
            "v":   fecha_a_iso(it.get("fecha_vencimiento")),
            "o":   fecha_a_iso(it.get("ult_fecha_salida")),
            "k":   (it.get("canal") or "").strip() or "SIN CANAL",
            "e":   _extract_ext(it.get("foto_url", "")),
        })

    dest = CATALOGO_DATA_DIR / "stock.json"
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(slim, fh, ensure_ascii=False, separators=(",", ":"))

    log.info(f"Stock slim exportado a {dest} ({len(slim)} items, {dest.stat().st_size/1024:.1f} KB)")


def sincronizar_fotos_catalogo():
    """
    Copia data/fotos/ -> catalogo/public/fotos/ para que Vite las sirva.
    Solo copia las que cambiaron (por tamano) para ser rapido.
    """
    if not CATALOGO_FOTOS_DIR.parent.exists():
        log.info("catalogo/public/ no existe; salto sync de fotos al catalogo")
        return

    CATALOGO_FOTOS_DIR.mkdir(exist_ok=True)
    copiadas = 0
    for src in FOTOS_DIR.iterdir():
        if not src.is_file():
            continue
        dst = CATALOGO_FOTOS_DIR / src.name
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dst)
            copiadas += 1

    log.info(f"Sync a catalogo/public/fotos -> {copiadas} archivos copiados, {sum(1 for _ in CATALOGO_FOTOS_DIR.iterdir())} en total")


def upload_fotos_supabase() -> int:
    """
    Sube las fotos de data/fotos/ a Supabase Storage (bucket pop-fotos).
    Solo corre si SUPABASE_URL y SUPABASE_SERVICE_KEY están en el entorno.
    Usa upsert (x-upsert: true) para sobreescribir fotos existentes.
    """
    import os
    supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    service_key  = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not supabase_url or not service_key:
        log.info("SUPABASE_URL / SUPABASE_SERVICE_KEY no configurados; salto upload a Storage")
        return 0

    bucket   = "pop-fotos"
    base_url = f"{supabase_url}/storage/v1/object/{bucket}"
    headers  = {"Authorization": f"Bearer {service_key}", "x-upsert": "true"}

    subidas = 0
    for foto in FOTOS_DIR.glob("*"):
        if not foto.is_file():
            continue
        ext = foto.suffix.lower().lstrip(".")
        content_type = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        try:
            r = requests.post(
                f"{base_url}/{foto.name}",
                headers={**headers, "Content-Type": content_type},
                data=foto.read_bytes(),
                timeout=30,
            )
            if r.status_code in (200, 201):
                subidas += 1
            else:
                log.warning(f"Upload Storage fallido {foto.name}: {r.status_code} {r.text[:80]}")
        except Exception as exc:
            log.warning(f"Upload Storage error {foto.name}: {exc}")

    log.info(f"Supabase Storage -> {subidas} fotos subidas al bucket '{bucket}'")
    return subidas


def diff_vs_corrida_anterior(items_actuales: list[dict]) -> dict | None:
    """
    Compara la corrida actual contra el snapshot JSON mas reciente en data/.
    IMPORTANTE: esto debe correrse ANTES de guardar_outputs, asi el archivo
    en disco refleja la corrida previa (no la actual).

    Logea altas, bajas y cambios de stock disponible (ordenados por magnitud abs).
    Escribe data/diff_YYYYMMDD.json con el detalle completo.
    Devuelve el dict del diff o None si no hay corrida anterior con la que comparar.
    """
    snapshots_previos = sorted(
        OUTPUT_DIR.glob("sulg_stock_*.json"),
        key=lambda p: p.name,
        reverse=True,
    )

    if not snapshots_previos:
        log.info("DIFF: no hay corrida anterior para comparar; este es el baseline.")
        return None

    prev_file = snapshots_previos[0]
    try:
        with open(prev_file, "r", encoding="utf-8") as fh:
            prev_data = json.load(fh)
    except (json.JSONDecodeError, OSError) as e:
        log.warning(f"DIFF: no pude leer {prev_file.name} ({e}); salto.")
        return None

    prev_items = prev_data.get("items", prev_data) if isinstance(prev_data, dict) else prev_data
    if not isinstance(prev_items, list):
        log.warning(f"DIFF: {prev_file.name} no tiene lista de items; salto.")
        return None

    def index_por_codigo(items):
        return {(it.get("codigo") or "").strip(): it for it in items if it.get("codigo")}

    def a_int(v):
        try:
            return int(float(v)) if v not in (None, "") else 0
        except (ValueError, TypeError):
            return 0

    cur = index_por_codigo(items_actuales)
    prev = index_por_codigo(prev_items)

    altas = [cur[c] for c in cur.keys() - prev.keys()]
    bajas = [prev[c] for c in prev.keys() - cur.keys()]

    cambios = []
    for c in cur.keys() & prev.keys():
        a_now = a_int(cur[c].get("disponible"))
        a_prev = a_int(prev[c].get("disponible"))
        if a_now != a_prev:
            cambios.append({
                "codigo": c,
                "descripcion": (cur[c].get("descripcion") or "").strip(),
                "marca": (cur[c].get("marca") or "").strip() or "Sin marca",
                "antes": a_prev,
                "despues": a_now,
                "delta": a_now - a_prev,
            })
    cambios.sort(key=lambda x: abs(x["delta"]), reverse=True)

    log.info("=" * 60)
    log.info(f"DIFF vs {prev_file.name}")
    log.info("=" * 60)

    log.info(f"Altas: {len(altas)}")
    for a in altas[:5]:
        log.info(f"  + {a.get('codigo')} ({a.get('marca') or 'Sin marca'}) - {a.get('descripcion')} [disp: {a_int(a.get('disponible'))}]")
    if len(altas) > 5:
        log.info(f"  ... +{len(altas) - 5} más")

    log.info(f"Bajas: {len(bajas)}")
    for b in bajas[:5]:
        log.info(f"  - {b.get('codigo')} ({b.get('marca') or 'Sin marca'}) - {b.get('descripcion')} [tenía: {a_int(b.get('disponible'))}]")
    if len(bajas) > 5:
        log.info(f"  ... -{len(bajas) - 5} más")

    log.info(f"Cambios de stock disponible: {len(cambios)}")
    for c in cambios[:10]:
        signo = "+" if c["delta"] > 0 else ""
        log.info(f"  ~ {c['codigo']} ({c['marca']}) - {c['descripcion']}: {c['antes']} -> {c['despues']} ({signo}{c['delta']})")
    if len(cambios) > 10:
        log.info(f"  ... y {len(cambios) - 10} cambios más")

    diff = {
        "fecha_diff": datetime.now().isoformat(),
        "corrida_actual": f"sulg_stock_{datetime.now().strftime('%Y%m%d')}.json",
        "corrida_anterior": prev_file.name,
        "totales": {
            "altas": len(altas),
            "bajas": len(bajas),
            "cambios_stock": len(cambios),
        },
        "altas": altas,
        "bajas": bajas,
        "cambios_stock": cambios,
    }

    diff_path = OUTPUT_DIR / f"diff_{datetime.now().strftime('%Y%m%d')}.json"
    with open(diff_path, "w", encoding="utf-8") as fh:
        json.dump(diff, fh, ensure_ascii=False, indent=2, default=str)
    log.info(f"Diff detallado: {diff_path}")

    # Copia al frontend como /data/diff_latest.json para que el catalogo lo lea
    # directo (archivo estatico) sin depender del backend.
    # Shape: igual al que arma /api/diff/latest en backend.py (keys slim c/d/m/t/a/s).
    if CATALOGO_DATA_DIR.parent.exists():
        CATALOGO_DATA_DIR.mkdir(exist_ok=True)
        def _slim(it):
            return {
                "c": (it.get("codigo") or "").strip(),
                "d": (it.get("descripcion") or "").strip(),
                "m": (it.get("marca") or "").strip() or "Sin marca",
                "t": (it.get("tipo") or "").strip() or "Sin tipo",
                "a": a_int(it.get("disponible")),
                "s": a_int(it.get("stock")),
            }
        diff_frontend = {
            "disponible": True,
            "archivo": diff_path.name,
            "corrida_actual": diff["corrida_actual"],
            "corrida_anterior": diff["corrida_anterior"],
            "fecha_diff": diff["fecha_diff"],
            "totales": diff["totales"],
            "altas": [_slim(it) for it in altas],
            "bajas": [_slim(it) for it in bajas],
            "cambios_stock": cambios,
        }
        frontend_path = CATALOGO_DATA_DIR / "diff_latest.json"
        with open(frontend_path, "w", encoding="utf-8") as fh:
            json.dump(diff_frontend, fh, ensure_ascii=False, separators=(",", ":"))
        log.info(f"Diff para catalogo: {frontend_path} ({frontend_path.stat().st_size/1024:.1f} KB)")

    return diff


def resumen_ejecutivo(df: pd.DataFrame):
    """Imprime un resumen rapido en consola"""
    log.info("=" * 60)
    log.info("RESUMEN EJECUTIVO")
    log.info("=" * 60)
    log.info(f"Total articulos: {len(df)}")

    if "stock" in df.columns:
        log.info(f"Stock total: {df['stock'].sum():,.0f} unidades")

    if "disponible" in df.columns:
        disp = df["disponible"].sum()
        log.info(f"Disponible: {disp:,.0f} unidades")

    if "marca" in df.columns:
        top_marcas = df["marca"].value_counts().head(5)
        log.info("Top 5 marcas:")
        for m, c in top_marcas.items():
            log.info(f"  {m or '(sin asignar)'}: {c}")

    if "canal" in df.columns:
        log.info(f"Canales unicos: {df['canal'].nunique()}")

    if "tiene_foto" in df.columns:
        con_foto = (df["tiene_foto"] == "S").sum() if "tiene_foto" in df.columns else 0
        log.info(f"Articulos con foto: {con_foto}/{len(df)}")


# ==================== MAIN ====================
def main():
    log.info("=" * 60)
    log.info("SULG SYNC v2 - Inicio")
    log.info("=" * 60)

    session = crear_session()

    try:
        html = descargar_stock_html(session)
        raw_items = parsear_mydata(html)

        if not raw_items:
            log.error("No se parsearon items. Cookies expiradas?")
            sys.exit(1)

        df = normalizar_datos(raw_items)
        diff_vs_corrida_anterior(raw_items)  # antes de guardar_outputs, porque ese sobrescribe el snapshot de hoy
        guardar_outputs(df, raw_items)
        descargar_fotos(session, raw_items)
        sincronizar_fotos_catalogo()
        upload_fotos_supabase()
        exportar_stock_slim_al_catalogo(raw_items)
        resumen_ejecutivo(df)

        log.info("Sync completado OK")

    except requests.HTTPError as e:
        log.error(f"Error HTTP: {e}")
        sys.exit(1)
    except Exception as e:
        log.error(f"Error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
