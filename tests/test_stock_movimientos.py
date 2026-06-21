import unittest
from unittest.mock import patch

import stock_movimientos


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=()):
        self.conn.queries.append((sql, params))
        sql_upper = " ".join(sql.upper().split())

        if "FROM PRODUCTOS_POP" in sql_upper:
            self.description = True
            self.conn.current_result = [self.conn.producto] if self.conn.producto else []
            return

        if "FROM STOCK_ACTUAL" in sql_upper:
            self.description = True
            if self.conn.stock is None:
                self.conn.current_result = []
            else:
                self.conn.current_result = [dict(self.conn.stock)]
            return

        if sql_upper.startswith("UPDATE STOCK_ACTUAL"):
            self.description = True
            self.conn.stock["stock_total"] = params[0]
            self.conn.stock["stock_reservado"] = params[1]
            self.conn.current_result = [
                {
                    "stock_total": params[0],
                    "stock_reservado": params[1],
                    "stock_disponible": params[0] - params[1],
                }
            ]
            return

        if sql_upper.startswith("INSERT INTO MOVIMIENTOS_STOCK"):
            self.description = True
            self.conn.current_result = [{"id": self.conn.movimiento_id}]
            return

        self.description = None
        self.conn.current_result = []

    def fetchall(self):
        return self.conn.current_result


class FakeConnection:
    def __init__(self, *, producto=None, stock=None):
        self.producto = producto
        self.stock = stock
        self.movimiento_id = "mov-1"
        self.current_result = []
        self.queries = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class StockMovimientosTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("audit_log.registrar_audit_event")
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_reserva_sube_reservado_sin_bajar_stock_total(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 2},
        )

        result = stock_movimientos.registrar_movimiento_stock(
            conn=conn,
            cliente_id=2,
            deposito_id=1,
            producto_codigo="PLU0460",
            tipo_movimiento="RESERVA",
            cantidad=3,
            motivo="Reserva manual de prueba",
            usuario="admin@dreamco.com.ar",
        )

        self.assertEqual(result["stock_total"], 10)
        self.assertEqual(result["stock_reservado"], 5)
        self.assertEqual(result["stock_disponible"], 5)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_bloquea_reserva_si_no_hay_disponible(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 8},
        )

        with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
            stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                producto_codigo="PLU0460",
                tipo_movimiento="RESERVA",
                cantidad=3,
                motivo="Reserva manual de prueba",
                usuario="admin@dreamco.com.ar",
            )

        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_salida_desde_reserva_baja_total_y_reservado(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 4},
        )

        result = stock_movimientos.registrar_movimiento_stock(
            conn=conn,
            cliente_id=2,
            deposito_id=1,
            producto_codigo="PLU0460",
            tipo_movimiento="SALIDA",
            cantidad=3,
            motivo="Despacho manual de prueba",
            usuario="admin@dreamco.com.ar",
            desde_reserva=True,
        )

        self.assertEqual(result["stock_total"], 7)
        self.assertEqual(result["stock_reservado"], 1)
        self.assertEqual(result["stock_disponible"], 6)

    def test_liberacion_reserva_baja_reservado_sin_bajar_stock_total(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 4},
        )

        result = stock_movimientos.registrar_movimiento_stock(
            conn=conn,
            cliente_id=2,
            deposito_id=1,
            producto_codigo="PLU0460",
            tipo_movimiento="LIBERACION_RESERVA",
            cantidad=3,
            motivo="Liberacion manual de prueba",
            usuario="admin@dreamco.com.ar",
        )

        self.assertEqual(result["stock_total"], 10)
        self.assertEqual(result["stock_reservado"], 1)
        self.assertEqual(result["stock_disponible"], 9)

    def test_ajuste_negativo_no_puede_dejar_reservado_mayor_al_total(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 8},
        )

        with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
            stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                producto_codigo="PLU0460",
                tipo_movimiento="AJUSTE_NEGATIVO",
                cantidad=3,
                motivo="Ajuste manual de prueba",
                usuario="admin@dreamco.com.ar",
            )

        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_motivo_es_obligatorio(self):
        conn = FakeConnection(
            producto={"id": "prod-1", "codigo_externo": "PLU0460"},
            stock={"stock_total": 10, "stock_reservado": 0},
        )

        with self.assertRaisesRegex(ValueError, "motivo_obligatorio"):
            stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                producto_codigo="PLU0460",
                tipo_movimiento="ENTRADA",
                cantidad=1,
                motivo=" ",
                usuario="admin@dreamco.com.ar",
            )


if __name__ == "__main__":
    unittest.main()
