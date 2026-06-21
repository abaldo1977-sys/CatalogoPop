import unittest
from unittest.mock import patch

import stock_reservas


class FakeConnection:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class StockReservasTests(unittest.TestCase):
    def test_reservar_pedido_registra_reserva_por_item(self):
        conn = FakeConnection()
        calls = []

        def fake_registrar(**kwargs):
            calls.append(kwargs)
            return {
                "ok": True,
                "codigo_externo": kwargs["producto_codigo"],
                "stock_total": 10,
                "stock_reservado": kwargs["cantidad"],
                "stock_disponible": 10 - kwargs["cantidad"],
            }

        with patch.object(stock_reservas.stock_movimientos, "registrar_movimiento_stock", side_effect=fake_registrar):
            result = stock_reservas.reservar_pedido(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                pedido_ref="20260426-001",
                items=[
                    {"c": "PLU0460", "qty": 2},
                    {"c": "ARI137", "qty": 1},
                ],
                usuario="tester@dreamco.com.ar",
            )

        self.assertEqual(result["reserva_estado"], "reservado")
        self.assertEqual(len(result["movimientos"]), 2)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertEqual([call["tipo_movimiento"] for call in calls], ["RESERVA", "RESERVA"])
        self.assertEqual([call["producto_codigo"] for call in calls], ["PLU0460", "ARI137"])
        self.assertEqual([call["cantidad"] for call in calls], [2, 1])
        self.assertEqual([call["pedido_ref"] for call in calls], ["20260426-001", "20260426-001"])

    def test_liberar_pedido_registra_liberacion_por_item(self):
        conn = FakeConnection()
        calls = []

        def fake_registrar(**kwargs):
            calls.append(kwargs)
            return {
                "ok": True,
                "codigo_externo": kwargs["producto_codigo"],
                "stock_total": 10,
                "stock_reservado": 1,
                "stock_disponible": 9,
            }

        with patch.object(stock_reservas.stock_movimientos, "registrar_movimiento_stock", side_effect=fake_registrar):
            result = stock_reservas.liberar_reserva_pedido(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                pedido_ref="20260426-001",
                items=[{"c": "PLU0460", "qty": 3}],
                usuario="tester@dreamco.com.ar",
                motivo="Rechazo pedido 20260426-001",
            )

        self.assertEqual(result["reserva_estado"], "liberado")
        self.assertEqual(len(result["movimientos"]), 1)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertEqual(calls[0]["tipo_movimiento"], "LIBERACION_RESERVA")
        self.assertEqual(calls[0]["motivo"], "Rechazo pedido 20260426-001")

    def test_reservar_pedido_bloquea_si_un_item_no_tiene_stock(self):
        conn = FakeConnection()

        with patch.object(
            stock_reservas.stock_movimientos,
            "registrar_movimiento_stock",
            side_effect=ValueError("stock_insuficiente"),
        ):
            with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
                stock_reservas.reservar_pedido(
                    conn=conn,
                    cliente_id=2,
                    deposito_id=1,
                    pedido_ref="20260426-001",
                    items=[{"c": "PLU0460", "qty": 2}],
                    usuario="tester@dreamco.com.ar",
                )

        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_consumir_pedido_registra_salida_por_item(self):
        conn = FakeConnection()
        calls = []

        def fake_registrar(**kwargs):
            calls.append(kwargs)
            return {
                "ok": True,
                "codigo_externo": kwargs["producto_codigo"],
                "stock_total": 8,
                "stock_reservado": 0,
                "stock_disponible": 8,
            }

        with patch.object(stock_reservas.stock_movimientos, "registrar_movimiento_stock", side_effect=fake_registrar):
            result = stock_reservas.consumir_reserva_pedido(
                conn=conn,
                cliente_id=2,
                deposito_id=1,
                pedido_ref="20260426-001",
                items=[{"c": "PLU0460", "qty": 2}, {"c": "ARI137", "qty": 1}],
                usuario="operador@dreamco.com.ar",
                motivo="Despacho pedido 20260426-001",
            )

        self.assertEqual(result["reserva_estado"], "consumido")
        self.assertEqual(len(result["movimientos"]), 2)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertEqual([c["tipo_movimiento"] for c in calls], ["SALIDA", "SALIDA"])
        self.assertEqual(calls[0]["referencia_externa"], "pedido_despacho")
        self.assertEqual(calls[0]["motivo"], "Despacho pedido 20260426-001")
        # Critico: desde_reserva=True para que SALIDA baje stock_reservado tambien
        # (sino quedan reservas fantasma despues del despacho).
        self.assertTrue(calls[0]["desde_reserva"])
        self.assertTrue(calls[1]["desde_reserva"])

    def test_consumir_pedido_exige_motivo(self):
        conn = FakeConnection()
        with patch.object(stock_reservas.stock_movimientos, "registrar_movimiento_stock") as registrar:
            with self.assertRaisesRegex(ValueError, "motivo_obligatorio"):
                stock_reservas.consumir_reserva_pedido(
                    conn=conn,
                    cliente_id=2,
                    deposito_id=1,
                    pedido_ref="20260426-001",
                    items=[{"c": "PLU0460", "qty": 2}],
                    usuario="operador@dreamco.com.ar",
                    motivo="",
                )
        registrar.assert_not_called()
        self.assertEqual(conn.commits, 0)

    def test_consumir_pedido_rollback_si_un_item_falla(self):
        conn = FakeConnection()
        with patch.object(
            stock_reservas.stock_movimientos,
            "registrar_movimiento_stock",
            side_effect=ValueError("stock_insuficiente"),
        ):
            with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
                stock_reservas.consumir_reserva_pedido(
                    conn=conn,
                    cliente_id=2,
                    deposito_id=1,
                    pedido_ref="20260426-001",
                    items=[{"c": "PLU0460", "qty": 2}],
                    usuario="operador@dreamco.com.ar",
                    motivo="Despacho pedido 20260426-001",
                )
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)


if __name__ == "__main__":
    unittest.main()
