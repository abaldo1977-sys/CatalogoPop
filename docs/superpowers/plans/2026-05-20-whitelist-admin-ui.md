# Whitelist Admin UI (Fase 6K-D) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** UI admin para CRUD de whitelist con control de canales + tipos, invitación por mail automática, y acción masiva para propagar nuevos valores a todos los usuarios.

**Architecture:**
- Backend: 6 endpoints nuevos en `backend.py` + `mail_invitacion` en `auth.py` + schema en `backend_app/schemas.py`. Migración DB: `ALTER TABLE whitelist ADD COLUMN tipos`.
- Frontend: `AdminWhitelistSidebar` + `WhitelistForm` en `App.jsx`. Tipos y canales disponibles se obtienen de `/api/admin/productos/opciones` (admin-only, fuente de verdad del catálogo). Default al crear: todos los tipos EXCEPTO los 5 restringidos. Bulk action para propagar canal/tipo nuevo a todos los usuarios con lista explícita.
- Seguridad: todos los endpoints detrás de `requerir_admin`. La invitación solo se manda si el usuario no existe aún. La acción masiva solo toca entradas con array no vacío (no convierte usuarios irrestrictos en restringidos).

**Tech Stack:** FastAPI + psycopg + Supabase PostgreSQL, React 18 + Vite, estilos 100% inline, lucide-react.

---

## Archivos que cambian

| Acción | Archivo | Qué se toca |
|--------|---------|-------------|
| MODIFICAR | `supabase_schema.sql` | Agregar `ALTER TABLE whitelist ADD COLUMN IF NOT EXISTS tipos` |
| MODIFICAR | `auth.py` | Agregar `mail_invitacion()` |
| MODIFICAR | `backend_app/schemas.py` | `WhitelistEntradaIn` + `WhitelistBulkIn` |
| MODIFICAR | `backend.py` | 6 endpoints: GET, POST, PUT, DELETE, bulk-agregar, bulk-quitar |
| CREAR | `tests/conftest.py` | Stubs unificados con `delete` + `mail_invitacion` |
| CREAR | `tests/test_whitelist_admin.py` | Tests para los 6 endpoints |
| MODIFICAR | `catalogo/src/App.jsx` | `AdminWhitelistSidebar`, `WhitelistForm`, wire en `CatalogoPOP` |

---

## Task 1: `tests/conftest.py` con stubs completos

**Files:**
- Create: `tests/conftest.py`

`conftest.py` corre antes que cualquier test file. Al usar `sys.modules.setdefault`, los stubs que instala son los que usa `importlib.import_module("backend")` la primera vez. Los `install_dependency_stubs()` en los test files individuales quedan como no-ops.

- [ ] **Step 1: Crear `tests/conftest.py`**

```python
"""
tests/conftest.py — Stubs compartidos para todos los tests.
Corre antes de cualquier test file. Instala stubs ANTES de que backend
sea importado por primera vez. sys.modules.setdefault no sobreescribe
si ya existe, así que este archivo siempre gana por llegar primero.
"""
import sys
import types


class _HTTPExceptionStub(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class _FastAPIStub:
    def __init__(self, *a, **kw): pass
    def add_middleware(self, *a, **kw): pass
    def middleware(self, *a, **kw): return lambda fn: fn
    def get(self, *a, **kw): return lambda fn: fn
    def post(self, *a, **kw): return lambda fn: fn
    def put(self, *a, **kw): return lambda fn: fn
    def delete(self, *a, **kw): return lambda fn: fn


def _install_stubs():
    fastapi_stub = types.ModuleType("fastapi")
    fastapi_stub.FastAPI = _FastAPIStub
    fastapi_stub.Form = lambda default="": default
    fastapi_stub.Header = lambda default="": default
    fastapi_stub.HTTPException = _HTTPExceptionStub
    fastapi_stub.Request = object
    sys.modules.setdefault("fastapi", fastapi_stub)

    cors_stub = types.ModuleType("fastapi.middleware.cors")
    cors_stub.CORSMiddleware = object
    sys.modules.setdefault("fastapi.middleware", types.ModuleType("fastapi.middleware"))
    sys.modules.setdefault("fastapi.middleware.cors", cors_stub)

    responses_stub = types.ModuleType("fastapi.responses")
    responses_stub.HTMLResponse = str
    responses_stub.StreamingResponse = lambda content, media_type=None, headers=None: {
        "content": content, "media_type": media_type, "headers": headers or {},
    }
    sys.modules.setdefault("fastapi.responses", responses_stub)

    dotenv_stub = types.ModuleType("dotenv")
    dotenv_stub.load_dotenv = lambda *a, **kw: None
    sys.modules.setdefault("dotenv", dotenv_stub)

    auth_stub = types.ModuleType("auth")
    auth_stub.db_query = lambda *a, **kw: []
    auth_stub.db_query_one = lambda *a, **kw: None
    auth_stub.extraer_jwt_del_header = lambda *a, **kw: None
    auth_stub.buscar_usuario = lambda *a, **kw: None
    auth_stub.sincronizar_rol_desde_whitelist = lambda user: user
    auth_stub.mail_invitacion = lambda *a, **kw: None  # Fase 6K-D
    sys.modules.setdefault("auth", auth_stub)


_install_stubs()
```

- [ ] **Step 2: Verificar que los tests existentes siguen pasando**

```powershell
# Crear venv si no existe
if (-not (Test-Path "$env:TEMP\pop-pytest-venv")) {
    python -m venv "$env:TEMP\pop-pytest-venv"
    & "$env:TEMP\pop-pytest-venv\Scripts\pip" install -r requirements.txt openpyxl 2>&1 | Select-Object -Last 3
}
& "$env:TEMP\pop-pytest-venv\Scripts\python.exe" -m pytest tests/ -x -q 2>&1 | Select-Object -Last 5
```

Expected: `108 passed`.

---

## Task 2: Migración DB + schema `supabase_schema.sql`

**Files:**
- Modify: `supabase_schema.sql`

La columna `tipos` aún no existe en `whitelist`. El `ALTER TABLE IF NOT EXISTS` es idempotente — se puede correr múltiples veces sin error.

- [ ] **Step 1: Agregar columna `tipos` al schema**

En `supabase_schema.sql`, localizar el bloque existente:
```sql
ALTER TABLE whitelist
    ADD COLUMN IF NOT EXISTS depositos_operador JSONB NOT NULL DEFAULT '[]'::jsonb;
```

