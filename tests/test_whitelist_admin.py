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
        sql = mock_q.call_args_list[0][0][0]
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
