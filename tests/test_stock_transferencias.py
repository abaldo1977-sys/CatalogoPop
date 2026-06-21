import unittest
from unittest.mock import patch

import stock_transferencias


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=()):
        self.conn.queries.append((sql, params))
        sql_upper = " ".join(sql.upper().split())

        if "FROM PRODUCTOS_POP" in sql_upper:
            self.conn.current_result = [self.conn.producto] if self.conn.producto else []
            return

        if "FROM DEPOSITOS" in sql_upper:
            deposito_id = params[1]
            row = self.conn.depositos.get(deposito_id)
            self.conn.current_result = [row] if row else []
            return

        if "FROM STOCK_ACTUAL" in sql_upper and "FOR UPDATE" in sql_upper:
            deposito_id = params[1]
            stock = self.conn.stock.get(deposito_id)
            self.conn.current_result = [dict(stock)] if stock else []
            return

        if sql_upper.startswith("INSERT INTO STOCK_ACTUAL"):
            deposito_id = params[1]
            self.conn.stock.setdefault(deposito_id, {"stock_total": 0, "stock_reservado": 0})
            self.conn.current_result = []
            return

        if sql_upper.startswith("UPDATE STOCK_ACTUAL"):
            stock_total, stock_reservado, deposito_id = params[0], params[1], params[3]
            self.conn.stock[deposito_id]["stock_total"] = stock_total
            self.conn.stock[deposito_id]["stock_reservado"] = stock_reservado
            self.conn.current_result = [{
                "stock_total": stock_total,
                "stock_reservado": stock_reservado,
                "stock_disponible": stock_total - stock_reservado,
            }]
            return

        if sql_upper.startswith("INSERT INTO MOVIMIENTOS_STOCK"):
            movimiento_id = f"mov-{len(self.conn.movimientos) + 1}"
            self.conn.movimientos.append(params)
            self.conn.current_result = [{"id": movimiento_id}]
            return

        if sql_upper.startswith("INSERT INTO TRANSFERENCIAS_STOCK"):
            self.conn.current_result = [{"id": "trans-1"}]
            return

        if sql_upper.startswith("UPDATE TRANSFERENCIAS_STOCK"):
            self.conn.current_result = []
            return

        self.conn.current_result = []

    def fetchall(self):
        return self.conn.current_result


class FakeConnection:
    def __init__(self):
        self.producto = {"id": "prod-1", "codigo_externo": "PLU0460"}
        self.depositos = {
            1: {"id": 1, "codigo": "PRINCIPAL", "nombre": "Principal", "activo": True},
            2: {"id": 2, "codigo": "TRADE", "nombre": "Trade", "activo": True},
        }
        self.stock = {
            1: {"stock_total": 10, "stock_reservado": 3},
        }
        self.movimientos = []
        self.queries = []
        self.current_result = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class StockTransferenciasTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("audit_log.registrar_audit_event")
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_transferir_stock_mueve_disponible_y_registra_dos_movimientos(self):
        conn = FakeConnection()

        result = stock_transferencias.transferir_stock(
            conn=conn,
            cliente_id=2,
            producto_codigo="PLU0460",
            deposito_origen_id=1,
            deposito_destino_id=2,
            cantidad=4,
            motivo="Reposicion Trade",
            usuario="admin@dreamco.com.ar",
        )

        self.assertEqual(result["ok"], True)
        self.assertEqual(conn.stock[1]["stock_total"], 6)
        self.assertEqual(conn.stock[1]["stock_reservado"], 3)
        self.assertEqual(conn.stock[2]["stock_total"], 4)
        self.assertEqual(conn.stock[2]["stock_reservado"], 0)
        self.assertEqual(len(conn.movimientos), 2)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_transferir_stock_bloquea_origen_destino_iguales(self):
        with self.assertRaisesRegex(ValueError, "depositos_iguales"):
            stock_transferencias.transferir_stock(
                conn=FakeConnection(),
                cliente_id=2,
                producto_codigo="PLU0460",
                deposito_origen_id=1,
                deposito_destino_id=1,
                cantidad=1,
                motivo="Reposicion",
                usuario="admin@dreamco.com.ar",
            )

    def test_transferir_stock_bloquea_stock_insuficiente(self):
        conn = FakeConnection()

        with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
            stock_transferencias.transferir_stock(
                conn=conn,
                cliente_id=2,
                producto_codigo="PLU0460",
                deposito_origen_id=1,
                deposito_destino_id=2,
                cantidad=8,
                motivo="Reposicion",
                usuario="admin@dreamco.com.ar",
            )

        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_listar_transferencias_devuelve_historial_con_depositos(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return [{
                "id": "trans-1",
                "fecha": "2026-04-26T11:00:00Z",
                "codigo_externo": "PLU0460",
                "descripcion": "Isla Plusbelle",
                "deposito_origen_id": 1,
                "deposito_origen_codigo": "BUENOS_AIRES",
                "deposito_origen_nombre": "DEPOSITO BUENOS AIRES",
                "deposito_destino_id": 2,
                "deposito_destino_codigo": "CORDOBA",
                "deposito_destino_nombre": "DEPOSITO CORDOBA",
                "cantidad": 1,
                "motivo": "Prueba operativa",
                "usuario": "admin@dreamco.com.ar",
            }]

        rows = stock_transferencias.listar_transferencias(
            cliente_id=2,
            producto_codigo="PLU0460",
            deposito_origen_id=1,
            deposito_destino_id=2,
            limit=20,
            offset=0,
            db_query=fake_db_query,
        )

        sql, params = calls[0]
        self.assertIn("FROM transferencias_stock", sql)
        self.assertIn("p.codigo_externo = %s", sql)
        self.assertIn("t.deposito_origen_id = %s", sql)
        self.assertIn("t.deposito_destino_id = %s", sql)
        self.assertEqual(params, (2, "PLU0460", 1, 2, 20, 0))
        self.assertEqual(rows[0]["codigo_externo"], "PLU0460")
        self.assertEqual(rows[0]["deposito_origen_codigo"], "BUENOS_AIRES")
        self.assertEqual(rows[0]["deposito_destino_codigo"], "CORDOBA")


if __name__ == "__main__":
    unittest.main()
