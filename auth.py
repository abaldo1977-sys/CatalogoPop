"""
auth.py — Modulo de autenticacion para Dreamco POP.

Responsabilidades:
- Conexion a Postgres (Supabase).
- Hashing de passwords (bcrypt).
- Generacion/verificacion de JWT.
- OTP (codigo 6 digitos, expira 15 min).
- Password reset tokens (32 bytes urlsafe, expira 1 h).
- Rate limiting basico (5 intentos fallidos / 15 min por mail).
- Envio de mails de OTP y reset (reusa SMTP de backend.py).

Se usa desde backend.py via los endpoints /api/auth/*.
"""

import os
import re
import secrets
import smtplib
import logging
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

import bcrypt
import jwt
import psycopg
from psycopg.rows import dict_row

log = logging.getLogger("auth")

# ==================== CONFIG ====================
JWT_SECRET = os.environ.get("JWT_SECRET", "").strip()
JWT_ALGO = "HS256"
JWT_EXP_DAYS = 7  # sesion dura 7 dias; despues el user re-loguea

OTP_LENGTH = 6
OTP_EXP_MINUTES = 15
OTP_MAX_ATTEMPTS = 3

RESET_TOKEN_BYTES = 32
RESET_EXP_HOURS = 1

LOGIN_MAX_FAILS = 5
LOGIN_WINDOW_MINUTES = 15

DB_URL = os.environ.get("SUPABASE_DB_URL", "").strip()

FRONTEND_URL = os.environ.get("FRONTEND_PUBLIC_URL", "http://localhost:5173").rstrip("/")


# ==================== DB ====================
_conn_pool_singleton: psycopg.Connection | None = None


def get_db() -> psycopg.Connection:
    """
    Conexion simple a Postgres (Supabase). No pool porque es un app de
    bajo trafico. autocommit=True para simplicidad.

    prepare_threshold=None desactiva prepared statements — requerido
    si la DB_URL apunta al Transaction Pooler de Supabase (puerto 6543),
    que no los soporta (cada query puede ir a una conexion distinta
    del pool compartido). Con esto funciona tanto en Transaction Pooler
    (6543) como en Session Pooler (5432) o conexion directa.
    """
    global _conn_pool_singleton
    if _conn_pool_singleton is None or _conn_pool_singleton.closed:
        if not DB_URL:
            raise RuntimeError("SUPABASE_DB_URL no configurada")
        _conn_pool_singleton = psycopg.connect(
            DB_URL, autocommit=True, row_factory=dict_row,
            prepare_threshold=None,
        )
    return _conn_pool_singleton


