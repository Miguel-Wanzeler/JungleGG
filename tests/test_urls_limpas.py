"""URLs limpas: a home é "/" — sem "index.html" na URL.

Travado aqui (2026-12-11, pedido do Miguel: "para parar de aparecer
index.html, fica feio, deixe mais bonito"):
1. /index.html redireciona (301) para "/", preservando a query string
   (ex.: /index.html?rota=suporte vira /?rota=suporte).
2. Nenhum link interno aponta para index.html: logo e "Início" usam "/"
   nas 12 páginas, e o sitemap (estático e dinâmico) lista a home como "/".
3. A home continua respondendo 200 em "/" — e o arquivo index.html
   segue existindo no disco (só a URL que some).
"""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402

PAGINAS = ["index.html", "rotas.html", "campeoes.html", "meta.html",
           "counter.html", "sobre.html", "campeao.html", "privacidade.html",
           "termos.html", "contato.html", "guia-10min.html",
           "sinergias.html"]


class TestRedirectIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="https://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

    def test_index_redireciona_301_para_raiz(self):
        resposta = self.client.get("/index.html", follow_redirects=False)
        self.assertEqual(resposta.status_code, 301)
        self.assertEqual(resposta.headers["location"], "/")

    def test_index_preserva_query_string(self):
        resposta = self.client.get("/index.html?rota=suporte",
                                   follow_redirects=False)
        self.assertEqual(resposta.status_code, 301)
        self.assertEqual(resposta.headers["location"], "/?rota=suporte")

    def test_home_200_na_raiz(self):
        resposta = self.client.get("/")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("JungleGG", resposta.text)


class TestSemIndexNosLinks(unittest.TestCase):
    def test_nenhum_link_interno_para_index(self):
        for pagina in PAGINAS:
            html = (FRONTEND / pagina).read_text(encoding="utf-8")
            with self.subTest(pagina=pagina):
                self.assertNotIn('href="index.html"', html)
                self.assertNotIn("href='index.html'", html)

    def test_inicio_e_logo_apontam_para_raiz(self):
        for pagina in PAGINAS:
            html = (FRONTEND / pagina).read_text(encoding="utf-8")
            with self.subTest(pagina=pagina):
                self.assertIn('href="/"', html)


class TestSitemapSemIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="https://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

    def test_sitemap_estatico_home_e_raiz(self):
        sitemap = (FRONTEND / "sitemap.xml").read_text(encoding="utf-8")
        self.assertNotIn("index.html", sitemap)
        self.assertIn("<loc>https://web-production-36833dbf.up.railway.app/</loc>",
                      sitemap)

    def test_sitemap_dinamico_home_e_raiz(self):
        dados = {"atualizado": "2026-12-11T00:00:00", "campeoes": {}}
        with (
            mock.patch.object(main, "PUBLIC_BASE_URL", "https://example.com"),
            mock.patch.object(main, "carregar_estatisticas", return_value=dados),
        ):
            resposta = self.client.get("/sitemap.xml")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("<loc>https://example.com/</loc>", resposta.text)
        self.assertNotIn("index.html", resposta.text)


if __name__ == "__main__":
    unittest.main()
