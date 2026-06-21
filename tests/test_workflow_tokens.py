import unittest
from datetime import datetime, timedelta, timezone

from backend_app.workflow_tokens import create_workflow_token, verify_workflow_token


class WorkflowTokenTests(unittest.TestCase):
    def setUp(self):
        self.secret = "secret-test-123"
        self.now = datetime(2026, 4, 25, 12, 0, 0, tzinfo=timezone.utc)

    def test_roundtrip_valid_token_for_matching_action_and_pedido(self):
        token = create_workflow_token(
            action="aprobar",
            pedido_id="20260425_120000_cliente",
            secret=self.secret,
            now=self.now,
            ttl_seconds=3600,
        )

        ok, detail = verify_workflow_token(
            token=token,
            action="aprobar",
            pedido_id="20260425_120000_cliente",
            secret=self.secret,
            now=self.now + timedelta(minutes=10),
        )

        self.assertTrue(ok)
        self.assertEqual(detail, "")

    def test_rejects_token_for_other_action(self):
        token = create_workflow_token(
            action="aprobar",
            pedido_id="pedido_123",
            secret=self.secret,
            now=self.now,
            ttl_seconds=3600,
        )

        ok, detail = verify_workflow_token(
            token=token,
            action="rechazar",
            pedido_id="pedido_123",
            secret=self.secret,
            now=self.now + timedelta(minutes=5),
        )

        self.assertFalse(ok)
        self.assertEqual(detail, "accion invalida")

    def test_rejects_expired_token(self):
        token = create_workflow_token(
            action="editar",
            pedido_id="pedido_123",
            secret=self.secret,
            now=self.now,
            ttl_seconds=60,
        )

        ok, detail = verify_workflow_token(
            token=token,
            action="editar",
            pedido_id="pedido_123",
            secret=self.secret,
            now=self.now + timedelta(minutes=2),
        )

        self.assertFalse(ok)
        self.assertEqual(detail, "token expirado")


if __name__ == "__main__":
    unittest.main()
