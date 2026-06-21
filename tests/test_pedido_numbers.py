import unittest
import importlib
import sys
import types
from unittest.mock import patch


auth_stub = types.SimpleNamespace(db_query_one=lambda *args, **kwargs: None, db_query=lambda *args, **kwargs: [])
sys.modules.setdefault("auth", auth_stub)
pedidos_db = importlib.import_module("pedidos_db")


class PedidoNumberTests(unittest.TestCase):
    def test_siguiente_numero_pedido_usa_contador_atomico_por_fecha(self):
        with patch.object(pedidos_db.auth, "db_query_one", return_value={"ultimo": 1}) as query_one:
            numero = pedidos_db.siguiente_numero_pedido("20260425")

        self.assertEqual(numero, "20260425-001")
        sql, params = query_one.call_args.args
        self.assertIn("INSERT INTO pedido_counters", sql)
        self.assertIn("ON CONFLICT (fecha)", sql)
        self.assertEqual(params, ("20260425",))

    def test_siguiente_numero_pedido_crece_sin_truncar(self):
        with patch.object(pedidos_db.auth, "db_query_one", return_value={"ultimo": 1000}):
            numero = pedidos_db.siguiente_numero_pedido("20260425")

        self.assertEqual(numero, "20260425-1000")


if __name__ == "__main__":
    unittest.main()
