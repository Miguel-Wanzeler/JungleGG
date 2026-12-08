import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402


def diretivas_csp(header):
    diretivas = {}
    for parte in header.split(";"):
        tokens = parte.strip().split()
        if tokens:
            diretivas[tokens[0]] = tokens[1:]
    return diretivas


class TestCspCloudflareAnalytics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")
        resposta = cls.client.get("/api/coleta/status")
        assert resposta.status_code == 200, resposta.text
        cls.csp = diretivas_csp(resposta.headers["content-security-policy"])

    def test_script_src_permite_beacon_do_cloudflare(self):
        self.assertEqual(
            self.csp["script-src"],
            [
                "'self'",
                "https://static.cloudflareinsights.com/beacon.min.js",
                "https://pagead2.googlesyndication.com",
            ],
        )

    def test_connect_src_permite_envio_ao_cloudflare(self):
        self.assertEqual(
            self.csp["connect-src"],
            [
                "'self'",
                "https://cloudflareinsights.com",
                "https://pagead2.googlesyndication.com",
                "https://googleads.g.doubleclick.net",
            ],
        )

    def test_csp_nao_libera_origens_genericas(self):
        for nome, fontes in self.csp.items():
            self.assertNotIn("*", fontes, nome)
            self.assertNotIn("https:", fontes, nome)
            self.assertNotIn("http:", fontes, nome)
        self.assertNotIn("'unsafe-inline'", self.csp["script-src"])
        self.assertNotIn("'unsafe-eval'", self.csp["script-src"])
        self.assertEqual(self.csp["default-src"], ["'self'"])
        self.assertEqual(self.csp["object-src"], ["'none'"])


if __name__ == "__main__":
    unittest.main()
