import unittest

import stock_depositos


class StockDepositosTests(unittest.TestCase):
    def test_crear_deposito_normaliza_codigo_y_asigna_id(self):
        calls = []

        def fake_db_query_one(sql, params=()):
            calls.append((sql, params))
            sql_upper = " ".join(sql.upper().split())
            if "SELECT ID FROM DEPOSITOS" in sql_upper:
                return None
            if "INSERT INTO DEPOSITOS" in sql_upper:
                return {"id": 2, "nombre": "Deposito Trade", "codigo": "TRADE", "activo": True}
            return None

        result = stock_depositos.crear_deposito(
            cliente_id=2,
            nombre=" Deposito Trade ",
            codigo=" trade ",
            db_query_one=fake_db_query_one,
        )

        self.assertEqual(result["id"], 2)
        self.assertEqual(result["codigo"], "TRADE")
        self.assertEqual(calls[-1][1], (2, "Deposito Trade", "TRADE"))

    def test_crear_deposito_rechaza_codigo_duplicado(self):
        def fake_db_query_one(sql, params=()):
            return {"id": 1}

        with self.assertRaisesRegex(ValueError, "deposito_codigo_duplicado"):
            stock_depositos.crear_deposito(
                cliente_id=2,
                nombre="Deposito Trade",
                codigo="TRADE",
                db_query_one=fake_db_query_one,
            )

    def test_actualizar_deposito_bloquea_desactivar_principal(self):
        def fake_db_query_one(sql, params=()):
            sql_upper = " ".join(sql.upper().split())
            if "UPPER(CODIGO)" in sql_upper:
                return None
            return {"id": 1, "stock_total": 0, "stock_reservado": 0}

        with self.assertRaisesRegex(ValueError, "deposito_principal_no_desactivable"):
            stock_depositos.actualizar_deposito(
                cliente_id=2,
                deposito_id=1,
                nombre="Principal",
                codigo="PRINCIPAL",
                activo=False,
                db_query_one=fake_db_query_one,
            )

    def test_actualizar_deposito_bloquea_desactivar_con_stock(self):
        def fake_db_query_one(sql, params=()):
            sql_upper = " ".join(sql.upper().split())
            if "UPPER(CODIGO)" in sql_upper:
                return None
            if "COALESCE(SUM(STOCK_TOTAL)" in sql_upper:
                return {"stock_total": 5, "stock_reservado": 0}
            return {"id": 2}

        with self.assertRaisesRegex(ValueError, "deposito_con_stock_no_desactivable"):
            stock_depositos.actualizar_deposito(
                cliente_id=2,
                deposito_id=2,
                nombre="Trade",
                codigo="TRADE",
                activo=False,
                db_query_one=fake_db_query_one,
            )


if __name__ == "__main__":
    unittest.main()