Agregar inmediatamente después:
```sql
ALTER TABLE whitelist
    ADD COLUMN IF NOT EXISTS tipos JSONB NOT NULL DEFAULT '[]'::jsonb;
```

- [ ] **Step 2: Ejecutar la migración en Supabase**

En el **SQL Editor de Supabase** → New query → ejecutar:
```sql
ALTER TABLE whitelist
    ADD COLUMN IF NOT EXISTS tipos JSONB NOT NULL DEFAULT '[]'::jsonb;
```

Expected: `ALTER TABLE` sin error. Verificar con `SELECT * FROM whitelist LIMIT 1` que la columna aparece.

---

## Task 3: `mail_invitacion` en `auth.py`

**Files:**
- Modify: `auth.py` (agregar función al final, antes del bloque HELPER)

La función reutiliza `_send_mail` y `FRONTEND_URL` ya definidos en el mismo archivo. El template sigue el mismo estilo HTML que `mail_otp` y `mail_reset_password`.

- [ ] **Step 1: Agregar `mail_invitacion` en `auth.py`**

Localizar la línea `def mail_reset_password(to: str, token: str) -> None:` (~línea 437) y agregar después de esa función:

```python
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
```

- [ ] **Step 2: Verificar compilación**

```powershell
python -m py_compile auth.py
```

Expected: sin output.

---

## Task 4: Schemas Pydantic

**Files:**
- Modify: `backend_app/schemas.py`
- Modify: `backend.py` (imports)

- [ ] **Step 1: Agregar schemas en `backend_app/schemas.py`**

Agregar al final del archivo:

```python
class WhitelistEntradaIn(StrictBaseModel):
    mail: str
    nombre_sugerido: str = ""
    telefono_sugerido: str = ""
    admin: bool = False
    canales: list[str] = []
    tipos: list[str] = []
    depositos_operador: list[int] = []
    notas: str = ""
    enviar_invitacion: bool = True  # Solo aplica en POST (crear); ignorado en PUT


class WhitelistBulkIn(StrictBaseModel):
    campo: str        # "canales" o "tipos"
    valor: str        # El valor a agregar o quitar
    operacion: str    # "agregar" o "quitar"
```

- [ ] **Step 2: Agregar al import de `backend.py`**

En el bloque `from backend_app.schemas import (...)`, agregar `WhitelistBulkIn` y `WhitelistEntradaIn`:

```python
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
)
```

- [ ] **Step 3: Verificar compilación**

```powershell
python -m py_compile backend.py backend_app/schemas.py
```

Expected: sin output.

---

## Task 5: Endpoints GET + POST + tests

**Files:**
- Modify: `backend.py` (insertar bloque antes de `@app.get("/api/diff/latest")`, línea ~1725)
- Create: `tests/test_whitelist_admin.py`

- [ ] **Step 1: Escribir el test file completo**

Crear `tests/test_whitelist_admin.py`:

