import importlib
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class HTTPExceptionStub(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class FastAPIStub:
    def __init__(self, *args, **kwargs):
        pass

    def add_middleware(self, *args, **kwargs):
        pass

    def middleware(self, *args, **kwargs):
        return lambda fn: fn

    def get(self, *args, **kwargs):
        return lambda fn: fn

    def post(self, *args, **kwargs):
        return lambda fn: fn

    def put(self, *args, **kwargs):
        return lambda fn: fn


class FakeTransaction:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc, tb):
        return False


def install_dependency_stubs():
    dotenv_stub = types.ModuleType("dotenv")
    dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules.setdefault("dotenv", dotenv_stub)

    fastapi_stub = types.ModuleType("fastapi")
    fastapi_stub.FastAPI = FastAPIStub
    fastapi_stub.Form = lambda default="": default
    fastapi_stub.Header = lambda default="": default
    fastapi_stub.HTTPException = HTTPExceptionStub
    fastapi_stub.Request = object
    sys.modules.setdefault("fastapi", fastapi_stub)

    cors_stub = types.ModuleType("fastapi.middleware.cors")
    cors_stub.CORSMiddleware = object
    sys.modules.setdefault("fastapi.middleware", types.ModuleType("fastapi.middleware"))
    sys.modules.setdefault("fastapi.middleware.cors", cors_stub)

    responses_stub = types.ModuleType("fastapi.responses")
    responses_stub.HTMLResponse = str
    responses_stub.StreamingResponse = lambda content, media_type=None, headers=None: {
        "content": content,
        "media_type": media_type,
        "headers": headers or {},
    }
    sys.modules.setdefault("fastapi.responses", responses_stub)

    auth_stub = types.ModuleType("auth")
    auth_stub.db_query = lambda *args, **kwargs: []
    auth_stub.db_query_one = lambda *args, **kwargs: None
    auth_stub.extraer_jwt_del_header = lambda *args, **kwargs: None
    auth_stub.buscar_usuario_por_mail = lambda *args, **kwargs: None
    sys.modules.setdefault("auth", auth_stub)


install_dependency_stubs()
backend = importlib.import_module("backend")
# Usar la misma clase que backend emplea para lanzar excepciones,
# así assertRaises puede atraparlas correctamente.
HTTPExceptionStub = backend.HTTPException


