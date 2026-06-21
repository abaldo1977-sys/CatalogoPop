import unittest

import stock_productos


class StockProductosTests(unittest.TestCase):
    def test_sugerir_codigo_usa_prefijo_marca_y_maximo_existente(self):
        rows = [
            {"codigo_externo": "PLU0001"},
            {"codigo_externo": "PLU0006"},
            {"codigo_externo": "PLUX"},
        ]

        result = stock_productos.sugerir_codigo_producto(
            cliente_id=2,
            marca="PLUSBELLE",
            tipo="POP LIVIANO",
            db_query=lambda sql, params: rows,
        )

        self.assertEqual(result["prefijo"], "PLU")
        self.assertEqual(result["codigo_sugerido"], "PLU0007")

    def test_sugerir_codigo_normaliza_marca_desconocida(self):
        result = stock_productos.sugerir_codigo_producto(
            cliente_id=2,
            marca="Ñueva Marca",
            db_query=lambda sql, params: [],
        )

        self.assertEqual(result["prefijo"], "NUE")
        self.assertEqual(result["codigo_sugerido"], "NUE0001")

    def test_sugerir_codigo_proveedor_pedeve_usa_prefijo_marca(self):
        rows = [
            {"codigo_externo": "PLU0001"},
            {"codigo_externo": "PLU0006"},
            {"codigo_externo": "8499969"},
        ]

        result = stock_productos.sugerir_codigo_producto(
            cliente_id=2,
            marca="PLUSBELLE",
            origen_codigo="PROVEEDOR_PEDEVE",
            db_query=lambda sql, params: rows,
        )

        self.assertEqual(result["origen_codigo"], "PROVEEDOR_PEDEVE")
        self.assertEqual(result["prefijo"], "PLU")
        self.assertEqual(result["codigo_sugerido"], "PLU0007")

    def test_codigo_interno_dreamco_no_se_sugiere_en_ui_pero_backend_mantiene_regla(self):
        result = stock_productos.sugerir_codigo_producto(
            cliente_id=2,
            marca="DREAMCO",
            origen_codigo="INTERNO_DREAMCO",
            db_query=lambda sql, params: [],
        )

        self.assertEqual(result["origen_codigo"], "INTERNO_DREAMCO")
        self.assertEqual(result["codigo_sugerido"], "DRE0001")

    def test_listar_opciones_producto_devuelve_unicos_ordenados(self):
        rows = [
            {"marca": "ZORRO", "tipo": "POP", "categoria": "CAT B", "rubro": "R2", "subrubro": "S2", "canal": "SIN CANAL", "unidad": "Caja"},
            {"marca": "ARIEL", "tipo": "POP", "categoria": "CAT A", "rubro": "R1", "subrubro": "S1", "canal": "ALIADOS", "unidad": "Unidades"},
            {"marca": "ARIEL", "tipo": "", "categoria": "CAT A", "rubro": "", "subrubro": "S1", "canal": "ALIADOS", "unidad": ""},
        ]

        result = stock_productos.listar_opciones_producto(
            cliente_id=2,
            db_query=lambda sql, params: rows,
        )

        self.assertEqual(result["marcas"], ["ARIEL", "ZORRO"])
        self.assertEqual(result["tipos"], ["POP"])
        self.assertIn("CAT A", result["categorias"])
        self.assertIn("CAT B", result["categorias"])
        self.assertIn("CUIDADO DEL CABELLO", result["categorias"])
        self.assertIn("R1", result["rubros"])
        self.assertIn("R2", result["rubros"])
        self.assertIn("ESENCIA 700 ML", result["rubros"])
        self.assertIn("S1", result["subrubros"])
        self.assertIn("S2", result["subrubros"])
        self.assertIn("BASICOS LATAM", result["subrubros"])
        self.assertEqual(result["canales"], ["ALIADOS", "SIN CANAL"])
        self.assertEqual(result["unidades"], ["Caja", "Unidades"])
        self.assertEqual(result["estados"], ["BORRADOR", "ACTIVO", "INACTIVO"])

    def test_listar_opciones_producto_incluye_bases_para_columnas_nuevas(self):
        result = stock_productos.listar_opciones_producto(
            cliente_id=2,
            db_query=lambda sql, params: [],
        )

        self.assertIn("CUIDADO DEL CABELLO", result["categorias"])
        self.assertIn("ESENCIA", result["rubros"])
        self.assertIn("BASICOS LATAM", result["subrubros"])
        self.assertIn("Alta producto", result["motivos_producto"])

    def test_origen_pedeve_es_canonico_y_sulg_legacy_compatible(self):
        self.assertEqual(stock_productos._validar_origen_codigo("PROVEEDOR_PEDEVE"), "PROVEEDOR_PEDEVE")
        self.assertEqual(stock_productos._validar_origen_codigo("PROVEEDOR_SULG"), "PROVEEDOR_PEDEVE")

    def test_estado_activo_controla_flag_activo(self):
        estado, activo = stock_productos._validar_estado("BORRADOR", True)
        self.assertEqual(estado, "BORRADOR")
        self.assertFalse(activo)

        estado, activo = stock_productos._validar_estado("ACTIVO", True)
        self.assertEqual(estado, "ACTIVO")
        self.assertTrue(activo)

    def test_foto_ext_restringida(self):
        self.assertEqual(stock_productos._validar_foto_ext(".webp"), "webp")
        with self.assertRaises(ValueError):
            stock_productos._validar_foto_ext("gif")


if __name__ == "__main__":
    unittest.main()