```python
"""
Tests para endpoints de gestión de whitelist (Fase 6K-D).
Patrón idéntico a test_stock_admin_endpoints.py.
"""
import importlib
import sys
import types
import unittest
from unittest.mock import call, patch


def install_dependency_stubs():
    """No-op si conftest.py ya instaló los stubs."""
    if "fastapi" not in sys.modules:
        raise RuntimeError("conftest.py debe haber instalado los stubs primero")


install_dependency_stubs()
backend = importlib.import_module("backend")

ADMIN_USER = {"id": "uuid-admin", "mail": "admin@dreamco.com.ar", "admin": True, "verified": True}
WL_ROW = {
    "mail": "user@empresa.com",
    "nombre_sugerido": "User Test",
    "telefono_sugerido": "+54 11 1234-5678",
    "admin": False,
    "canales": ["SIN CANAL"],
    "tipos": ["POP LIVIANO", "POP RIGIDO"],
    "depositos_operador": [1],
    "notas": "test",
    "agregado_en": "2026-01-01T00:00:00+00:00",
}


class TestListarWhitelist(unittest.TestCase):
    def test_devuelve_items_y_total(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query", return_value=[WL_ROW]), \
             patch.object(backend.auth, "db_query_one", return_value={"n": 1}):
            resp = backend.admin_listar_whitelist(authorization="Bearer test")
        self.assertEqual(resp["total"], 1)
        self.assertEqual(len(resp["items"]), 1)
        self.assertEqual(resp["items"][0]["mail"], "user@empresa.com")

    def test_sin_jwt_lanza_401(self):
        with patch.object(backend, "requerir_admin",
                          side_effect=backend.HTTPException(401, "sin sesión")):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_listar_whitelist(authorization="")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_no_admin_lanza_403(self):
        with patch.object(backend, "requerir_admin",
                          side_effect=backend.HTTPException(403, "no admin")):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_listar_whitelist(authorization="Bearer user")
        self.assertEqual(ctx.exception.status_code, 403)


def _body(**kwargs):
    defaults = dict(
        mail="nuevo@empresa.com",
        nombre_sugerido="Nuevo User",
        telefono_sugerido="",
        admin=False,
        canales=["SIN CANAL"],
        tipos=["POP LIVIANO"],
        depositos_operador=[],
        notas="",
        enviar_invitacion=True,
    )
    defaults.update(kwargs)
    return backend.WhitelistEntradaIn(**defaults)


class TestCrearWhitelist(unittest.TestCase):
    def test_crea_registro_nuevo(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query") as mock_q, \
             patch.object(backend.auth, "buscar_usuario", return_value=None), \
             patch.object(backend.auth, "mail_invitacion") as mock_mail:
            resp = backend.admin_crear_whitelist(body=_body(), authorization="Bearer test")
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["mail"], "nuevo@empresa.com")
        insert_sql = mock_q.call_args[0][0]
        self.assertIn("INSERT INTO whitelist", insert_sql)

    def test_mail_duplicado_lanza_400(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value={"mail": "nuevo@empresa.com"}):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_crear_whitelist(body=_body(), authorization="Bearer test")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_normaliza_mail_a_lowercase(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=None), \
             patch.object(backend.auth, "mail_invitacion"):
            resp = backend.admin_crear_whitelist(
                body=_body(mail="NUEVO@Empresa.COM"), authorization="Bearer test"
            )
        self.assertEqual(resp["mail"], "nuevo@empresa.com")

    def test_manda_invitacion_si_usuario_no_existe(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=None), \
             patch.object(backend.auth, "mail_invitacion") as mock_mail:
            backend.admin_crear_whitelist(body=_body(enviar_invitacion=True), authorization="Bearer test")
        mock_mail.assert_called_once_with("nuevo@empresa.com", "Nuevo User")

    def test_no_manda_invitacion_si_usuario_ya_existe(self):
        user_existente = {**ADMIN_USER, "mail": "nuevo@empresa.com"}
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=user_existente), \
             patch.object(backend.auth, "sincronizar_rol_desde_whitelist"), \
             patch.object(backend.auth, "mail_invitacion") as mock_mail:
            backend.admin_crear_whitelist(body=_body(enviar_invitacion=True), authorization="Bearer test")
        mock_mail.assert_not_called()

    def test_no_manda_invitacion_si_flag_false(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=None), \
             patch.object(backend.auth, "mail_invitacion") as mock_mail:
            backend.admin_crear_whitelist(body=_body(enviar_invitacion=False), authorization="Bearer test")
        mock_mail.assert_not_called()

    def test_sincroniza_si_usuario_ya_existe(self):
        user_existente = {**ADMIN_USER, "mail": "nuevo@empresa.com"}
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=user_existente), \
             patch.object(backend.auth, "sincronizar_rol_desde_whitelist") as mock_sync, \
             patch.object(backend.auth, "mail_invitacion"):
            backend.admin_crear_whitelist(body=_body(), authorization="Bearer test")
        mock_sync.assert_called_once_with(user_existente)


class TestActualizarWhitelist(unittest.TestCase):
    def _body(self, **kwargs):
        return _body(mail="user@empresa.com", **kwargs)

    def test_actualiza_registro(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=WL_ROW), \
             patch.object(backend.auth, "db_query") as mock_q, \
             patch.object(backend.auth, "buscar_usuario", return_value=None):
            resp = backend.admin_actualizar_whitelist(
                mail="user@empresa.com", body=self._body(), authorization="Bearer test"
            )
        self.assertTrue(resp["ok"])
        self.assertIn("UPDATE whitelist", mock_q.call_args[0][0])

    def test_incluye_tipos_en_update(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=WL_ROW), \
             patch.object(backend.auth, "db_query") as mock_q, \
             patch.object(backend.auth, "buscar_usuario", return_value=None):
            backend.admin_actualizar_whitelist(
                mail="user@empresa.com",
                body=self._body(tipos=["POP LIVIANO", "POP RIGIDO"]),
                authorization="Bearer test",
            )
        params = mock_q.call_args[0][1]
        import json
        # tipos debe estar en los parámetros del UPDATE
        self.assertIn('["POP LIVIANO", "POP RIGIDO"]', [json.dumps(p) if isinstance(p, list) else p for p in params])

    def test_no_encontrado_lanza_404(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_actualizar_whitelist(
                    mail="noexiste@empresa.com", body=self._body(), authorization="Bearer test"
                )
        self.assertEqual(ctx.exception.status_code, 404)

    def test_sincroniza_usuario_existente(self):
        user_existente = {**ADMIN_USER, "mail": "user@empresa.com"}
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=WL_ROW), \
             patch.object(backend.auth, "db_query"), \
             patch.object(backend.auth, "buscar_usuario", return_value=user_existente), \
             patch.object(backend.auth, "sincronizar_rol_desde_whitelist") as mock_sync:
            backend.admin_actualizar_whitelist(
                mail="user@empresa.com", body=self._body(), authorization="Bearer test"
            )
        mock_sync.assert_called_once_with(user_existente)


class TestEliminarWhitelist(unittest.TestCase):
    def test_elimina_registro(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=WL_ROW), \
             patch.object(backend.auth, "db_query") as mock_q:
            resp = backend.admin_eliminar_whitelist(
                mail="user@empresa.com", authorization="Bearer test"
            )
        self.assertTrue(resp["ok"])
        self.assertIn("DELETE FROM whitelist", mock_q.call_args[0][0])

    def test_no_encontrado_lanza_404(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=None):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_eliminar_whitelist(
                    mail="noexiste@empresa.com", authorization="Bearer test"
                )
        self.assertEqual(ctx.exception.status_code, 404)

    def test_normaliza_mail(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query_one", return_value=WL_ROW), \
             patch.object(backend.auth, "db_query") as mock_q:
            backend.admin_eliminar_whitelist(
                mail="USER@Empresa.COM", authorization="Bearer test"
            )
        self.assertEqual(mock_q.call_args[0][1][0], "user@empresa.com")


class TestWhitelistBulk(unittest.TestCase):
    def _body(self, campo="canales", valor="SUPERMERCADOS", operacion="agregar"):
        return backend.WhitelistBulkIn(campo=campo, valor=valor, operacion=operacion)

    def test_agregar_canal_a_entradas_restringidas(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query") as mock_q, \
             patch.object(backend.auth, "db_query_one", return_value={"n": 2}):
            resp = backend.admin_whitelist_bulk(body=self._body(), authorization="Bearer test")
        self.assertTrue(resp["ok"])
        self.assertIn("afectadas", resp)
        sql = mock_q.call_args[0][0]
        self.assertIn("UPDATE whitelist", sql)

    def test_quitar_tipo_de_todas_las_entradas(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER), \
             patch.object(backend.auth, "db_query") as mock_q, \
             patch.object(backend.auth, "db_query_one", return_value={"n": 3}):
            resp = backend.admin_whitelist_bulk(
                body=self._body(campo="tipos", valor="POP LIVIANO", operacion="quitar"),
                authorization="Bearer test",
            )
        self.assertTrue(resp["ok"])

    def test_campo_invalido_lanza_400(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_whitelist_bulk(
                    body=self._body(campo="admin"),  # campo no permitido
                    authorization="Bearer test",
                )
        self.assertEqual(ctx.exception.status_code, 400)

    def test_operacion_invalida_lanza_400(self):
        with patch.object(backend, "requerir_admin", return_value=ADMIN_USER):
            with self.assertRaises(backend.HTTPException) as ctx:
                backend.admin_whitelist_bulk(
                    body=self._body(operacion="borrar"),  # operación no válida
                    authorization="Bearer test",
                )
        self.assertEqual(ctx.exception.status_code, 400)
```

- [ ] **Step 2: Correr tests — deben fallar (endpoints no existen aún)**

