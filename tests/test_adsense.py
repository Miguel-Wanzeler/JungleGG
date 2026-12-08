import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402

PAGINAS = [
    "index.html",
    "campeoes.html",
    "campeao.html",
    "rotas.html",
    "sobre.html",
    "privacidade.html",
    "termos.html",
    "contato.html",
]
SNIPPET = (
    '<script async src="https://pagead2.googlesyndication.com/pagead/js/'
    'adsbygoogle.js?client=ca-pub-9219474496914249"\n'
    '       crossorigin="anonymous"></script>'
)
ADS_TXT = "google.com, pub-9219474496914249, DIRECT, f08c47fec0942fa0\n"


class TestAdSense(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def test_snippet_no_head_das_oito_paginas(self):
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                html = (FRONTEND / pagina).read_text(encoding="utf-8")
                self.assertEqual(html.count(SNIPPET), 1)
                self.assertLess(html.index(SNIPPET), html.index("</head>"))

    def test_ads_txt_na_raiz_com_linha_exata(self):
        resposta = self.client.get("/ads.txt")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual(resposta.text, ADS_TXT)

    def test_csp_permite_adsense_e_mantem_cloudflare(self):
        resposta = self.client.get("/")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        csp = resposta.headers["content-security-policy"]
        self.assertIn("https://pagead2.googlesyndication.com", csp)
        self.assertIn(
            "https://static.cloudflareinsights.com/beacon.min.js", csp
        )
        self.assertIn("https://cloudflareinsights.com", csp)

    def test_privacidade_menciona_adsense_em_pt_e_en(self):
        privacidade = (FRONTEND / "privacidade.html").read_text(
            encoding="utf-8"
        )
        i18n = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn("Google AdSense", privacidade)
        self.assertIn("cookies de terceiros", privacidade)
        self.assertIn("third-party cookies", i18n)
        self.assertIn("Google AdSense, cookies and advertising", i18n)


if __name__ == "__main__":
    unittest.main()
