import unittest

import audit_log


class AuditLogSanitizationTests(unittest.TestCase):
    def test_sanitize_metadata_keeps_only_allowed_fields(self):
        metadata = audit_log.sanitize_metadata(
            "pedido.created",
            {
                "numero_pedido": "20260425-001",
                "cliente": "PDV Test",
                "total_items": 2,
                "total_unidades": 7,
                "prefijo_evento": "P",
                "editado_de": "",
                "password": "secreto",
                "token": "workflow-token",
                "items": [{"c": "MAT001", "qty": 7}],
            },
        )

        self.assertEqual(
            metadata,
            {
                "numero_pedido": "20260425-001",
                "cliente": "PDV Test",
                "total_items": 2,
                "total_unidades": 7,
                "prefijo_evento": "P",
                "editado_de": "",
            },
        )

    def test_sanitize_metadata_truncates_long_strings(self):
        metadata = audit_log.sanitize_metadata(
            "auth.login_failed",
            {
                "mail_domain": "dreamco.com.ar",
                "reason_code": "x" * (audit_log.MAX_METADATA_STRING_LEN + 10),
            },
        )

        self.assertEqual(metadata["mail_domain"], "dreamco.com.ar")
        self.assertEqual(len(metadata["reason_code"]), audit_log.MAX_METADATA_STRING_LEN)

    def test_sanitize_metadata_converts_complex_allowed_values_to_string(self):
        metadata = audit_log.sanitize_metadata(
            "admin.pedidos_listed",
            {
                "estado_filter": "pendiente",
                "limit": 50,
                "offset": 0,
                "result_count": 4,
                "unexpected_nested": {"debug": True},
            },
        )

        self.assertEqual(
            metadata,
            {
                "estado_filter": "pendiente",
                "limit": 50,
                "offset": 0,
                "result_count": 4,
            },
        )

    def test_sanitize_metadata_unknown_event_discards_everything(self):
        metadata = audit_log.sanitize_metadata(
            "unknown.event",
            {
                "reason_code": "whatever",
                "cookie": "session",
            },
        )

        self.assertEqual(metadata, {})

    def test_sanitize_metadata_stock_events_keeps_safe_fields(self):
        metadata = audit_log.sanitize_metadata(
            "stock.entered",
            {
                "codigo_externo": "PLU0460",
                "sku": "PLU0460",
                "qty": 10,
                "tipo_movimiento": "ENTRADA",
                "warehouse": "1",
                "pedido_ref": "",
                "reason_code": "carga_inicial",
                "items": [{"c": "PLU0460", "qty": 10}],
                "token": "secreto",
            },
        )

        self.assertEqual(
            metadata,
            {
                "codigo_externo": "PLU0460",
                "sku": "PLU0460",
                "qty": 10,
                "tipo_movimiento": "ENTRADA",
                "warehouse": "1",
                "pedido_ref": "",
                "reason_code": "carga_inicial",
            },
        )


if __name__ == "__main__":
    unittest.main()