```powershell
& "$env:TEMP\pop-pytest-venv\Scripts\python.exe" -m pytest tests/test_whitelist_admin.py -v 2>&1 | Select-Object -Last 15
```

Expected: `AttributeError: module 'backend' has no attribute 'admin_listar_whitelist'`.

- [ ] **Step 3: Agregar bloque de endpoints en `backend.py`**

Insertar el bloque completo inmediatamente antes de `@app.get("/api/diff/latest")` (~línea 1725):

```python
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

    valor_json = json.dumps([body.valor])  # "[\"SUPERMERCADOS\"]"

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
    n = 0
    for row in (afectados or []):
        user = auth.buscar_usuario(row["mail"])
        if user:
            auth.sincronizar_rol_desde_whitelist(user)
            n += 1

    total_row = auth.db_query_one(
        "SELECT COUNT(*) AS n FROM whitelist", ()
    )
    return {"ok": True, "afectadas": total_row["n"] if total_row else 0}
```

- [ ] **Step 4: Correr todos los tests de whitelist**

```powershell
& "$env:TEMP\pop-pytest-venv\Scripts\python.exe" -m pytest tests/test_whitelist_admin.py -v
```

Expected: `20 passed`.

- [ ] **Step 5: Correr suite completa**

```powershell
& "$env:TEMP\pop-pytest-venv\Scripts\python.exe" -m pytest tests/ -q 2>&1 | Select-Object -Last 5
```

Expected: `128 passed`.

- [ ] **Step 6: Compilar**

```powershell
python -m py_compile backend.py backend_app/schemas.py auth.py
```

Expected: sin output.

---

## Task 6: Componente `AdminWhitelistSidebar` en `App.jsx`

**Files:**
- Modify: `catalogo/src/App.jsx`

Insertar inmediatamente antes de `function AuthScreen({ onAuthOk, adminContacto })` (~línea 4895).

Tipos y canales disponibles se obtienen de `/api/admin/productos/opciones` (admin-only, fuente de verdad del catálogo). Default al crear: todos los tipos del catálogo EXCEPTO los 5 restringidos.

- [ ] **Step 1: Agregar constante de tipos excluidos por defecto**

Insertar antes de los nuevos componentes:

```jsx
// ==================== WHITELIST ADMIN (Fase 6K-D) ====================

const TIPOS_EXCLUIDOS_DEFAULT = new Set([
    'ACTIVOS',
    'MERCHANDISING',
    'MUESTRAS',
    'PRODUCTO',
    'ELEM. ACTIVACION PDV',
]);
```

- [ ] **Step 2: Agregar `WhitelistForm`**

