import importlib
import io
import sys
import types
import unittest
from unittest.mock import patch

from openpyxl import load_workbook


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
    auth_stub.buscar_usuario = lambda *args, **kwargs: None
    sys.modules.setdefault("auth", auth_stub)


install_dependency_stubs()
backend = importlib.import_module("backend")


class StockAdminEndpointTests(unittest.TestCase):
    def test_listar_depositos_admin_devuelve_items(self):
        rows = [
            {"id": 1, "nombre": "DEPOSITO BUENOS AIRES", "codigo": "BUENOS_AIRES", "activo": True},
            {"id": 2, "nombre": "DEPOSITO CORDOBA", "codigo": "CORDOBA", "activo": True},
        ]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_depositos", return_value=rows) as listar:
            response = backend.admin_listar_depositos(authorization="Bearer test")

        listar.assert_called_once_with(cliente_id=2, solo_activos=True)
        self.assertEqual(response["count"], 2)
        self.assertEqual(response["items"], rows)

    def test_listar_depositos_admin_permite_incluir_inactivos(self):
        rows = [
            {"id": 1, "nombre": "DEPOSITO BUENOS AIRES", "codigo": "BUENOS_AIRES", "activo": True},
            {"id": 3, "nombre": "Deposito Archivado", "codigo": "ARCH", "activo": False},
        ]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_depositos", return_value=rows) as listar:
            response = backend.admin_listar_depositos(authorization="Bearer test", solo_activos=False)

        listar.assert_called_once_with(cliente_id=2, solo_activos=False)
        self.assertEqual(response["count"], 2)
        self.assertFalse(response["items"][1]["activo"])

    def test_crear_deposito_admin(self):
        body = backend.DepositoCreateIn(nombre="Deposito Trade", codigo="trade")
        result = {"id": 2, "nombre": "Deposito Trade", "codigo": "TRADE", "activo": True}

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_depositos, "crear_deposito", return_value=result) as crear:
            response = backend.admin_crear_deposito(body=body, authorization="Bearer test")

        crear.assert_called_once_with(cliente_id=2, nombre="Deposito Trade", codigo="trade")
        self.assertEqual(response["item"], result)

    def test_actualizar_deposito_admin(self):
        body = backend.DepositoUpdateIn(nombre="Deposito Trade", codigo="TRADE", activo=False)
        result = {"id": 2, "nombre": "Deposito Trade", "codigo": "TRADE", "activo": False}

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_depositos, "actualizar_deposito", return_value=result) as actualizar:
            response = backend.admin_actualizar_deposito(
                deposito_id=2,
                body=body,
                authorization="Bearer test",
            )

        actualizar.assert_called_once_with(
            cliente_id=2,
            deposito_id=2,
            nombre="Deposito Trade",
            codigo="TRADE",
            activo=False,
        )
        self.assertEqual(response["item"], result)

    def test_transferir_stock_admin(self):
        body = backend.StockTransferenciaIn(
            codigo_externo="PLU0460",
            deposito_origen_id=1,
            deposito_destino_id=2,
            cantidad=4,
            motivo="Reposicion Trade",
        )
        result = {"ok": True, "transferencia_id": "trans-1"}

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_transferencias, "transferir_stock", return_value=result) as transferir:
            response = backend.admin_transferir_stock(
                body=body,
                request=None,
                authorization="Bearer test",
            )

        kwargs = transferir.call_args.kwargs
        self.assertEqual(kwargs["cliente_id"], 2)
        self.assertEqual(kwargs["producto_codigo"], "PLU0460")
        self.assertEqual(kwargs["deposito_origen_id"], 1)
        self.assertEqual(kwargs["deposito_destino_id"], 2)
        self.assertEqual(kwargs["cantidad"], 4)
        self.assertEqual(kwargs["motivo"], "Reposicion Trade")
        self.assertEqual(kwargs["usuario"], "admin@dreamco.com.ar")
        self.assertEqual(response, result)

    def test_listar_transferencias_admin(self):
        rows = [{
            "id": "trans-1",
            "codigo_externo": "PLU0460",
            "deposito_origen_codigo": "BUENOS_AIRES",
            "deposito_destino_codigo": "CORDOBA",
            "cantidad": 1,
        }]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_transferencias, "listar_transferencias", return_value=rows) as listar:
            response = backend.admin_listar_transferencias_stock(
                authorization="Bearer test",
                limit=20,
                offset=0,
                producto_codigo="PLU0460",
                deposito_origen_id=1,
                deposito_destino_id=2,
            )

        listar.assert_called_once_with(
            cliente_id=2,
            producto_codigo="PLU0460",
            deposito_origen_id=1,
            deposito_destino_id=2,
            limit=20,
            offset=0,
        )
        self.assertEqual(response["count"], 1)
        self.assertEqual(response["items"], rows)

    def test_listar_stock_admin_requiere_admin_y_devuelve_items(self):
        rows = [
            {
                "codigo_externo": "PLU0460",
                "stock_total": 10,
                "stock_reservado": 2,
                "stock_disponible": 8,
            }
        ]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_stock", return_value=rows) as listar_stock:
            response = backend.admin_listar_stock(
                authorization="Bearer test",
                limit=50,
                offset=0,
                q="plu",
                marca="PLUSBELLE",
                tipo="POP PESADO",
                canal="SIN CANAL",
                solo_disponible=True,
                deposito_id=2,
                vista="deposito",
            )

        listar_stock.assert_called_once()
        self.assertEqual(listar_stock.call_args.kwargs["deposito_id"], 2)
        self.assertFalse(listar_stock.call_args.kwargs["consolidado"])
        self.assertEqual(response["count"], 1)
        self.assertEqual(response["items"], rows)
        self.assertEqual(response["limit"], 50)

    def test_listar_stock_admin_consolidado(self):
        rows = [{"codigo_externo": "PLU0460", "stock_total": 15, "depositos_count": 2}]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_stock", return_value=rows) as listar_stock:
            response = backend.admin_listar_stock(
                authorization="Bearer test",
                limit=50,
                offset=0,
                deposito_id=0,
                vista="consolidado",
            )

        kwargs = listar_stock.call_args.kwargs
        self.assertIsNone(kwargs["deposito_id"])
        self.assertTrue(kwargs["consolidado"])
        self.assertEqual(response["vista"], "consolidado")
        self.assertEqual(response["items"], rows)

    def test_exportar_stock_admin_xlsx_respeta_filtros(self):
        rows = [{
            "codigo_externo": "PLU0460",
            "descripcion": "Isla Plusbelle",
            "marca": "PLUSBELLE",
            "tipo": "POP PESADO",
            "categoria": "POP",
            "rubro": "ESENCIA",
            "subrubro": "EXHIBIDOR",
            "medidas": "120 x 175 x 100",
            "canal": "SIN CANAL",
            "unidad": "Unidades",
            "deposito_nombre": "Deposito principal POP",
            "stock_total": 10,
            "stock_reservado": 2,
            "stock_disponible": 8,
            "estado_producto": "ACTIVO",
            "origen_codigo": "PROVEEDOR_PEDEVE",
            "sulg_articulo_id": 3135,
            "foto_url": "https://example.com/foto.jpg",
        }]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_stock", return_value=rows) as listar_stock:
            response = backend.admin_exportar_stock_xlsx(
                authorization="Bearer test",
                limit=300,
                offset=0,
                q="plu",
                solo_disponible=True,
                deposito_id=1,
                vista="deposito",
            )

        self.assertTrue(response["headers"]["Content-Disposition"].endswith('.xlsx"'))
        listar_stock.assert_called_once()
        self.assertEqual(listar_stock.call_args.kwargs["q"], "plu")
        self.assertTrue(listar_stock.call_args.kwargs["solo_disponible"])
        data = response["content"].read()
        wb = load_workbook(io.BytesIO(data), read_only=True)
        ws = wb["Inventario WMS"]
        self.assertEqual(ws.cell(row=1, column=1).value, "Codigo")
        self.assertEqual(ws.cell(row=2, column=1).value, "PLU0460")
        self.assertEqual(ws.cell(row=2, column=14).value, 8)

    def test_exportar_pedidos_xlsx_respeta_filtros_y_agrega_items(self):
        rows = [{
            "pedido_id": "20260426_1010_PDV",
            "numero_pedido": "20260426-042",
            "cliente": "PDV Test",
            "solicitante_mail": "tester@dreamco.com.ar",
            "estado": "pendiente",
            "total_items": 1,
            "total_unidades": 2,
            "creado_en": None,
            "items": [{"c": "PLU0460", "d": "Isla", "m": "PLUSBELLE", "t": "POP", "qty": 2}],
        }]

        with patch.object(backend, "requerir_admin_o_operador", return_value={"mail": "admin@dreamco.com.ar", "admin": True}), \
                patch.object(backend.pedidos_db, "listar", return_value=rows) as listar:
            response = backend.exportar_pedidos_xlsx(
                authorization="Bearer test",
                limit=200,
                offset=0,
                estado="pendiente",
                solicitante=None,
            )

        listar.assert_called_once()
        self.assertEqual(listar.call_args.kwargs["estado"], "pendiente")
        data = response["content"].read()
        wb = load_workbook(io.BytesIO(data), read_only=True)
        self.assertIn("Solicitudes", wb.sheetnames)
        self.assertIn("Items", wb.sheetnames)
        self.assertEqual(wb["Solicitudes"].cell(row=2, column=2).value, "20260426-042")
        self.assertEqual(wb["Items"].cell(row=2, column=3).value, "PLU0460")

    def test_listar_stock_admin_rechaza_no_admin(self):
        with patch.object(backend, "requerir_admin", side_effect=HTTPExceptionStub(403, "admin")):
            with self.assertRaises(HTTPExceptionStub) as ctx:
                backend.admin_listar_stock(authorization="Bearer user")

        self.assertEqual(ctx.exception.status_code, 403)

    def test_listar_movimientos_stock_admin_por_codigo(self):
        rows = [{"id": "mov-1", "codigo_externo": "PLU0460", "tipo_movimiento": "RESERVA"}]

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_movimientos_producto", return_value=rows) as listar_movs:
            response = backend.admin_listar_movimientos_stock(
                codigo_externo="PLU0460",
                authorization="Bearer test",
                limit=20,
                offset=0,
                deposito_id=2,
                vista="deposito",
            )

        listar_movs.assert_called_once()
        self.assertEqual(listar_movs.call_args.kwargs["deposito_id"], 2)
        self.assertEqual(response["count"], 1)
        self.assertEqual(response["items"], rows)
        self.assertEqual(response["codigo_externo"], "PLU0460")

    def test_crear_movimiento_stock_admin_permite_entrada(self):
        body = backend.StockMovimientoIn(
            tipo_movimiento="ENTRADA",
            cantidad=10,
            motivo="Ingreso proveedor",
        )
        result = {
            "ok": True,
            "codigo_externo": "PLU0460",
            "stock_total": 20,
            "stock_reservado": 0,
            "stock_disponible": 20,
        }

        with patch.object(backend, "requerir_admin", return_value={
                    "id": "user-1",
                    "mail": "admin@dreamco.com.ar",
                    "admin": True,
                }), \
                patch.object(backend.stock_db, "listar_depositos",
                             return_value=[{"id": 2, "activo": True}]), \
                patch.object(backend.stock_movimientos, "registrar_movimiento_stock", return_value=result) as registrar:
            response = backend.admin_crear_movimiento_stock(
                codigo_externo="PLU0460",
                body=body,
                authorization="Bearer test",
                request=None,
                deposito_id=2,
            )

        registrar.assert_called_once()
        kwargs = registrar.call_args.kwargs
        self.assertEqual(kwargs["deposito_id"], 2)
        self.assertEqual(kwargs["tipo_movimiento"], "ENTRADA")
        self.assertEqual(kwargs["cantidad"], 10)
        self.assertEqual(kwargs["motivo"], "Ingreso proveedor")
        self.assertEqual(kwargs["usuario"], "admin@dreamco.com.ar")
        self.assertEqual(kwargs["producto_codigo"], "PLU0460")
        self.assertEqual(response, result)

    def test_crear_movimiento_stock_admin_bloquea_salida(self):
        body = backend.StockMovimientoIn(
            tipo_movimiento="SALIDA",
            cantidad=1,
            motivo="Despacho no habilitado",
        )

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}):
            with self.assertRaises(Exception) as ctx:
                backend.admin_crear_movimiento_stock(
                    codigo_externo="PLU0460",
                    body=body,
                    authorization="Bearer test",
                    request=None,
                )

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("tipo_movimiento", ctx.exception.detail)

    def test_crear_movimiento_stock_admin_exige_motivo(self):
        body = backend.StockMovimientoIn(
            tipo_movimiento="AJUSTE_POSITIVO",
            cantidad=1,
            motivo=" ",
        )

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}):
            with self.assertRaises(Exception) as ctx:
                backend.admin_crear_movimiento_stock(
                    codigo_externo="PLU0460",
                    body=body,
                    authorization="Bearer test",
                    request=None,
                )

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("motivo", ctx.exception.detail.lower())

    def test_crear_producto_pop_admin_con_stock_inicial(self):
        body = backend.ProductoPopCreateIn(
            codigo_externo="NEW001",
            sku_interno="SKU-001",
            sulg_articulo_id=12345,
            descripcion="Producto nuevo",
            marca="Marca",
            tipo="POP LIVIANO",
            categoria="Categoria POP",
            rubro="Rubro POP",
            subrubro="Subrubro POP",
            medidas="10 x 20 cm",
            canal="ALIADOS",
            unidad="Unidades",
            activo=True,
            estado_producto="BORRADOR",
            origen_codigo="PROVEEDOR_PEDEVE",
            foto_url="https://example.com/foto.jpg",
            foto_ext="jpg",
            stock_inicial=5,
            motivo="Alta proveedor",
        )
        result = {
            "ok": True,
            "producto": {"codigo_externo": "NEW001"},
            "movimiento": {"tipo_movimiento": "ENTRADA"},
        }

        with patch.object(backend, "requerir_admin", return_value={
                    "id": "user-1",
                    "mail": "admin@dreamco.com.ar",
                    "admin": True,
                }), \
                patch.object(backend.stock_db, "listar_depositos",
                             return_value=[{"id": 1, "activo": True}]), \
                patch.object(backend.stock_productos, "crear_producto_pop", return_value=result) as crear:
            response = backend.admin_crear_producto_pop(
                body=body,
                authorization="Bearer test",
                request=None,
            )

        crear.assert_called_once()
        kwargs = crear.call_args.kwargs
        self.assertEqual(kwargs["codigo_externo"], "NEW001")
        self.assertEqual(kwargs["sku_interno"], "SKU-001")
        self.assertEqual(kwargs["sulg_articulo_id"], 12345)
        self.assertEqual(kwargs["stock_inicial"], 5)
        self.assertEqual(kwargs["estado_producto"], "BORRADOR")
        self.assertEqual(kwargs["origen_codigo"], "PROVEEDOR_PEDEVE")
        self.assertEqual(kwargs["categoria"], "Categoria POP")
        self.assertEqual(kwargs["rubro"], "Rubro POP")
        self.assertEqual(kwargs["subrubro"], "Subrubro POP")
        self.assertEqual(kwargs["medidas"], "10 x 20 cm")
        self.assertEqual(kwargs["foto_url"], "https://example.com/foto.jpg")
        self.assertEqual(kwargs["foto_ext"], "jpg")
        self.assertEqual(kwargs["motivo"], "Alta proveedor")
        self.assertEqual(kwargs["usuario"], "admin@dreamco.com.ar")
        self.assertEqual(response, result)

    def test_crear_producto_pop_admin_reporta_duplicado(self):
        body = backend.ProductoPopCreateIn(
            codigo_externo="NEW001",
            descripcion="Producto nuevo",
            motivo="Alta proveedor",
        )

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_db, "listar_depositos",
                             return_value=[{"id": 1, "activo": True}]), \
                patch.object(backend.stock_productos, "crear_producto_pop",
                             side_effect=ValueError("codigo_externo_duplicado")):
            with self.assertRaises(Exception) as ctx:
                backend.admin_crear_producto_pop(
                    body=body,
                    authorization="Bearer test",
                    request=None,
                )

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("duplicado", ctx.exception.detail)

    def test_actualizar_producto_pop_admin_no_toca_stock(self):
        body = backend.ProductoPopUpdateIn(
            descripcion="Producto editado",
            sku_interno="SKU-EDIT",
            sulg_articulo_id=None,
            marca="Marca",
            tipo="POP PESADO",
            categoria="Categoria editada",
            rubro="Rubro editado",
            subrubro="Subrubro editado",
            medidas="30 x 40 cm",
            canal="SIN CANAL",
            unidad="Unidades",
            activo=False,
            estado_producto="INACTIVO",
            origen_codigo="INTERNO_DREAMCO",
            foto_url="",
            foto_ext="",
            motivo="Correccion ficha",
        )
        result = {
            "ok": True,
            "producto": {"codigo_externo": "NEW001", "activo": False},
        }

        with patch.object(backend, "requerir_admin", return_value={
                    "id": "user-1",
                    "mail": "admin@dreamco.com.ar",
                    "admin": True,
                }), \
                patch.object(backend.stock_productos, "actualizar_producto_pop", return_value=result) as actualizar, \
                patch.object(backend.stock_movimientos, "registrar_movimiento_stock") as registrar:
            response = backend.admin_actualizar_producto_pop(
                codigo_externo="NEW001",
                body=body,
                authorization="Bearer test",
                request=None,
            )

        actualizar.assert_called_once()
        registrar.assert_not_called()
        kwargs = actualizar.call_args.kwargs
        self.assertEqual(kwargs["codigo_externo"], "NEW001")
        self.assertEqual(kwargs["sku_interno"], "SKU-EDIT")
        self.assertIsNone(kwargs["sulg_articulo_id"])
        self.assertEqual(kwargs["descripcion"], "Producto editado")
        self.assertFalse(kwargs["activo"])
        self.assertEqual(kwargs["estado_producto"], "INACTIVO")
        self.assertEqual(kwargs["origen_codigo"], "INTERNO_DREAMCO")
        self.assertEqual(kwargs["categoria"], "Categoria editada")
        self.assertEqual(kwargs["rubro"], "Rubro editado")
        self.assertEqual(kwargs["subrubro"], "Subrubro editado")
        self.assertEqual(kwargs["medidas"], "30 x 40 cm")
        self.assertEqual(kwargs["motivo"], "Correccion ficha")
        self.assertEqual(response, result)

    def test_productos_opciones_admin_devuelve_listas(self):
        result = {
            "marcas": ["ARIEL"],
            "tipos": ["POP LIVIANO"],
            "categorias": ["Categoria POP"],
            "rubros": ["Rubro POP"],
            "subrubros": ["Subrubro POP"],
            "canales": ["SIN CANAL"],
            "unidades": ["Unidades"],
            "estados": ["BORRADOR", "ACTIVO", "INACTIVO"],
        }

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_productos, "listar_opciones_producto", return_value=result) as opciones:
            response = backend.admin_producto_opciones(authorization="Bearer test")

        opciones.assert_called_once_with(cliente_id=2)
        self.assertEqual(response, result)

    def test_sugerir_codigo_admin_por_marca_tipo(self):
        result = {"codigo_sugerido": "PLU0007", "prefijo": "PLU"}

        with patch.object(backend, "requerir_admin", return_value={"mail": "admin@dreamco.com.ar"}), \
                patch.object(backend.stock_productos, "sugerir_codigo_producto", return_value=result) as sugerir:
            response = backend.admin_sugerir_codigo_producto(
                authorization="Bearer test",
                marca="PLUSBELLE",
                tipo="POP LIVIANO",
                origen_codigo="INTERNO_DREAMCO",
            )

        sugerir.assert_called_once_with(
            cliente_id=2,
            marca="PLUSBELLE",
            tipo="POP LIVIANO",
            origen_codigo="INTERNO_DREAMCO",
        )
        self.assertEqual(response, result)


if __name__ == "__main__":
    unittest.main()
