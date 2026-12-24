import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402

ANCORAS = [
    "ler-estatisticas",
    "primeiros-10-minutos",
    "visao-contra-invade",
    "objetivos",
    "pathing",
    "suporte",
]


class TestGuias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def test_guias_servida_com_conteudo_estatico(self):
        resposta = self.client.get("/guias.html")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        for ancora in ANCORAS:
            with self.subTest(ancora=ancora):
                self.assertIn(f'id="{ancora}"', resposta.text)
        # Texto editorial presente no HTML, sem depender de JavaScript.
        self.assertIn("Como ler winrate, pick e ban", resposta.text)
        self.assertIn("amostra mínima", resposta.text)

    def test_home_linka_guias_e_explica_projeto(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="guias.html"', html)
        self.assertIn("Dados da selva com explicação", html)
        for ancora in ANCORAS:
            with self.subTest(ancora=ancora):
                self.assertIn(f"guias.html#{ancora}", html)

    def test_guias_no_sitemap(self):
        resposta = self.client.get("/sitemap.xml")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn("/guias.html</loc>", resposta.text)


if __name__ == "__main__":
    unittest.main()