```jsx
function WhitelistForm({ initialData, opcionesDisponibles, depositos, onSubmit, onCancel }) {
    const esEdicion = !!initialData;
    const tiposDisponibles = opcionesDisponibles.tipos || [];
    const canalesDisponibles = opcionesDisponibles.canales || [];

    const defaultTipos = tiposDisponibles.filter(t => !TIPOS_EXCLUIDOS_DEFAULT.has(t));

    const [form, setForm] = useState(() => initialData || {
        mail: '', nombre_sugerido: '', telefono_sugerido: '',
        admin: false,
        canales: [],
        tipos: defaultTipos,
        depositos_operador: [],
        notas: '',
        enviar_invitacion: true,
    });
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState('');

    const toggleCanal = (c) => setForm(f => ({
        ...f,
        canales: f.canales.includes(c) ? f.canales.filter(x => x !== c) : [...f.canales, c],
    }));

    const toggleTipo = (t) => setForm(f => ({
        ...f,
        tipos: f.tipos.includes(t) ? f.tipos.filter(x => x !== t) : [...f.tipos, t],
    }));

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!form.mail.trim()) { setError('El mail es obligatorio.'); return; }
        setSaving(true); setError('');
        try { await onSubmit(form); }
        catch (err) { setError(err.message || 'Error al guardar.'); }
        finally { setSaving(false); }
    };

    const inputStyle = {
        width: '100%', padding: '10px 12px', boxSizing: 'border-box',
        border: '1.5px solid #D0CFC8', fontFamily: '"JetBrains Mono", monospace',
        fontSize: 13, color: '#1A1A40', outline: 'none', backgroundColor: '#FAFAF7',
    };
    const labelStyle = {
        display: 'block', fontSize: 11, fontWeight: 600,
        letterSpacing: '0.08em', color: '#6B6B7E', marginBottom: 6,
        textTransform: 'uppercase',
    };
    const chipBase = {
        display: 'inline-flex', alignItems: 'center', padding: '5px 11px',
        fontSize: 11, fontFamily: '"JetBrains Mono", monospace',
        fontWeight: 600, letterSpacing: '0.04em', cursor: 'pointer',
        borderRadius: 2, border: '1.5px solid transparent', margin: '3px',
        userSelect: 'none',
    };

    return (
        <form onSubmit={handleSubmit}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#2E2E7F',
                letterSpacing: '0.1em', textTransform: 'uppercase', marginBottom: 20 }}>
                {esEdicion ? `EDITAR · ${initialData.mail}` : 'NUEVA ENTRADA'}
            </div>

            {error && (
                <div style={{ backgroundColor: '#FEF2F2', border: '1px solid #FCA5A5',
                    color: '#991B1B', padding: '10px 12px', fontSize: 12, marginBottom: 16 }}>
                    {error}
                </div>
            )}

            {/* Mail */}
            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Mail *</label>
                <input type="email" required value={form.mail} disabled={esEdicion}
                    onChange={e => setForm(f => ({ ...f, mail: e.target.value }))}
                    style={{ ...inputStyle, backgroundColor: esEdicion ? '#F0F0EB' : '#FAFAF7' }} />
            </div>

            {/* Nombre + Teléfono */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}>
                <div>
                    <label style={labelStyle}>Nombre sugerido</label>
                    <input type="text" value={form.nombre_sugerido}
                        onChange={e => setForm(f => ({ ...f, nombre_sugerido: e.target.value }))}
                        style={inputStyle} />
                </div>
                <div>
                    <label style={labelStyle}>Teléfono sugerido</label>
                    <input type="text" value={form.telefono_sugerido}
                        onChange={e => setForm(f => ({ ...f, telefono_sugerido: e.target.value }))}
                        style={inputStyle} />
                </div>
            </div>

            {/* Admin checkbox */}
            <div style={{ marginBottom: 16, display: 'flex', alignItems: 'center', gap: 10 }}>
                <input type="checkbox" id="wl-admin" checked={form.admin}
                    onChange={e => setForm(f => ({ ...f, admin: e.target.checked }))}
                    style={{ width: 16, height: 16, cursor: 'pointer' }} />
                <label htmlFor="wl-admin" style={{ fontSize: 13, cursor: 'pointer',
                    fontFamily: '"JetBrains Mono", monospace', fontWeight: 600, color: '#1A1A40' }}>
                    Administrador (acceso total, sin restricciones)
                </label>
            </div>

            {/* Canales — chips toggle */}
            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>
                    Canales &nbsp;
                    <span style={{ fontWeight: 400, color: '#9B9B9B', textTransform: 'none' }}>
                        — vacío = sin restricción
                    </span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {canalesDisponibles.map(c => {
                        const activo = form.canales.includes(c);
                        return (
                            <span key={c} onClick={() => toggleCanal(c)} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#2E2E7F' : '#F5F5F0',
                                color: activo ? '#FFF' : '#6B6B7E',
                                borderColor: activo ? '#2E2E7F' : '#D0CFC8',
                            }}>
                                {c}
                            </span>
                        );
                    })}
                </div>
            </div>

            {/* Tipos — chips toggle con defaults */}
            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>
                    Tipos de artículo &nbsp;
                    <span style={{ fontWeight: 400, color: '#9B9B9B', textTransform: 'none' }}>
                        — vacío = sin restricción · default excluye los 5 tipos internos
                    </span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {tiposDisponibles.map(t => {
                        const activo = form.tipos.includes(t);
                        const esExcluidoDefault = TIPOS_EXCLUIDOS_DEFAULT.has(t);
                        return (
                            <span key={t} onClick={() => toggleTipo(t)} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#059669' : '#F5F5F0',
                                color: activo ? '#FFF' : esExcluidoDefault ? '#DC2626' : '#6B6B7E',
                                borderColor: activo ? '#059669' : esExcluidoDefault ? '#FCA5A5' : '#D0CFC8',
                            }}
                            title={esExcluidoDefault ? 'Excluido por defecto (tipo interno)' : ''}>
                                {t}
                            </span>
                        );
                    })}
                </div>
                <div style={{ marginTop: 6, fontSize: 11, color: '#9B9B9B' }}>
                    Los chips en <span style={{ color: '#DC2626', fontWeight: 600 }}>rojo</span> son tipos internos excluidos por defecto.
                </div>
            </div>

            {/* Depósitos operador */}
            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Depósitos operador</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {depositos.map(d => {
                        const activo = form.depositos_operador.includes(d.id);
                        return (
                            <span key={d.id} onClick={() => {
                                setForm(f => ({
                                    ...f,
                                    depositos_operador: activo
                                        ? f.depositos_operador.filter(x => x !== d.id)
                                        : [...f.depositos_operador, d.id],
                                }));
                            }} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#D97706' : '#F5F5F0',
                                color: activo ? '#FFF' : '#6B6B7E',
                                borderColor: activo ? '#D97706' : '#D0CFC8',
                            }}>
                                {d.nombre}
                            </span>
                        );
                    })}
                </div>
            </div>

            {/* Notas */}
            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Notas</label>
                <textarea value={form.notas} rows={2}
                    onChange={e => setForm(f => ({ ...f, notas: e.target.value }))}
                    style={{ ...inputStyle, resize: 'vertical', minHeight: 48 }} />
            </div>

            {/* Invitación — solo en modo crear */}
            {!esEdicion && (
                <div style={{ marginBottom: 20, display: 'flex', alignItems: 'center', gap: 10,
                    padding: '10px 14px', backgroundColor: '#EEF2FF', border: '1px solid #C7D2FE' }}>
                    <input type="checkbox" id="wl-invitar" checked={form.enviar_invitacion}
                        onChange={e => setForm(f => ({ ...f, enviar_invitacion: e.target.checked }))}
                        style={{ width: 16, height: 16, cursor: 'pointer' }} />
                    <label htmlFor="wl-invitar" style={{ fontSize: 13, cursor: 'pointer',
                        fontFamily: '"JetBrains Mono", monospace', color: '#2E2E7F', fontWeight: 600 }}>
                        Enviar mail de invitación al usuario
                    </label>
                </div>
            )}

            {/* Acciones */}
            <div style={{ display: 'flex', gap: 10, paddingTop: 12, borderTop: '1px solid #E0DED8' }}>
                <button type="submit" disabled={saving} style={{
                    padding: '10px 22px', backgroundColor: saving ? '#CCC' : '#2E2E7F',
                    color: '#FFF', border: 'none', cursor: saving ? 'not-allowed' : 'pointer',
                    fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                    fontWeight: 700, letterSpacing: '0.06em',
                }}>
                    {saving ? 'GUARDANDO…' : 'GUARDAR'}
                </button>
                <button type="button" onClick={onCancel} style={{
                    padding: '10px 22px', backgroundColor: '#FFF', color: '#2E2E7F',
                    border: '1.5px solid #2E2E7F', cursor: 'pointer',
                    fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                    fontWeight: 700, letterSpacing: '0.06em',
                }}>
                    CANCELAR
                </button>
            </div>
        </form>
    );
}
```

- [ ] **Step 3: Agregar `BulkPanel` (acción masiva)**

