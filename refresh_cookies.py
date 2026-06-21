"""
refresh_cookies.py — Renueva las 3 cookies de sesion SULG usando Playwright.

FLUJO:
  1. Lee SULG_USER y SULG_PASS de .env.
  2. Abre Chromium headless, navega a pdv.sulg.com.ar, completa el form
     y ejecuta el JS de login (chequearLogin() que transforma el password).
  3. Extrae las 3 cookies de la sesion autenticada.
  4. Reescribe .env preservando todas las claves no-SULG-cookie y actualizando
     SULG_REQUEST_VERIFICATION_TOKEN / SULG_ASP_NET_SESSION_ID / SULG_AUTH_TOKEN_COOKIE.

USO:
  python refresh_cookies.py

SALIDA EXITOSA:
  [OK] Cookies refrescadas en .env (expira aprox. en X horas segun SULG).
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

LOGIN_URL = "https://pdv.sulg.com.ar/"
LOGIN_TIMEOUT_MS = 20000

# Cookie del navegador -> key en .env
COOKIE_TO_ENV = {
    "__RequestVerificationToken": "SULG_REQUEST_VERIFICATION_TOKEN",
    "ASP.NET_SessionId":           "SULG_ASP_NET_SESSION_ID",
    "SulgAuthTokenCookie":         "SULG_AUTH_TOKEN_COOKIE",
}


def login_y_obtener_cookies(user: str, password: str) -> dict[str, str]:
    """Ejecuta login headless y devuelve dict {cookie_name: value}."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context()
            page = ctx.new_page()

            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=LOGIN_TIMEOUT_MS)
            page.fill("input#UserName", user)
            page.fill("input#PasswordTmp", password)

            with page.expect_navigation(timeout=LOGIN_TIMEOUT_MS, wait_until="networkidle"):
                page.click("button[type=submit]")

            # Senal de login OK: aparecio SulgAuthTokenCookie en el contexto
            cookies = {c["name"]: c["value"] for c in ctx.cookies()}
            if "SulgAuthTokenCookie" not in cookies:
                # Si seguimos en /Login o hay un mensaje de error, capturarlo
                url = page.url
                raise RuntimeError(
                    f"Login SULG fallo. URL post-submit: {url}. "
                    "Verificar SULG_USER / SULG_PASS en .env."
                )

            return {name: cookies[name] for name in COOKIE_TO_ENV if name in cookies}
        finally:
            browser.close()


def actualizar_env(env_path: Path, nuevas_cookies: dict[str, str]) -> list[str]:
    """
    Reescribe .env actualizando las 3 cookies. Preserva todo lo demas
    (comentarios, lineas en blanco, otras vars).
    Devuelve lista de keys que fueron actualizadas.
    """
    actualizados: list[str] = []
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    out: list[str] = []

    # Mapa env_key -> nuevo_valor
    updates = {COOKIE_TO_ENV[c]: v for c, v in nuevas_cookies.items()}

    pistas_ya_escritas: set[str] = set()
    for line in lines:
        stripped = line.lstrip()
        matched = False
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                pistas_ya_escritas.add(key)
                actualizados.append(key)
                matched = True
        if not matched:
            out.append(line)

    # Si alguna key no estaba antes, appendear al final
    for key, val in updates.items():
        if key not in pistas_ya_escritas:
            out.append(f"{key}={val}")
            actualizados.append(key)

    env_path.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
    return actualizados


def refrescar_cookies_y_actualizar_env(env_path: Path = Path(".env")) -> dict[str, str]:
    """
    Hace login en SULG usando SULG_USER/SULG_PASS de .env y reescribe las 3 cookies
    en el mismo .env. Devuelve dict {nombre_cookie: nuevo_valor}.
    Pensado para ser llamado desde sulg_sync.py cuando detecta cookies vencidas.
    """
    load_dotenv(override=True)
    user = os.environ.get("SULG_USER", "").strip()
    password = os.environ.get("SULG_PASS", "").strip()
    if not user or not password:
        raise RuntimeError("Faltan SULG_USER y/o SULG_PASS en .env")

    cookies = login_y_obtener_cookies(user, password)
    faltantes = [c for c in COOKIE_TO_ENV if c not in cookies]
    if faltantes:
        raise RuntimeError(f"Login OK pero faltan cookies: {faltantes}")

    actualizar_env(env_path, cookies)
    load_dotenv(override=True)  # recargar para que os.environ refleje lo nuevo
    return cookies


def main() -> int:
    print(f"[...] Login headless en {LOGIN_URL}...")
    try:
        cookies = refrescar_cookies_y_actualizar_env()
    except PlaywrightTimeout as e:
        print(f"[ERROR] Timeout en el login: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 3
    print(f"[OK] Cookies refrescadas en .env: {list(COOKIE_TO_ENV[c] for c in cookies)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