def db_query(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    """Ejecuta una query y devuelve lista de dicts."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            return cur.fetchall()
        return []


def db_query_one(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    rows = db_query(sql, params)
    return rows[0] if rows else None


# ==================== PASSWORD ====================
def hash_password(plain: str) -> str:
    """Hashea un password con bcrypt (cost factor 12 default)."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def password_strength_error(pw: str) -> str:
    """Valida fortaleza minima. Devuelve '' si es ok, o mensaje de error."""
    if len(pw) < 8:
        return "La contraseña debe tener al menos 8 caracteres."
    if pw.lower() == pw:
        return "La contraseña debe tener al menos una letra mayúscula."
    if not re.search(r"\d", pw):
        return "La contraseña debe tener al menos un número."
    return ""


# ==================== JWT ====================
def crear_jwt(user: dict) -> str:
    """Genera un JWT firmado con los datos de sesion del user."""
    if not JWT_SECRET:
        raise RuntimeError("JWT_SECRET no configurado")
    payload = {
        "sub": str(user["id"]),
        "mail": user["mail"],
        "nombre": user.get("nombre", ""),
        "admin": bool(user.get("admin", False)),
        "canales": list(user.get("canales") or []),
        "tipos": list(user.get("tipos") or []),
        "depositos_operador": [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()],
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(days=JWT_EXP_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def decode_jwt(token: str) -> dict[str, Any] | None:
    """Valida y decodifica un JWT. Devuelve payload o None si es invalido/expirado."""
    if not token or not JWT_SECRET:
        return None
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.PyJWTError as e:
        log.debug(f"JWT invalido: {e}")
        return None


# ==================== OTP ====================
def generar_otp() -> str:
    """Genera un codigo numerico de 6 digitos."""
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def crear_otp(mail: str) -> str:
    """Invalida OTPs anteriores no usados del mismo mail y crea uno nuevo."""
    mail_l = mail.strip().lower()
    db_query("UPDATE otp_codes SET usado = true WHERE lower(mail) = %s AND usado = false", (mail_l,))
    codigo = generar_otp()
    expira = datetime.now(timezone.utc) + timedelta(minutes=OTP_EXP_MINUTES)
    db_query(
        "INSERT INTO otp_codes (mail, codigo, expira_en) VALUES (%s, %s, %s)",
        (mail_l, codigo, expira),
    )
    return codigo


def verificar_otp(mail: str, codigo: str) -> tuple[bool, str]:
    """
    Intenta validar OTP. Incrementa intentos.
    Devuelve (ok, mensaje_de_error).
    """
    mail_l = mail.strip().lower()
    row = db_query_one(
        """SELECT id, codigo, expira_en, intentos FROM otp_codes
           WHERE lower(mail) = %s AND usado = false
           ORDER BY creado_en DESC LIMIT 1""",
        (mail_l,),
    )
    if not row:
        return False, "No hay código de verificación activo. Solicitá uno nuevo."

    if row["intentos"] >= OTP_MAX_ATTEMPTS:
        db_query("UPDATE otp_codes SET usado = true WHERE id = %s", (row["id"],))
        return False, "Demasiados intentos fallidos. Solicitá un código nuevo."

    if datetime.now(timezone.utc) > row["expira_en"]:
        db_query("UPDATE otp_codes SET usado = true WHERE id = %s", (row["id"],))
        return False, "El código expiró. Solicitá uno nuevo."

    db_query("UPDATE otp_codes SET intentos = intentos + 1 WHERE id = %s", (row["id"],))

    if row["codigo"] != codigo.strip():
        restantes = OTP_MAX_ATTEMPTS - (row["intentos"] + 1)
        if restantes <= 0:
            db_query("UPDATE otp_codes SET usado = true WHERE id = %s", (row["id"],))
            return False, "Código incorrecto. Se bloqueó este código, pedí uno nuevo."
        return False, f"Código incorrecto. Te quedan {restantes} intento{'s' if restantes > 1 else ''}."

    db_query("UPDATE otp_codes SET usado = true WHERE id = %s", (row["id"],))
    return True, ""


# ==================== PASSWORD RESET ====================
def crear_reset_token(mail: str) -> str:
    """Crea un token de reset y lo persiste. Devuelve el token raw (para el link)."""
    mail_l = mail.strip().lower()
    db_query("UPDATE password_resets SET usado = true WHERE lower(mail) = %s AND usado = false", (mail_l,))
    token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
    expira = datetime.now(timezone.utc) + timedelta(hours=RESET_EXP_HOURS)
    db_query(
        "INSERT INTO password_resets (token, mail, expira_en) VALUES (%s, %s, %s)",
        (token, mail_l, expira),
    )
    return token


def usar_reset_token(token: str) -> tuple[str | None, str]:
    """
    Valida + consume el token. Devuelve (mail, '') si ok, o (None, error).
    """
    if not token:
        return None, "Falta el token."
    row = db_query_one(
        "SELECT mail, expira_en, usado FROM password_resets WHERE token = %s",
        (token,),
    )
    if not row:
        return None, "Token invalido."
    if row["usado"]:
        return None, "Este link ya fue usado. Pedí un reset nuevo."
    if datetime.now(timezone.utc) > row["expira_en"]:
        return None, "El link expiró. Pedí un reset nuevo."

    db_query("UPDATE password_resets SET usado = true WHERE token = %s", (token,))
    return row["mail"], ""


# ==================== RATE LIMITING ====================
def rate_limit_login(mail: str, ip: str = "") -> tuple[bool, int]:
    """
    Chequea si este mail supero MAX_FAILS en la ultima ventana.
    Devuelve (permitido, minutos_hasta_reset).
    """
    mail_l = mail.strip().lower()
    window_start = datetime.now(timezone.utc) - timedelta(minutes=LOGIN_WINDOW_MINUTES)
    row = db_query_one(
        """SELECT COUNT(*) AS n FROM login_attempts
           WHERE lower(mail) = %s AND fecha >= %s AND exito = false""",
        (mail_l, window_start),
    )
    fallos = row["n"] if row else 0
    if fallos >= LOGIN_MAX_FAILS:
        # Minutos hasta que el intento mas viejo salga de la ventana
        oldest = db_query_one(
            """SELECT fecha FROM login_attempts
               WHERE lower(mail) = %s AND fecha >= %s AND exito = false
               ORDER BY fecha ASC LIMIT 1""",
            (mail_l, window_start),
        )
        if oldest:
            reset_at = oldest["fecha"] + timedelta(minutes=LOGIN_WINDOW_MINUTES)
            mins = max(1, int((reset_at - datetime.now(timezone.utc)).total_seconds() / 60))
            return False, mins
    return True, 0


def registrar_intento_login(mail: str, ip: str, exito: bool) -> None:
    db_query(
        "INSERT INTO login_attempts (mail, ip, exito) VALUES (%s, %s, %s)",
        (mail.strip().lower(), ip or "", exito),
    )


# ==================== WHITELIST ====================
def buscar_en_whitelist(mail: str) -> dict | None:
    """Devuelve el registro de whitelist o None si el mail no esta aprobado."""
    row = db_query_one("SELECT * FROM whitelist WHERE lower(mail) = %s", (mail.strip().lower(),))
    return row


# ==================== USUARIOS ====================
def buscar_usuario(mail: str) -> dict | None:
    return db_query_one("SELECT * FROM users WHERE lower(mail) = %s", (mail.strip().lower(),))


def crear_o_actualizar_usuario_pendiente(mail: str, nombre: str, telefono: str, password: str) -> dict:
    """
    Crea un user verified=false o actualiza uno existente no verificado.
    Copia admin/canales/tipos desde la whitelist. El mail YA tiene que estar en la whitelist
    (el caller valida antes).
    """
    mail_l = mail.strip().lower()
    wl = buscar_en_whitelist(mail_l)
    if not wl:
        raise RuntimeError("Mail no en whitelist — el caller debe validar antes")

    existing = buscar_usuario(mail_l)
    pw_hash = hash_password(password)
    import json as _json
    canales_json = _json.dumps(wl.get("canales") or [])
    tipos_json = _json.dumps(wl.get("tipos") or [])
    depositos_op = [int(x) for x in (wl.get("depositos_operador") or []) if str(x).strip()]
    depositos_op_json = _json.dumps(depositos_op)

    if existing and not existing["verified"]:
        # Rehace el registro (permitido porque no verifico antes)
        db_query(
            """UPDATE users SET nombre = %s, telefono = %s, password_hash = %s,
               admin = %s, canales = %s::jsonb, tipos = %s::jsonb,
               depositos_operador = %s::jsonb, registrado_en = NOW()
               WHERE id = %s""",
            (nombre.strip(), telefono.strip(), pw_hash,
             bool(wl.get("admin", False)), canales_json, tipos_json, depositos_op_json, existing["id"]),
        )
        return buscar_usuario(mail_l)

    if existing and existing["verified"]:
        raise ValueError("Ya existe un usuario verificado con ese mail. Usá login o recuperá tu contraseña.")

    db_query(
        """INSERT INTO users (mail, nombre, telefono, password_hash, admin, canales, tipos, depositos_operador, verified)
           VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, false)""",
        (mail_l, nombre.strip(), telefono.strip(), pw_hash,
         bool(wl.get("admin", False)), canales_json, tipos_json, depositos_op_json),
    )
    return buscar_usuario(mail_l)


def marcar_usuario_verificado(mail: str) -> dict | None:
    mail_l = mail.strip().lower()
    db_query(
        "UPDATE users SET verified = true, ultimo_login = NOW() WHERE lower(mail) = %s",
        (mail_l,),
    )
    return buscar_usuario(mail_l)


def sincronizar_rol_desde_whitelist(user: dict) -> dict:
    """
    Sincroniza admin/canales/tipos/depositos_operador del user con la whitelist
    actual. Asi el admin puede modificar la whitelist y el cambio aplica al
    proximo login del usuario sin pedirle re-registro.

    Devuelve el user re-leido (con los campos actualizados) o el original si
    no hay cambios o la whitelist no tiene fila.
    """
    if not user:
        return user
    wl = buscar_en_whitelist(user["mail"])
    if not wl:
        return user

    actuales = {
        "admin": bool(user.get("admin", False)),
        "canales": list(user.get("canales") or []),
        "tipos": list(user.get("tipos") or []),
        "depositos_operador": [int(x) for x in (user.get("depositos_operador") or []) if str(x).strip()],
    }
    nuevos = {
        "admin": bool(wl.get("admin", False)),
        "canales": list(wl.get("canales") or []),
        "tipos": list(wl.get("tipos") or []),
        "depositos_operador": [int(x) for x in (wl.get("depositos_operador") or []) if str(x).strip()],
    }
    if actuales == nuevos:
        return user

    import json as _json
    db_query(
        """UPDATE users SET admin = %s, canales = %s::jsonb, tipos = %s::jsonb,
           depositos_operador = %s::jsonb WHERE id = %s""",
        (
            nuevos["admin"],
            _json.dumps(nuevos["canales"]),
            _json.dumps(nuevos["tipos"]),
            _json.dumps(nuevos["depositos_operador"]),
            user["id"],
        ),
    )
    return buscar_usuario(user["mail"]) or user


def actualizar_password(mail: str, new_password: str) -> None:
    db_query(
        "UPDATE users SET password_hash = %s WHERE lower(mail) = %s",
        (hash_password(new_password), mail.strip().lower()),
    )


def tocar_ultimo_login(user_id: str) -> None:
    db_query("UPDATE users SET ultimo_login = NOW() WHERE id = %s", (user_id,))


# ==================== MAILS ====================
def _smtp_config() -> tuple[str, int, str, str, str]:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587") or 587)
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip().replace(" ", "")
    sender = os.environ.get("PEDIDO_FROM", user).strip() or user
    return host, port, user, password, sender


def _send_mail(to: str, subject: str, html: str) -> None:
    host, port, user, password, sender = _smtp_config()
    if not all([host, user, password, to]):
        raise RuntimeError("SMTP no configurado")
    msg = MIMEMultipart("alternative")
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(html, "html", "utf-8"))
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.ehlo(); s.starttls(); s.ehlo()
        s.login(user, password)
        s.send_message(msg, from_addr=sender, to_addrs=[to])


def mail_otp(to: str, codigo: str) -> None:
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="color-scheme" content="light only"></head>
<body style="margin:0;padding:28px;background:#FAFAF7;font-family:-apple-system,Segoe UI,system-ui,sans-serif;color:#1A1A40">
<table role="presentation" width="100%" style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E0DED8;border-top:4px solid #2E2E7F">
<tr><td style="padding:32px 36px;text-align:center">
<img src="{FRONTEND_URL}/LOGO_DREAMCO.png" width="56" height="56" style="display:block;margin:0 auto 16px"/>
<div style="font-size:11px;letter-spacing:0.25em;color:#E85050;text-transform:uppercase;font-weight:700;margin-bottom:8px">Dreamco POP · Verificación</div>
<h1 style="font-size:22px;margin:0 0 14px;color:#2E2E7F">Código de verificación</h1>
<p style="color:#1A1A40;font-size:14px;margin:0 0 24px">Usá este código para completar el registro:</p>
<div style="font-family:Consolas,monospace;font-size:36px;font-weight:700;color:#2E2E7F;background:#F3EEE0;padding:20px;letter-spacing:0.4em;margin:16px 0">{codigo}</div>
<p style="color:#6B6B7E;font-size:12px;margin:24px 0 0">El código expira en 15 minutos. Si no solicitaste este registro, podés ignorar este mail.</p>
</td></tr></table>
<p style="text-align:center;font-size:10px;color:#6B6B7E;margin-top:16px;font-family:Consolas,monospace;letter-spacing:0.05em">Dreamco S.A. · Uso interno</p>
</body></html>"""
    _send_mail(to, "[Dreamco POP] Código de verificación", html)


def mail_reset_password(to: str, token: str) -> None:
    link = f"{FRONTEND_URL}/#reset?token={token}"
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="color-scheme" content="light only"></head>
<body style="margin:0;padding:28px;background:#FAFAF7;font-family:-apple-system,Segoe UI,system-ui,sans-serif;color:#1A1A40">
<table role="presentation" width="100%" style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E0DED8;border-top:4px solid #2E2E7F">
<tr><td style="padding:32px 36px">
<img src="{FRONTEND_URL}/LOGO_DREAMCO.png" width="56" height="56" style="display:block;margin:0 auto 16px"/>
<div style="font-size:11px;letter-spacing:0.25em;color:#E85050;text-transform:uppercase;font-weight:700;margin-bottom:8px;text-align:center">Dreamco POP · Recupero</div>
<h1 style="font-size:22px;margin:0 0 14px;color:#2E2E7F;text-align:center">Recuperar contraseña</h1>
<p style="color:#1A1A40;font-size:14px;line-height:1.5">Recibimos una solicitud para restablecer la contraseña de tu cuenta. Hacé click en el botón de abajo para elegir una nueva:</p>
<div style="text-align:center;margin:24px 0"><a href="{link}" style="display:inline-block;padding:14px 32px;background:#2E2E7F;color:#FFFFFF;text-decoration:none;font-family:Consolas,monospace;font-size:13px;font-weight:700;letter-spacing:0.1em">RESTABLECER CONTRASEÑA</a></div>
<p style="color:#6B6B7E;font-size:12px;margin:24px 0 0">El link expira en 1 hora. Si no solicitaste este cambio, ignorá este mail — nadie puede resetear tu contraseña sin acceso a tu casilla.</p>
<p style="color:#6B6B7E;font-size:11px;margin-top:14px;word-break:break-all">Si el botón no funciona, copiá este link:<br><code style="font-family:Consolas,monospace;color:#2E2E7F">{link}</code></p>
</td></tr></table>
<p style="text-align:center;font-size:10px;color:#6B6B7E;margin-top:16px;font-family:Consolas,monospace;letter-spacing:0.05em">Dreamco S.A. · Uso interno</p>
</body></html>"""
    _send_mail(to, "[Dreamco POP] Recuperar contraseña", html)


def mail_invitacion(to: str, nombre_sugerido: str = "") -> None:
    """Notifica al destinatario que fue agregado a la whitelist y puede registrarse."""
    nombre_display = nombre_sugerido.strip() or to
    link = FRONTEND_URL
    html = (
        f'<!DOCTYPE html><html><head><meta charset="utf-8">'
        f'<meta name="color-scheme" content="light only"></head>'
        f'<body style="margin:0;padding:28px;background:#FAFAF7;'
        f'font-family:-apple-system,Segoe UI,system-ui,sans-serif;color:#1A1A40">'
        f'<table role="presentation" width="100%" style="max-width:560px;margin:0 auto;'
        f'background:#FFFFFF;border:1px solid #E0DED8;border-top:4px solid #2E2E7F">'
        f'<tr><td style="padding:32px 36px;text-align:center">'
        f'<img src="{FRONTEND_URL}/LOGO_DREAMCO.png" width="56" height="56" '
        f'style="display:block;margin:0 auto 16px"/>'
        f'<div style="font-size:11px;letter-spacing:0.25em;color:#E85050;'
        f'text-transform:uppercase;font-weight:700;margin-bottom:8px">'
        f'Dreamco POP · Acceso</div>'
        f'<h1 style="font-size:22px;margin:0 0 14px;color:#2E2E7F">'
        f'Fuiste invitado al catálogo</h1>'
        f'<p style="color:#1A1A40;font-size:14px;margin:0 0 24px;line-height:1.5">'
        f'Hola {nombre_display}, tu cuenta fue habilitada en el sistema de gestión '
        f'de material POP de Dreamco. Podés registrarte con este mail haciendo '
        f'click en el botón de abajo.</p>'
        f'<div style="text-align:center;margin:24px 0">'
        f'<a href="{link}" style="display:inline-block;padding:14px 32px;'
        f'background:#2E2E7F;color:#FFFFFF;text-decoration:none;'
        f'font-family:Consolas,monospace;font-size:13px;font-weight:700;'
        f'letter-spacing:0.1em">ACCEDER AL CATÁLOGO</a></div>'
        f'<p style="color:#6B6B7E;font-size:12px;margin:24px 0 0">'
        f'Si ya tenés cuenta con este mail, ingresá directamente. '
        f'Si no solicitaste este acceso, podés ignorar este mensaje.</p>'
        f'</td></tr></table>'
        f'<p style="text-align:center;font-size:10px;color:#6B6B7E;margin-top:16px;'
        f'font-family:Consolas,monospace;letter-spacing:0.05em">'
        f'Dreamco S.A. · Uso interno</p>'
        f'</body></html>'
    )
    _send_mail(to, "[Dreamco POP] Fuiste invitado al catálogo", html)


# ==================== HELPER PARA ENDPOINTS (extrae JWT del request) ====================
def extraer_jwt_del_header(auth_header: str) -> dict | None:
    """
    Acepta 'Bearer <token>' o solo '<token>'. Devuelve el payload del JWT o None.
    """
    if not auth_header:
        return None
    token = auth_header.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return decode_jwt(token)