```jsx
function WhitelistBulkPanel({ opcionesDisponibles, onClose }) {
    const [campo, setCampo] = useState('canales');
    const [valor, setValor] = useState('');
    const [operacion, setOperacion] = useState('agregar');
    const [loading, setLoading] = useState(false);
    const [resultado, setResultado] = useState(null);
    const [error, setError] = useState('');

    const opciones = campo === 'canales'
        ? (opcionesDisponibles.canales || [])
        : (opcionesDisponibles.tipos || []);

    const handleAplicar = async () => {
        if (!valor) { setError('Seleccioná un valor.'); return; }
        setLoading(true); setError(''); setResultado(null);
        try {
            const data = await apiCall('/api/admin/whitelist/bulk', {
                method: 'POST',
                body: { campo, valor, operacion },
            });
            setResultado(data.afectadas);
        } catch (err) {
            setError(err.message || 'Error al aplicar.');
        } finally {
            setLoading(false);
        }
    };

    const btnStyle = (activo, color) => ({
        padding: '8px 16px', border: `1.5px solid ${color}`,
        backgroundColor: activo ? color : '#FFF', color: activo ? '#FFF' : color,
        cursor: 'pointer', fontSize: 12,
        fontFamily: '"JetBrains Mono", monospace', fontWeight: 700,
    });

    return (
        <div style={{ padding: '20px 24px', backgroundColor: '#FAFAF7',
            border: '2px solid #D97706', marginBottom: 20 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#D97706',
                letterSpacing: '0.1em', textTransform: 'uppercase', marginBottom: 16 }}>
                APLICAR A TODOS LOS USUARIOS RESTRINGIDOS
            </div>
            <div style={{ fontSize: 12, color: '#6B6B7E', marginBottom: 16 }}>
                Agrega o quita un valor de <b>todos</b> los usuarios que ya tienen lista explícita.
                Usuarios sin restricción (lista vacía) no se ven afectados.
            </div>

            {error && <div style={{ color: '#DC2626', fontSize: 12, marginBottom: 12 }}>{error}</div>}
            {resultado !== null && (
                <div style={{ color: '#059669', fontSize: 12, marginBottom: 12, fontWeight: 700 }}>
                    ✓ Operación aplicada sobre {resultado} entradas.
                </div>
            )}

            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'flex-end' }}>
                <div>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>CAMPO</div>
                    <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" onClick={() => { setCampo('canales'); setValor(''); }}
                            style={btnStyle(campo === 'canales', '#2E2E7F')}>CANALES</button>
                        <button type="button" onClick={() => { setCampo('tipos'); setValor(''); }}
                            style={btnStyle(campo === 'tipos', '#2E2E7F')}>TIPOS</button>
                    </div>
                </div>
                <div>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>OPERACIÓN</div>
                    <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" onClick={() => setOperacion('agregar')}
                            style={btnStyle(operacion === 'agregar', '#059669')}>AGREGAR</button>
                        <button type="button" onClick={() => setOperacion('quitar')}
                            style={btnStyle(operacion === 'quitar', '#DC2626')}>QUITAR</button>
                    </div>
                </div>
                <div style={{ flex: 1, minWidth: 160 }}>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>VALOR</div>
                    <select value={valor} onChange={e => setValor(e.target.value)}
                        style={{ width: '100%', padding: '9px 12px', border: '1.5px solid #D0CFC8',
                            fontFamily: '"JetBrains Mono", monospace', fontSize: 12, outline: 'none' }}>
                        <option value="">— seleccionar —</option>
                        {opciones.map(o => <option key={o} value={o}>{o}</option>)}
                    </select>
                </div>
                <button type="button" onClick={handleAplicar} disabled={loading || !valor}
                    style={{ padding: '9px 18px', backgroundColor: loading ? '#CCC' : '#D97706',
                        color: '#FFF', border: 'none', cursor: loading ? 'not-allowed' : 'pointer',
                        fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                        fontWeight: 700, letterSpacing: '0.06em', opacity: !valor ? 0.5 : 1 }}>
                    {loading ? '…' : 'APLICAR'}
                </button>
                <button type="button" onClick={onClose}
                    style={{ padding: '9px 14px', backgroundColor: '#FFF', color: '#6B6B7E',
                        border: '1.5px solid #D0CFC8', cursor: 'pointer',
                        fontSize: 12, fontFamily: '"JetBrains Mono", monospace', fontWeight: 700 }}>
                    CERRAR
                </button>
            </div>
        </div>
    );
}
```

- [ ] **Step 4: Agregar `AdminWhitelistSidebar`**

