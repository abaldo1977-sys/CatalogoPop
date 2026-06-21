import unittest
from pathlib import Path

import importar_stock_inicial


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=()):
        self.conn.queries.append((sql, params))
        sql_upper = " ".join(sql.upper().split())
        self.rowcount = 0

        if sql_upper.startswith("INSERT INTO PRODUCTOS_POP"):
            codigo = params[1]
            self.description = True
            producto = self.conn.productos.get(codigo)
            if producto is None:
                producto = {"id": f"prod-{codigo}", "codigo_externo": codigo}
                self.conn.productos[codigo] = producto
            self.conn.current_result = [producto]
            return

        if "FROM STOCK_ACTUAL" in sql_upper:
            producto_id = params[2]
            self.description = True
            stock = self.conn.stock.get(producto_id)
            self.conn.current_result = [dict(stock)] if stock else []
            return

        if sql_upper.startswith("INSERT INTO STOCK_ACTUAL"):
            producto_id = params[2]
            stock_total = params[3]
            self.description = True
            self.conn.stock[producto_id] = {
                "stock_total": stock_total,
                "stock_reservado": 0,
                "stock_disponible": stock_total,
            }
            self.conn.current_result = [dict(self.conn.stock[producto_id])]
            return

        if sql_upper.startswith("UPDATE STOCK_ACTUAL S SET"):
            cliente_id, deposito_id, codigos_presentes = params
            count = 0
            presentes = set(codigos_presentes)
            for codigo, producto in self.conn.productos.items():
                if codigo in presentes:
                    continue
                stock = self.conn.stock.get(producto["id"])
                if not stock or stock["stock_total"] == stock["stock_reservado"]:
                    continue
                stock["stock_total"] = stock["stock_reservado"]
                stock["stock_disponible"] = 0
                count += 1
            self.rowcount = count
            self.description = None
            self.conn.current_result = []
            return

        if sql_upper.startswith("UPDATE STOCK_ACTUAL"):
            stock_total = params[0]
            producto_id = params[3]
            stock = self.conn.stock[producto_id]
            stock["stock_total"] = stock_total
            stock["stock_disponible"] = stock_total - stock["stock_reservado"]
            self.rowcount = 1
            self.description = True
            self.conn.current_result = [dict(stock)]
            return

        self.description = None
        self.conn.current_result = []

    def fetchall(self):
        return self.conn.current_result


class FakeTransaction:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        self.conn.transactions += 1
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.conn.rollbacks += 1
        else:
            self.conn.commits += 1
        return False


class FakeConnection:
    def __init__(self):
        self.productos = {}
        self.stock = {}
        self.queries = []
        self.current_result = []
        self.transactions = 0
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def transaction(self):
        return FakeTransaction(self)


