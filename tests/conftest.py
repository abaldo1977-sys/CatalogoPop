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