```jsx
function AdminWhitelistSidebar({ onClose }) {
    const [items, setItems] = useState([]);
    const [total, setTotal] = useState(0);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [vista, setVista] = useState('lista');      // 'lista' | 'nuevo' | 'editar'
    const [editando, setEditando] = useState(null);
    const [depositos, setDepositos] = useState([]);
    const [opciones, setOpciones] = useState({ tipos: [], canales: [] });
    const [search, setSearch] = useState('');
    const [eliminando, setEliminando] = useState('');
    const [showBulk, setShowBulk] = useState(false);

    const cargar = () => {
        setLoading(true); setError('');
        apiCall('/api/admin/whitelist?limit=200')
            .then(data => { setItems(data.items || []); setTotal(data.total || 0); })
            .catch(err => setError(err.message || 'No se pudo cargar la whitelist.'))
            .finally(() => setLoading(false));
    };

    useEffect(() => {
        cargar();
        // Tipos y canales desde fuente de verdad del catálogo (admin-only)
        apiCall('/api/admin/productos/opciones')
            .then(data => setOpciones({
                tipos: (data.tipos || []).filter(Boolean).sort(),
                canales: (data.canal || []).filter(Boolean).sort(),
            }))
            .catch(() => {});
        apiCall('/api/admin/depositos?solo_activos=false')
            .then(data => setDepositos(data.items || []))
            .catch(() => {});
    }, []);

    const handleGuardar = async (form) => {
        if (vista === 'nuevo') {
            await apiCall('/api/admin/whitelist', { method: 'POST', body: form });
        } else {
            await apiCall(
                `/api/admin/whitelist/${encodeURIComponent(editando.mail)}`,
                { method: 'PUT', body: form }
            );
        }
        setVista('lista'); setEditando(null);
        cargar();
    };

    const handleEliminar = async (mail) => {
        if (!window.confirm(
            `¿Eliminar ${mail} de la whitelist?\n\n` +
            `El usuario conservará su cuenta si ya se registró, ` +
            `pero no podrá renovar permisos.`
        )) return;
        setEliminando(mail); setError('');
        try {
            await apiCall(`/api/admin/whitelist/${encodeURIComponent(mail)}`, { method: 'DELETE' });
            cargar();
        } catch (err) {
            setError(err.message || 'Error al eliminar.');
        } finally {
            setEliminando('');
        }
    };

    const filtrados = search.trim()
        ? items.filter(it =>
            it.mail.toLowerCase().includes(search.toLowerCase()) ||
            (it.nombre_sugerido || '').toLowerCase().includes(search.toLowerCase())
        )
        : items;

    return (
        <div onClick={onClose} style={{
            position: 'fixed', inset: 0, backgroundColor: 'rgba(46,46,127,0.5)',
            zIndex: 220, display: 'flex', justifyContent: 'flex-end', backdropFilter: 'blur(2px)',
        }}>
            <div onClick={e => e.stopPropagation()} style={{
                width: '100%', maxWidth: 800, backgroundColor: '#FAFAF7',
                height: '100%', overflow: 'hidden', borderLeft: '2px solid #2E2E7F',
                display: 'flex', flexDirection: 'column',
            }}>
                {/* Header */}
                <div style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F',
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    flexShrink: 0 }}>
                    <div>
                        <div style={{ fontSize: 11, letterSpacing: '0.15em', color: '#E85050',
                            textTransform: 'uppercase', fontWeight: 700,
                            fontFamily: '"JetBrains Mono", monospace', marginBottom: 4 }}>
                            ADMIN · WHITELIST
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 700, color: '#1A1A40' }}>
                            {vista === 'lista'
                                ? `${total} entrada${total !== 1 ? 's' : ''}`
                                : vista === 'nuevo' ? 'Nueva entrada'
                                : `Editar · ${editando?.mail}`}
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        {vista === 'lista' && (
                            <>
                                <button onClick={() => setShowBulk(v => !v)} style={{
                                    padding: '8px 14px', backgroundColor: showBulk ? '#D97706' : '#FFF',
                                    color: showBulk ? '#FFF' : '#D97706',
                                    border: '1.5px solid #D97706', cursor: 'pointer',
                                    fontSize: 11, fontFamily: '"JetBrains Mono", monospace',
                                    fontWeight: 700, letterSpacing: '0.05em',
                                }}>
                                    APLICAR A TODOS
                                </button>
                                <button onClick={() => setVista('nuevo')} style={{
                                    padding: '8px 16px', backgroundColor: '#2E2E7F', color: '#FFF',
                                    border: 'none', cursor: 'pointer', fontSize: 12,
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontWeight: 700, letterSpacing: '0.06em',
                                }}>
                                    + NUEVA ENTRADA
                                </button>
                            </>
                        )}
                        <button onClick={onClose} style={{
                            background: 'none', border: '1.5px solid #2E2E7F',
                            cursor: 'pointer', fontSize: 18, color: '#2E2E7F',
                            width: 36, height: 36, display: 'flex',
                            alignItems: 'center', justifyContent: 'center',
                        }}>✕</button>
                    </div>
                </div>

                {/* Body */}
                <div style={{ flex: 1, overflow: 'auto', padding: '20px 24px' }}>
                    {error && (
                        <div style={{ backgroundColor: '#FEF2F2', border: '1px solid #FCA5A5',
                            color: '#991B1B', padding: '10px 12px', fontSize: 12, marginBottom: 16 }}>
                            {error}
                        </div>
                    )}

                    {vista !== 'lista' ? (
                        <WhitelistForm
                            initialData={vista === 'editar' ? editando : null}
                            opcionesDisponibles={opciones}
                            depositos={depositos}
                            onSubmit={handleGuardar}
                            onCancel={() => { setVista('lista'); setEditando(null); }}
                        />
                    ) : (
                        <>
                            {showBulk && (
                                <WhitelistBulkPanel
                                    opcionesDisponibles={opciones}
                                    onClose={() => { setShowBulk(false); cargar(); }}
                                />
                            )}

                            <div style={{ marginBottom: 16 }}>
                                <input type="text" placeholder="Buscar por mail o nombre…"
                                    value={search} onChange={e => setSearch(e.target.value)}
                                    style={{ width: '100%', padding: '10px 12px', boxSizing: 'border-box',
                                        border: '1.5px solid #D0CFC8', fontSize: 13,
                                        fontFamily: '"JetBrains Mono", monospace', outline: 'none' }} />
                            </div>

                            {loading ? (
                                <div style={{ color: '#6B6B7E', fontSize: 13 }}>Cargando…</div>
                            ) : filtrados.length === 0 ? (
                                <div style={{ color: '#6B6B7E', fontSize: 13 }}>
                                    {search ? 'Sin resultados.' : 'La whitelist está vacía.'}
                                </div>
                            ) : (
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                    {filtrados.map(it => (
                                        <div key={it.mail} style={{
                                            border: '1px solid #E0DED8', backgroundColor: '#FFF',
                                            padding: '12px 16px', display: 'flex',
                                            justifyContent: 'space-between',
                                            alignItems: 'flex-start', gap: 12,
                                        }}>
                                            <div style={{ flex: 1, minWidth: 0 }}>
                                                <div style={{ display: 'flex', alignItems: 'center',
                                                    gap: 8, marginBottom: 4, flexWrap: 'wrap' }}>
                                                    <span style={{ fontSize: 13, fontWeight: 700,
                                                        color: '#1A1A40',
                                                        fontFamily: '"JetBrains Mono", monospace' }}>
                                                        {it.mail}
                                                    </span>
                                                    {it.admin && (
                                                        <span style={{ fontSize: 9,
                                                            backgroundColor: '#E85050', color: '#FFF',
                                                            padding: '1px 6px', letterSpacing: '0.1em',
                                                            fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 700 }}>ADMIN</span>
                                                    )}
                                                </div>
                                                {it.nombre_sugerido && (
                                                    <div style={{ fontSize: 12, color: '#6B6B7E', marginBottom: 6 }}>
                                                        {it.nombre_sugerido}
                                                    </div>
                                                )}
                                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                                                    {(it.canales || []).map(c => (
                                                        <span key={c} style={{ fontSize: 10,
                                                            padding: '2px 7px', backgroundColor: '#EEF2FF',
                                                            color: '#2E2E7F', fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 600 }}>{c}</span>
                                                    ))}
                                                    {(it.tipos || []).map(t => (
                                                        <span key={t} style={{ fontSize: 10,
                                                            padding: '2px 7px', backgroundColor: '#ECFDF5',
                                                            color: '#059669', fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 600 }}>{t}</span>
                                                    ))}
                                                </div>
                                            </div>
                                            <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                                                <button onClick={() => { setEditando(it); setVista('editar'); }}
                                                    style={{ padding: '6px 12px', backgroundColor: '#FFF',
                                                        color: '#2E2E7F', border: '1.5px solid #2E2E7F',
                                                        cursor: 'pointer', fontSize: 11,
                                                        fontFamily: '"JetBrains Mono", monospace',
                                                        fontWeight: 700 }}>EDITAR</button>
                                                <button
                                                    disabled={eliminando === it.mail}
                                                    onClick={() => handleEliminar(it.mail)}
                                                    style={{ padding: '6px 12px', backgroundColor: '#FFF',
                                                        color: '#DC2626', border: '1.5px solid #DC2626',
                                                        cursor: eliminando === it.mail ? 'not-allowed' : 'pointer',
                                                        fontSize: 11, opacity: eliminando === it.mail ? 0.5 : 1,
                                                        fontFamily: '"JetBrains Mono", monospace',
                                                        fontWeight: 700 }}>ELIMINAR</button>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </>
                    )}
                </div>
            </div>
        </div>
    );
}
```