class CrearPedidoEndpointTests(unittest.TestCase):
    def _pedido_valido(self, editado_de=""):
        return backend.Pedido(
            cliente="PDV Test",
            deposito_id=1,
            direccion="Calle 123",
            contacto_nombre="Contacto",
            contacto_tel="1122334455",
            dias_entrega="Lunes",
            franja_desde="09:00",
            franja_hasta="12:00",
            editado_de=editado_de,
            items=[
                backend.ItemPedido(
                    c="MAT001",
                    d="Material POP test",
                    m="Dreamco",
                    t="Exhibidor",
                    qty=2,
                )
            ],
        )

    def test_pedido_model_acepta_deposito_id(self):
        pedido = self._pedido_valido()
        self.assertEqual(pedido.deposito_id, 1)

        pedido = backend.Pedido(
            cliente="PDV Test",
            deposito_id=2,
            direccion="Calle 123",
            contacto_nombre="Contacto",
            contacto_tel="1122334455",
            dias_entrega="Lunes",
            franja_desde="09:00",
            franja_hasta="12:00",
            items=[
                backend.ItemPedido(
                    c="MAT001",
                    d="Material POP test",
                    m="Dreamco",
                    t="Exhibidor",
                    qty=2,
                )
            ],
        )
        self.assertEqual(pedido.deposito_id, 2)

    def test_crear_pedido_reserva_numero_con_pedido_counters(self):
        queries = []

        def fake_db_query_one(sql, params=()):
            queries.append((sql, params))
            if "INSERT INTO pedido_counters" in sql:
                return {"ultimo": 42}
            return {}

        pedido = self._pedido_valido()

        with patch.object(backend.pedidos_db.auth, "db_query_one", side_effect=fake_db_query_one), \
                patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": True,
                }), \
                patch.object(backend, "_validar_deposito_pedido", return_value={
                    "id": 1,
                    "codigo": "BUENOS_AIRES",
                    "nombre": "Buenos Aires",
                }), \
                patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()), \
                patch.object(backend.stock_reservas, "reservar_pedido", return_value={"ok": True}), \
                patch.object(backend, "enviar_mail", return_value=None), \
                patch("builtins.open", return_value=io.StringIO()):
            response = backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(response["status"], "ok")
        hoy = backend.datetime.now().strftime("%Y%m%d")
        self.assertEqual(response["numero_pedido"], f"{hoy}-042")
        self.assertTrue(any("INSERT INTO pedido_counters" in sql for sql, _ in queries))
        self.assertTrue(any("ON CONFLICT (fecha)" in sql for sql, _ in queries))
        self.assertTrue(any(params == (hoy,) for _, params in queries))

    def test_obtener_pedido_no_entrega_edicion_si_estado_no_es_pendiente(self):
        for estado in ("aprobado", "rechazado", "editado"):
            with self.subTest(estado=estado), \
                    patch.object(backend, "_validar_workflow_token", return_value=(True, "")), \
                    patch.object(backend, "cargar_pedido_backup", return_value=(
                        None,
                        {
                            "pedido_id": "pedido_123",
                            "numero_pedido": "20260425-001",
                            "cliente": "PDV Test",
                            "estado": estado,
                        },
                    )):
                with self.assertRaises(HTTPExceptionStub) as ctx:
                    backend.obtener_pedido("pedido_123", token="ok")

            self.assertEqual(ctx.exception.status_code, 409)
            self.assertIn("no se puede editar", ctx.exception.detail.lower())

    def test_crear_pedido_editado_rechaza_original_no_pendiente_sin_crear_nuevo(self):
        pedido = self._pedido_valido(editado_de="20260425-001")

        with patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": True,
                }), \
                patch.object(backend.pedidos_db, "buscar_por_numero", return_value={
                    "pedido_id": "pedido_original",
                    "numero_pedido": "20260425-001",
                    "estado": "aprobado",
                }), \
                patch.object(backend.pedidos_db, "guardar_pedido") as guardar_pedido, \
                patch.object(backend, "generar_numero_pedido") as generar_numero:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("no se puede editar", ctx.exception.detail.lower())
        guardar_pedido.assert_not_called()
        generar_numero.assert_not_called()

    def test_crear_pedido_editado_rechaza_original_inexistente(self):
        pedido = self._pedido_valido(editado_de="20260425-999")

        with patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": True,
                }), \
                patch.object(backend.pedidos_db, "buscar_por_numero", return_value=None), \
                patch.object(backend.pedidos_db, "guardar_pedido") as guardar_pedido, \
                patch.object(backend, "generar_numero_pedido") as generar_numero:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertIn("pedido original", ctx.exception.detail.lower())
        guardar_pedido.assert_not_called()
        generar_numero.assert_not_called()

    def test_aprobar_pedido_no_procesa_original_ya_editado(self):
        data = {
            "pedido_id": "pedido_original",
            "numero_pedido": "20260425-001",
            "cliente": "PDV Test",
            "estado": "editado",
            "items": [],
        }

        with patch.object(backend, "_validar_workflow_token", return_value=(True, "")), \
                patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_original.json"), data)), \
                patch.object(backend, "actualizar_estado_backup") as actualizar_estado, \
                patch.object(backend, "enviar_mail_estado") as enviar_mail_estado, \
                patch("builtins.open", return_value=io.StringIO()):
            html = backend.aprobar_pedido("pedido_original", token="ok")

        actualizar_estado.assert_not_called()
        enviar_mail_estado.assert_not_called()
        self.assertIn("no se puede aprobar", str(html).lower())

    def test_rechazar_pedido_no_muestra_form_si_original_ya_editado(self):
        data = {
            "pedido_id": "pedido_original",
            "numero_pedido": "20260425-001",
            "cliente": "PDV Test",
            "estado": "editado",
            "items": [],
        }

        with patch.object(backend, "_validar_workflow_token", return_value=(True, "")), \
                patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_original.json"), data)):
            html = backend.rechazar_pedido_form("pedido_original", token="ok")

        self.assertIn("no se puede rechazar", str(html).lower())
        self.assertNotIn("<form", str(html).lower())

    def test_listar_pedidos_exige_admin(self):
        with patch.object(backend, "requerir_admin_o_operador", side_effect=HTTPExceptionStub(403, "admin requerido")), \
                patch.object(backend.pedidos_db, "listar") as listar:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.listar_pedidos(authorization="Bearer user")

        self.assertEqual(ctx.exception.status_code, 403)
        listar.assert_not_called()

    def test_listar_pedidos_filtra_estado_y_normaliza_paginacion(self):
        rows = [{
            "pedido_id": "pedido_1",
            "numero_pedido": "20260425-001",
            "cliente": "PDV Test",
            "estado": "pendiente",
            "items": [{"c": "ARI137", "qty": 2}],
        }]

        with patch.object(backend, "requerir_admin_o_operador", return_value={"admin": True, "depositos_operador": []}), \
                patch.object(backend.pedidos_db, "listar", return_value=rows) as listar:
            response = backend.listar_pedidos(
                authorization="Bearer admin",
                limit=5000,
                offset=-10,
                estado=" pendiente ",
            )

        listar.assert_called_once_with(
            limit=1000,
            offset=0,
            estado="pendiente",
            solicitante_mail=None,
            deposito_id=None,
            deposito_ids=None,
        )
        self.assertEqual(response["count"], 1)
        self.assertEqual(response["limit"], 1000)
        self.assertEqual(response["offset"], 0)
        self.assertEqual(response["resumen"]["total_pedidos"], 1)
        self.assertEqual(response["resumen"]["por_estado"]["pendiente"], 1)
        self.assertEqual(response["resumen"]["acciones"]["pendientes_aprobacion"], 1)
        self.assertEqual(response["items"][0]["numero_pedido"], "20260425-001")
        self.assertEqual(response["items"][0]["estado"], "pendiente")

    def test_resumen_operativo_pedidos_cuenta_acciones_y_depositos(self):
        pedidos = [
            {
                "pedido_id": "pedido_1",
                "numero_pedido": "20260425-001",
                "estado": "aprobado",
                "reserva_estado": "reservado",
                "deposito_id": 2,
                "deposito_codigo": "CORDOBA",
                "items": [{"c": "ARI137", "qty": 3}],
            },
            {
                "pedido_id": "pedido_2",
                "numero_pedido": "20260425-002",
                "estado": "pendiente",
                "reserva_estado": "reservado",
                "deposito_id": 1,
                "deposito_codigo": "BUENOS_AIRES",
                "items": [{"c": "PLU0460", "qty": 2}],
            },
        ]

        resumen = backend._resumen_operativo_pedidos(pedidos)

        self.assertEqual(resumen["total_pedidos"], 2)
        self.assertEqual(resumen["total_unidades"], 5)
        self.assertEqual(resumen["por_estado"]["aprobado"], 1)
        self.assertEqual(resumen["por_estado"]["pendiente"], 1)
        self.assertEqual(resumen["acciones"]["aprobados_para_despachar"], 1)
        self.assertEqual(resumen["acciones"]["pendientes_aprobacion"], 1)
        self.assertEqual(resumen["acciones"]["reservas_vigentes"], 2)
        self.assertEqual(resumen["por_deposito"][0]["deposito"], "CORDOBA")
        self.assertEqual(resumen["por_deposito"][0]["para_despachar"], 1)

    def test_listar_pedidos_filtra_deposito(self):
        with patch.object(backend, "requerir_admin_o_operador", return_value={"admin": True, "depositos_operador": []}), \
                patch.object(backend.pedidos_db, "listar", return_value=[]) as listar:
            response = backend.listar_pedidos(
                authorization="Bearer admin",
                deposito_id=2,
            )

        listar.assert_called_once_with(
            limit=200,
            offset=0,
            estado=None,
            solicitante_mail=None,
            deposito_id=2,
            deposito_ids=None,
        )
        self.assertEqual(response["count"], 0)

    def test_crear_pedido_rechaza_deposito_inactivo_sin_guardar(self):
        pedido = self._pedido_valido()
        pedido.deposito_id = 99

        with patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": False,
                }), \
                patch.object(backend.stock_db, "listar_depositos", return_value=[
                    {"id": 1, "codigo": "BUENOS_AIRES", "nombre": "Buenos Aires", "activo": True}
                ]), \
                patch.object(backend.pedidos_db, "guardar_pedido") as guardar_pedido:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("inexistente o inactivo", ctx.exception.detail)
        guardar_pedido.assert_not_called()

    def test_crear_pedido_rechaza_si_reserva_falla_por_stock(self):
        pedido = self._pedido_valido()
        pedido.deposito_id = 1

        with patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": False,
                }), \
                patch.object(backend, "_validar_deposito_pedido", return_value={
                    "id": 1,
                    "codigo": "BUENOS_AIRES",
                    "nombre": "Buenos Aires",
                }), \
                patch.object(backend, "generar_numero_pedido", return_value="20260426-001"), \
                patch.object(backend.pedidos_db, "guardar_pedido") as guardar_pedido, \
                patch.object(backend.stock_reservas, "reservar_pedido", side_effect=ValueError("stock_insuficiente")), \
                patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()):
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("stock_insuficiente", ctx.exception.detail)
        guardar_pedido.assert_called_once()

    def test_rechazar_pedido_libera_reserva_si_estaba_reservado(self):
        data = {
            "pedido_id": "pedido_1",
            "numero_pedido": "20260426-001",
            "cliente": "PDV Test",
            "estado": "pendiente",
            "reserva_estado": "reservado",
            "deposito_id": 1,
            "cliente_id": 2,
            "solicitante_mail": "tester@dreamco.com.ar",
            "items": [{"c": "MAT001", "qty": 2}],
        }
        with patch.object(backend, "_validar_workflow_token", return_value=(True, "")), \
                patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "liberar_reserva_si_corresponde") as liberar, \
                patch.object(backend, "actualizar_estado_backup") as actualizar, \
                patch.object(backend, "enviar_mail_estado"), \
                patch("builtins.open", return_value=io.StringIO()):
            backend.rechazar_pedido_post("pedido_1", motivo="Sin necesidad", token="ok")

        liberar.assert_called_once()
        actualizar.assert_called_once()

    def test_crear_pedido_editado_libera_reserva_del_original(self):
        pedido = self._pedido_valido(editado_de="20260425-001")

        original = {
            "pedido_id": "pedido_original",
            "numero_pedido": "20260425-001",
            "cliente": "PDV Test",
            "estado": "pendiente",
            "reserva_estado": "reservado",
            "deposito_id": 1,
            "cliente_id": 2,
            "solicitante_mail": "tester@dreamco.com.ar",
            "items": [{"c": "MAT001", "qty": 2}],
        }

        with patch.object(backend, "requerir_usuario_jwt", return_value={
                    "mail": "tester@dreamco.com.ar",
                    "nombre": "Tester",
                    "telefono": "1122334455",
                    "admin": True,
                }), \
                patch.object(backend.pedidos_db, "buscar_por_numero", return_value=original), \
                patch.object(backend, "_validar_deposito_pedido", return_value={
                    "id": 1,
                    "codigo": "BUENOS_AIRES",
                    "nombre": "Buenos Aires",
                }), \
                patch.object(backend, "generar_numero_pedido", return_value="20260426-002"), \
                patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()), \
                patch.object(backend.stock_reservas, "reservar_pedido", return_value={"ok": True}), \
                patch.object(backend, "liberar_reserva_si_corresponde") as liberar, \
                patch.object(backend, "enviar_mail", return_value=None), \
                patch("builtins.open", return_value=io.StringIO()):
            response = backend.crear_pedido(pedido, authorization="Bearer test")

        self.assertEqual(response["status"], "ok")
        liberar.assert_called_once()
        args, kwargs = liberar.call_args
        self.assertEqual(args[0]["pedido_id"], "pedido_original")
        self.assertIn("Reemplazado por", kwargs["motivo"])


    def test_listar_depositos_publico_devuelve_solo_activos(self):
        depositos_db = [
            {"id": 1, "codigo": "BUENOS_AIRES", "nombre": "Buenos Aires", "activo": True},
            {"id": 2, "codigo": "CORDOBA", "nombre": "Cordoba", "activo": True},
        ]
        with patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "user@d.com"}) as auth_jwt, \
                patch.object(backend.stock_db, "listar_depositos", return_value=depositos_db) as listar:
            response = backend.listar_depositos_publico(authorization="Bearer u")

        auth_jwt.assert_called_once_with("Bearer u")
        listar.assert_called_once_with(cliente_id=2, solo_activos=True)
        self.assertEqual(response["count"], 2)
        self.assertEqual(
            response["items"],
            [
                {"id": 1, "codigo": "BUENOS_AIRES", "nombre": "Buenos Aires"},
                {"id": 2, "codigo": "CORDOBA", "nombre": "Cordoba"},
            ],
        )

    def test_listar_depositos_publico_exige_sesion(self):
        with patch.object(backend, "requerir_usuario_jwt", side_effect=HTTPExceptionStub(401, "Sesion")):
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.listar_depositos_publico(authorization="")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_catalogo_stock_devuelve_shape_slim_y_filtra_por_deposito(self):
        rows = [
            {
                "producto_id": "11111111-1111-1111-1111-111111111111",
                "deposito_id": 1,
                "sulg_articulo_id": 137,
                "codigo_externo": "ARI137",
                "descripcion": "Display Ariel",
                "marca": "ARIEL",
                "tipo": "Exhibidor",
                "rubro": "Limpieza",
                "unidad": "Unidades",
                "foto_url": "https://x/137.jpg",
                "foto_ext": "jpg",
                "medidas": "30x40",
                "canal": "ALIADOS",
                "stock_total": 100,
                "stock_disponible": 80,
                "fecha_ingreso": "2026-04-28T13:30:12",
                "actualizado_en": None,
            },
            {
                "producto_id": "22222222-2222-2222-2222-222222222222",
                "deposito_id": 1,
                "sulg_articulo_id": None,  # producto interno sin id de SULG -> derivado
                "codigo_externo": "DRM001",
                "descripcion": "Producto Dreamco",
                "marca": "",
                "tipo": "",
                "rubro": "",
                "unidad": "",
                "foto_url": "",
                "foto_ext": ".PNG",
                "medidas": "",
                "canal": "",
                "stock_total": 0,
                "stock_disponible": 0,
                "actualizado_en": None,
            },
        ]
        with patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "u@d.com"}), \
                patch.object(backend, "_validar_deposito_pedido", return_value={"id": 1}), \
                patch.object(backend, "_ultimo_snapshot_sulg_iso", return_value="2026-05-03T17:02:55"), \
                patch.object(backend.stock_db, "listar_stock", return_value=rows) as listar:
            response = backend.catalogo_stock(deposito_id=1, authorization="Bearer u")

        listar.assert_called_once_with(cliente_id=2, deposito_id=1, limit=10000, offset=0)
        self.assertEqual(response["count"], 2)
        self.assertEqual(response["deposito_id"], 1)
        self.assertEqual(response["stock_updated_at"], "2026-05-03T17:02:55")
        ariel = response["items"][0]
        self.assertEqual(ariel["id"], 137)
        self.assertEqual(ariel["c"], "ARI137")
        self.assertEqual(ariel["s"], 100)
        self.assertEqual(ariel["a"], 80)
        self.assertEqual(ariel["m"], "ARIEL")
        self.assertEqual(ariel["e"], "jpg")
        self.assertEqual(ariel["n"], "2026-04-28T13:30:12")
        dreamco = response["items"][1]
        # sulg_articulo_id None -> id derivado del UUID, distinto de cero y estable.
        self.assertNotEqual(dreamco["id"], 0)
        self.assertEqual(dreamco["m"], "Sin marca")
        self.assertEqual(dreamco["t"], "Sin tipo")
        self.assertEqual(dreamco["e"], "png")  # ".PNG" normalizado
        self.assertEqual(dreamco["n"], "")

    def test_catalogo_stock_rechaza_deposito_invalido(self):
        with patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "u@d.com"}), \
                patch.object(backend, "_validar_deposito_pedido", side_effect=HTTPExceptionStub(400, "Deposito 99 inexistente o inactivo.")), \
                patch.object(backend.stock_db, "listar_stock") as listar:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.catalogo_stock(deposito_id=99, authorization="Bearer u")
        self.assertEqual(ctx.exception.status_code, 400)
        listar.assert_not_called()

    def test_catalogo_stock_exige_sesion(self):
        with patch.object(backend, "requerir_usuario_jwt", side_effect=HTTPExceptionStub(401, "Sesion")), \
                patch.object(backend.stock_db, "listar_stock") as listar:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.catalogo_stock(deposito_id=1, authorization="")
        self.assertEqual(ctx.exception.status_code, 401)
        listar.assert_not_called()

    # ============ Fase 6K-C: despachar ============
    def _pedido_aprobado_data(self, deposito_id=1, reserva_estado="reservado", estado="aprobado"):
        return {
            "pedido_id": "pedido_1",
            "numero_pedido": "20260426-001",
            "cliente": "PDV Test",
            "estado": estado,
            "reserva_estado": reserva_estado,
            "deposito_id": deposito_id,
            "cliente_id": 2,
            "solicitante_mail": "tester@dreamco.com.ar",
            "items": [{"c": "MAT001", "qty": 2}],
        }

    def test_despachar_pedido_admin_consume_reserva_y_marca_despachado(self):
        data = self._pedido_aprobado_data()
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "admin@dreamco.com.ar", "admin": True, "depositos_operador": []}), \
                patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido", return_value={"ok": True}) as consumir, \
                patch.object(backend.pedidos_db, "actualizar_reserva_estado") as actualizar_reserva, \
                patch.object(backend.pedidos_db, "marcar_despachado") as marcar, \
                patch.object(backend, "enviar_mail_estado", return_value=None):
            response = backend.despachar_pedido("pedido_1", authorization="Bearer admin")

        consumir.assert_called_once()
        kwargs = consumir.call_args.kwargs
        self.assertEqual(kwargs["deposito_id"], 1)
        self.assertEqual(kwargs["pedido_ref"], "20260426-001")
        actualizar_reserva.assert_called_once()
        self.assertEqual(actualizar_reserva.call_args.args, ("pedido_1", "consumido"))
        marcar.assert_called_once()
        self.assertEqual(response["status"], "despachado")
        self.assertEqual(response["despachado_por"], "admin@dreamco.com.ar")

    def test_despachar_pedido_operador_propio_deposito_ok(self):
        data = self._pedido_aprobado_data(deposito_id=1)
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "op@dreamco.com.ar", "admin": False, "depositos_operador": [1]}), \
                patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido", return_value={"ok": True}), \
                patch.object(backend.pedidos_db, "actualizar_reserva_estado"), \
                patch.object(backend.pedidos_db, "marcar_despachado"), \
                patch.object(backend, "enviar_mail_estado", return_value=None):
            response = backend.despachar_pedido("pedido_1", authorization="Bearer op")
        self.assertEqual(response["status"], "despachado")

    def test_despachar_pedido_operador_otro_deposito_403(self):
        data = self._pedido_aprobado_data(deposito_id=2)
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "op@dreamco.com.ar", "admin": False, "depositos_operador": [1]}), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido") as consumir:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.despachar_pedido("pedido_1", authorization="Bearer op")
        self.assertEqual(ctx.exception.status_code, 403)
        consumir.assert_not_called()

    def test_despachar_pedido_user_normal_403(self):
        data = self._pedido_aprobado_data()
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "user@dreamco.com.ar", "admin": False, "depositos_operador": []}), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido") as consumir:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.despachar_pedido("pedido_1", authorization="Bearer user")
        self.assertEqual(ctx.exception.status_code, 403)
        consumir.assert_not_called()

    def test_despachar_pedido_estado_no_aprobado_400(self):
        data = self._pedido_aprobado_data(estado="pendiente")
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "admin@dreamco.com.ar", "admin": True, "depositos_operador": []}), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido") as consumir:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.despachar_pedido("pedido_1", authorization="Bearer admin")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("aprobados", ctx.exception.detail)
        consumir.assert_not_called()

    def test_despachar_pedido_reserva_no_reservado_400(self):
        data = self._pedido_aprobado_data(reserva_estado="liberado")
        with patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
                patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "admin@dreamco.com.ar", "admin": True, "depositos_operador": []}), \
                patch.object(backend.stock_reservas, "consumir_reserva_pedido") as consumir:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.despachar_pedido("pedido_1", authorization="Bearer admin")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("reserva", ctx.exception.detail.lower())
        consumir.assert_not_called()

    def test_listar_pedidos_operador_filtra_por_sus_depositos(self):
        with patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "op@dreamco.com.ar", "admin": False, "depositos_operador": [1, 3]}), \
                patch.object(backend.pedidos_db, "listar", return_value=[]) as listar:
            backend.listar_pedidos(authorization="Bearer op")
        listar.assert_called_once_with(
            limit=200, offset=0,
            estado=None, solicitante_mail=None,
            deposito_id=None, deposito_ids=[1, 3],
        )

    def test_listar_pedidos_operador_no_puede_filtrar_por_deposito_ajeno(self):
        with patch.object(backend, "requerir_usuario_jwt", return_value={"mail": "op@dreamco.com.ar", "admin": False, "depositos_operador": [1]}), \
                patch.object(backend.pedidos_db, "listar") as listar:
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.listar_pedidos(authorization="Bearer op", deposito_id=2)
        self.assertEqual(ctx.exception.status_code, 403)
        listar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