class ImportarStockInicialTests(unittest.TestCase):
    def test_normaliza_item_slim_a_producto_y_stock(self):
        item = {
            "id": 3135,
            "c": " PLU0460 ",
            "d": "ISLA PLUSBELLE",
            "s": 10,
            "a": 8,
            "m": "PLUSBELLE",
            "t": "POP PESADO",
            "k": "SIN CANAL",
            "u": "Unidades",
            "n": "2026-04-20T09:30:00",
            "f": "http://sys.sulg.com.ar/foto.png",
            "e": "png",
        }

        normalizado = importar_stock_inicial.normalizar_item_stock(item)

        self.assertEqual(normalizado["codigo_externo"], "PLU0460")
        self.assertEqual(normalizado["stock_total"], 10)
        self.assertEqual(normalizado["descripcion"], "ISLA PLUSBELLE")
        self.assertEqual(normalizado["sulg_articulo_id"], 3135)
        self.assertEqual(normalizado["metadata"]["fecha_ingreso"], "2026-04-20T09:30:00")
        self.assertEqual(normalizado["metadata"]["foto_ext"], "png")

    def test_ignora_items_sin_codigo(self):
        items = [
            {"c": "PLU0460", "d": "OK", "s": 10},
            {"c": " ", "d": "Sin codigo", "s": 5},
        ]

        plan = importar_stock_inicial.planificar_importacion(items)

        self.assertEqual(plan["total_items"], 2)
        self.assertEqual(len(plan["items_validos"]), 1)
        self.assertEqual(plan["omitidos"], 1)

    def test_dry_run_no_ejecuta_escrituras(self):
        conn = FakeConnection()
        items = [{"c": "PLU0460", "d": "ISLA", "s": 10}]

        resumen = importar_stock_inicial.importar_items_stock(
            items,
            cliente_id=2,
            deposito_id=1,
            dry_run=True,
            conn=conn,
        )

        self.assertTrue(resumen["dry_run"])
        self.assertEqual(conn.queries, [])

    def test_apply_crea_producto_y_stock_actual(self):
        conn = FakeConnection()
        items = [{"c": "PLU0460", "d": "ISLA", "s": 10}]

        resumen = importar_stock_inicial.importar_items_stock(
            items,
            cliente_id=2,
            deposito_id=1,
            dry_run=False,
            conn=conn,
        )

        self.assertEqual(resumen["productos_procesados"], 1)
        self.assertEqual(resumen["stock_creados"], 1)
        self.assertEqual(conn.stock["prod-PLU0460"]["stock_total"], 10)
        self.assertEqual(conn.stock["prod-PLU0460"]["stock_reservado"], 0)

    def test_apply_actualiza_stock_total_sin_pisar_reservado(self):
        conn = FakeConnection()
        conn.productos["PLU0460"] = {"id": "prod-PLU0460", "codigo_externo": "PLU0460"}
        conn.stock["prod-PLU0460"] = {
            "stock_total": 10,
            "stock_reservado": 3,
            "stock_disponible": 7,
        }

        resumen = importar_stock_inicial.importar_items_stock(
            [{"c": "PLU0460", "d": "ISLA", "s": 12}],
            cliente_id=2,
            deposito_id=1,
            dry_run=False,
            conn=conn,
        )

        self.assertEqual(resumen["stock_actualizados"], 1)
        self.assertEqual(conn.stock["prod-PLU0460"]["stock_total"], 12)
        self.assertEqual(conn.stock["prod-PLU0460"]["stock_reservado"], 3)
        self.assertEqual(conn.stock["prod-PLU0460"]["stock_disponible"], 9)

    def test_apply_deja_sin_disponible_codigos_ausentes_del_snapshot(self):
        conn = FakeConnection()
        conn.productos["PLU0460"] = {"id": "prod-PLU0460", "codigo_externo": "PLU0460"}
        conn.productos["ZOR0312"] = {"id": "prod-ZOR0312", "codigo_externo": "ZOR0312"}
        conn.stock["prod-PLU0460"] = {
            "stock_total": 10,
            "stock_reservado": 0,
            "stock_disponible": 10,
        }
        conn.stock["prod-ZOR0312"] = {
            "stock_total": 1153,
            "stock_reservado": 0,
            "stock_disponible": 1153,
        }

        resumen = importar_stock_inicial.importar_items_stock(
            [{"c": "PLU0460", "d": "ISLA", "s": 9}],
            cliente_id=2,
            deposito_id=1,
            dry_run=False,
            conn=conn,
        )

        self.assertEqual(resumen["stock_sin_disponible_por_baja"], 1)
        self.assertEqual(conn.stock["prod-ZOR0312"]["stock_total"], 0)
        self.assertEqual(conn.stock["prod-ZOR0312"]["stock_disponible"], 0)

    def test_apply_bloquea_si_stock_nuevo_es_menor_al_reservado(self):
        conn = FakeConnection()
        conn.productos["PLU0460"] = {"id": "prod-PLU0460", "codigo_externo": "PLU0460"}
        conn.stock["prod-PLU0460"] = {
            "stock_total": 10,
            "stock_reservado": 8,
            "stock_disponible": 2,
        }

        with self.assertRaisesRegex(ValueError, "stock_import_menor_a_reservado"):
            importar_stock_inicial.importar_items_stock(
                [{"c": "PLU0460", "d": "ISLA", "s": 5}],
                cliente_id=2,
                deposito_id=1,
                dry_run=False,
                conn=conn,
            )

        self.assertEqual(conn.rollbacks, 1)

    def test_leer_stock_json_acepta_lista_o_wrapper_items(self):
        path = Path("tests/fixtures/stock_wrapper.json")

        items = importar_stock_inicial.leer_stock_json(path)

        self.assertEqual(items, [{"c": "PLU0460", "s": 10}])


if __name__ == "__main__":
    unittest.main()
