import os
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from backend_app import security_config
from backend_app.schemas import LoginIn, Pedido


class SecurityHardeningTests(unittest.TestCase):
    def test_workflow_link_default_ttl_is_24_hours(self):
        self.assertEqual(security_config.workflow_link_ttl_seconds({}), 24 * 60 * 60)

    def test_openapi_docs_disabled_when_port_env_indicates_production(self):
        with patch.dict(os.environ, {"PORT": "10000"}, clear=False):
            kwargs = security_config.fastapi_app_kwargs()

        self.assertIsNone(kwargs["docs_url"])
        self.assertIsNone(kwargs["redoc_url"])
        self.assertIsNone(kwargs["openapi_url"])

    def test_cors_regex_default_is_limited_to_dreamco_pages_project(self):
        with patch.dict(os.environ, {}, clear=True):
            cors = security_config.cors_config()

        self.assertEqual(
            cors["allow_origin_regex"],
            r"^https://([a-z0-9-]+\.)?dreamco-pop-catalogo\.pages\.dev$",
        )
        self.assertNotIn(".*pages.dev", cors["allow_origin_regex"])

    def test_security_headers_include_browser_defenses(self):
        headers = security_config.security_headers()

        self.assertIn("Content-Security-Policy", headers)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")

    def test_pydantic_write_models_reject_extra_fields(self):
        with self.assertRaises(ValidationError):
            LoginIn(mail="user@dreamco.com.ar", password="Password1", admin=True)

        with self.assertRaises(ValidationError):
            Pedido(
                cliente="PDV Test",
                direccion="Calle 123",
                contacto_nombre="Contacto",
                contacto_tel="1122334455",
                dias_entrega="Lunes",
                franja_desde="09:00",
                franja_hasta="12:00",
                items=[],
                admin=True,
            )


if __name__ == "__main__":
    unittest.main()