---

## Task 7: Wire en `CatalogoPOP`

**Files:**
- Modify: `catalogo/src/App.jsx` (sección `CatalogoPOP`, ~líneas 240-1205)

- [ ] **Step 1: Agregar estado `showAdminWhitelist`**

Localizar (~línea 243):
```jsx
    const [showAdminStock, setShowAdminStock] = useState(false);
```
Agregar después:
```jsx
    const [showAdminWhitelist, setShowAdminWhitelist] = useState(false);
```

- [ ] **Step 2: Agregar botón WHITELIST en el header**

Localizar el bloque del botón HISTORIAL (~línea 889). Dentro del mismo `<>…</>`, agregar después del botón HISTORIAL:
```jsx
                                {usuario.admin && (
                                    <button
                                        onClick={() => setShowAdminWhitelist(true)}
                                        title="Gestionar whitelist de usuarios"
                                        className="catalogo-action-button"
                                        style={{
                                            backgroundColor: '#FFFFFF',
                                            color: '#2E2E7F',
                                            border: '2px solid #2E2E7F',
                                            padding: '12px 16px',
                                            fontFamily: '"JetBrains Mono", monospace',
                                            fontSize: 13,
                                            fontWeight: 600,
                                            cursor: 'pointer',
                                            display: 'flex',
                                            alignItems: 'center',
                                            gap: 8,
                                            letterSpacing: '0.05em',
                                        }}
                                    >
                                        <Users size={16} strokeWidth={2.5} />
                                        <span>WHITELIST</span>
                                    </button>
                                )}
```

- [ ] **Step 3: Agregar `Users` al import de lucide-react**

Localizar la línea de imports de lucide-react (~línea 1) y agregar `Users`:
```jsx
import { ..., Users } from 'lucide-react';
```

- [ ] **Step 4: Renderizar `AdminWhitelistSidebar`**

Localizar (~línea 1203):
```jsx
            {showAdminStock && usuario.admin && (
                <AdminStockSidebar onClose={() => setShowAdminStock(false)} />
            )}
```
Agregar inmediatamente después:
```jsx
            {showAdminWhitelist && usuario.admin && (
                <AdminWhitelistSidebar onClose={() => setShowAdminWhitelist(false)} />
            )}
```

---

## Task 8: Verificar build + commit

- [ ] **Step 1: Verificar ícono `Users` disponible en lucide-react**

```powershell
cd catalogo
npm.cmd run build 2>&1 | Select-Object -Last 10
```

Si falla con `Users is not exported`, reemplazar por `UserCheck`:
```powershell
# En App.jsx, reemplazar Users por UserCheck en import y en uso
(Get-Content src\App.jsx) -replace 'Users ', 'UserCheck ' | Set-Content src\App.jsx
```

Expected: `dist/` generado sin errores.

- [ ] **Step 2: Suite completa de tests**

```powershell
cd ..
& "$env:TEMP\pop-pytest-venv\Scripts\python.exe" -m pytest tests/ -q 2>&1 | Select-Object -Last 5
```

Expected: `128 passed`.

- [ ] **Step 3: Compilar backend + auth**

```powershell
python -m py_compile backend.py backend_app/schemas.py auth.py
```

Expected: sin output.

- [ ] **Step 4: Limpiar artefactos**

```powershell
Remove-Item -Recurse -Force catalogo\dist -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force catalogo\node_modules -ErrorAction SilentlyContinue
```

- [ ] **Step 5: Commit**

```powershell
git add tests/conftest.py tests/test_whitelist_admin.py `
        backend_app/schemas.py backend.py auth.py `
        supabase_schema.sql catalogo/src/App.jsx
git status
git commit -m "Fase 6K-D: UI admin whitelist con canales, tipos, invitacion y bulk

- ALTER TABLE whitelist ADD COLUMN tipos JSONB
- mail_invitacion() en auth.py (mismo template que OTP/reset)
- 6 endpoints: GET/POST/PUT/DELETE /api/admin/whitelist + bulk
- Invitacion automatica al crear si el usuario no existe aun
- Bulk action: agregar/quitar canal o tipo a todos los restringidos
- AdminWhitelistSidebar con chips toggle, defaults seguros para tipos
- TIPOS_EXCLUIDOS_DEFAULT hardcodeados, opciones desde /api/admin/productos/opciones
- tests/conftest.py unifica stubs (habilita @app.delete)
- 20 tests nuevos (128 total)"
```

---

## Self-Review

**Spec coverage:**
- ✅ CRUD whitelist: GET, POST, PUT, DELETE
- ✅ Campo `tipos` en whitelist (migration + endpoints + form)
- ✅ Campo `canales` en form con chips toggle
- ✅ Tipos y canales disponibles desde fuente de verdad del catálogo (`/api/admin/productos/opciones`, admin-only)
- ✅ Default al crear: todos los tipos EXCEPTO `TIPOS_EXCLUIDOS_DEFAULT`
- ✅ `mail_invitacion` solo si usuario no existe aún y `enviar_invitacion=True`
- ✅ No manda invitación si usuario ya existe (sincroniza en cambio)
- ✅ Bulk action: agrega/quita valor a entradas con lista explícita, respeta `[]` (irrestrictos)
- ✅ Sincronización inmediata a `users` en POST, PUT y bulk
- ✅ `conftest.py` habilita `@app.delete` para toda la suite
- ✅ 20 tests nuevos

**Seguridad:**
- Todos los endpoints detrás de `requerir_admin` (403 si no es admin)
- Bulk usa f-string solo para nombre de columna validado contra whitelist `{"canales", "tipos"}`
- `mail_invitacion` solo al crear, nunca en edición ni si ya existe
- Eliminar whitelist no toca `users` (no se pierde la cuenta, se revoca acceso futuro)
