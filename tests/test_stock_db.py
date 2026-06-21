import unittest

import stock_db


class StockDbTests(unittest.TestCase):
    def test_listar_depositos_devuelve_activos_ordenados(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return [
                {"id": 1, "nombre": "DEPOSITO BUENOS AIRES", "codigo": "BUENOS_AIRES", "activo": True},
                {"id": 2, "nombre": "DEPOSITO CORDOBA", "codigo": "CORDOBA", "activo": True},
            ]

        rows = stock_db.listar_depositos(cliente_id=2, db_query=fake_db_query)

        sql, params = calls[0]
        self.assertIn("FROM depositos", sql)
        self.assertIn("activo = true", sql)
        self.assertEqual(params, (2,))
        self.assertEqual(rows[0]["id"], 1)
        self.assertEqual(rows[1]["codigo"], "CORDOBA")

    def test_listar_stock_aplica_filtros_y_paginacion(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return [
                {
                    "producto_id": "prod-1",
                    "codigo_externo": "PLU0460",
                    "descripcion": "Isla Plusbelle",
                    "marca": "PLUSBELLE",
                    "tipo": "POP PESADO",
                    "canal": "SIN CANAL",
                    "unidad": "Unidades",
                    "stock_total": 10,
                    "stock_reservado": 2,
                    "stock_disponible": 8,
                    "foto_url": "http://sys.sulg.com.ar/foto.png",
                    "foto_ext": "png",
                    "fecha_ingreso": "2026-04-20T09:30:00",
                    "actualizado_en": "2026-04-25T10:00:00Z",
                }
            ]

        rows = stock_db.listar_stock(
            cliente_id=2,
            deposito_id=1,
            limit=50,
            offset=10,
            q="plus",
            marca="PLUSBELLE",
            tipo="POP PESADO",
            canal="SIN CANAL",
            solo_disponible=True,
            db_query=fake_db_query,
        )

        sql, params = calls[0]
        self.assertIn("JOIN productos_pop", sql)
        self.assertIn("metadata->>'foto_ext'", sql)
        self.assertIn("metadata->>'fecha_ingreso'", sql)
        self.assertIn("stock_disponible > 0", sql)
        self.assertIn("lower(p.marca) = lower(%s)", sql)
        self.assertEqual(params[-2:], (50, 10))
        self.assertEqual(rows[0]["codigo_externo"], "PLU0460")
        self.assertEqual(rows[0]["stock_disponible"], 8)
        self.assertEqual(rows[0]["foto_ext"], "png")
        self.assertEqual(rows[0]["fecha_ingreso"], "2026-04-20T09:30:00")

    def test_listar_stock_consolidado_suma_stock_por_producto(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return [
                {
                    "producto_id": "prod-1",
                    "codigo_externo": "PLU0460",
                    "descripcion": "Isla Plusbelle",
                    "marca": "PLUSBELLE",
                    "tipo": "POP PESADO",
                    "canal": "SIN CANAL",
                    "unidad": "Unidades",
                    "activo": True,
                    "stock_total": 15,
                    "stock_reservado": 3,
                    "stock_disponible": 12,
                    "depositos_count": 2,
                    "actualizado_en": "2026-04-25T10:00:00Z",
                }
            ]

        rows = stock_db.listar_stock(
            cliente_id=2,
            deposito_id=None,
            consolidado=True,
            limit=50,
            offset=0,
            db_query=fake_db_query,
        )

        sql, params = calls[0]
        self.assertIn("SUM(s.stock_total)", sql)
        self.assertNotIn("s.deposito_id = %s", sql)
        self.assertEqual(params, (2, 50, 0))
        self.assertEqual(rows[0]["stock_total"], 15)
        self.assertEqual(rows[0]["depositos_count"], 2)

    def test_listar_movimientos_por_codigo_limita_por_producto_y_deposito(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return [
                {
                    "id": "mov-1",
                    "codigo_externo": "PLU0460",
                    "descripcion": "Isla Plusbelle",
                    "tipo_movimiento": "RESERVA",
                    "cantidad": 3,
                    "motivo": "Reserva manual",
                    "usuario": "admin@dreamco.com.ar",
                    "fecha": "2026-04-25T10:00:00Z",
                    "pedido_ref": "",
                    "referencia_externa": "",
                    "stock_total_antes": 10,
                    "stock_total_despues": 10,
                    "stock_reservado_antes": 0,
                    "stock_reservado_despues": 3,
                    "deposito_id": 1,
                    "deposito_nombre": "Deposito principal POP",
                    "deposito_codigo": "PRINCIPAL",
                }
            ]

        rows = stock_db.listar_movimientos_producto(
            cliente_id=2,
            deposito_id=1,
            codigo_externo="PLU0460",
            limit=20,
            offset=0,
            db_query=fake_db_query,
        )

        sql, params = calls[0]
        self.assertIn("FROM movimientos_stock", sql)
        self.assertIn("p.codigo_externo = %s", sql)
        self.assertEqual(params, (2, 1, "PLU0460", 20, 0))
        self.assertEqual(rows[0]["tipo_movimiento"], "RESERVA")
        self.assertEqual(rows[0]["deposito_id"], 1)

    def test_listar_movimientos_consolidado_no_filtra_deposito(self):
        calls = []

        def fake_db_query(sql, params=()):
            calls.append((sql, params))
            return []

        stock_db.listar_movimientos_producto(
            cliente_id=2,
            deposito_id=None,
            codigo_externo="PLU0460",
            limit=20,
            offset=0,
            db_query=fake_db_query,
        )

        sql, params = calls[0]
        self.assertIn("LEFT JOIN depositos", sql)
        self.assertNotIn("m.deposito_id = %s", sql)
        self.assertEqual(params, (2, "PLU0460", 20, 0))


if __name__ == "__main__":
    unittest.main()
