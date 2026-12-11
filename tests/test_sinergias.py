"""Sinergia ADC + Suporte (/api/sinergias + sinergias.html).

Regras que este teste trava:
- Ranking de duplas (suporte + ADC) por win rate, com amostra mínima
  de 5 partidas (SINERGIA_MIN_JOGOS, igual ao mínimo da página do
  campeão) e selo de amostra (forte >= 10, moderada >= 5, baixa < 5).
- Filtro ?adc=<id ou nome>: só as duplas daquele ADC; ADC desconhecido
  -> 404; sem ?adc, o ranking completo.
- Sem duplas com amostra mínima, listas vazias com aviso — nunca
  inventa um ranking.
- Frontend: filtro por ADC, ?adc= na URL, selo de amostra, SEO,
  AdSense, paridade i18n PT/EN.
"""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ / "frontend"


def campeao(id_, nome):
    return {
        "id": id_, "nome": nome, "titulo": "", "classes": ["Support"],
        "icone": "https://ddragon.leagueoflegends.com/icone.png",
        "splash": "", "habilidades": [],
    }


CAMPEOES = [
    campeao("Thresh", "Thresh"), campeao("Lulu", "Lulu"),
    campeao("Jinx", "Jinx"), campeao("Caitlyn", "Caitlyn"),
    campeao("Nautilus", "Nautilus"),
]

DADOS = {
    "partidas": 100,
    "atualizado": "2026-12-11T00:00:00",
    "campeoes": {
        # Thresh + Jinx: 10 jogos, 8 vitórias (80%, forte).
        # Thresh + Caitlyn: 6 jogos, 3 vitórias (50%, moderada).
        "Thresh": {
            "jogos": 40, "vitorias": 20, "bans": 5,
            "rotas": {"UTILITY": {
                "jogos": 40, "vitorias": 20,
                "sinergias": {
                    "Jinx": {"jogos": 10, "vitorias": 8},
                    "Caitlyn": {"jogos": 6, "vitorias": 3},
                },
            }},
        },
        # Lulu + Jinx: 12 jogos, 6 vitórias (50%, forte).
        # Lulu + Caitlyn: 4 jogos — ABAIXO do corte de 5, fica fora.
        "Lulu": {
            "jogos": 30, "vitorias": 15, "bans": 2,
            "rotas": {"UTILITY": {
                "jogos": 30, "vitorias": 15,
                "sinergias": {
                    "Jinx": {"jogos": 12, "vitorias": 6},
                    "Caitlyn": {"jogos": 4, "vitorias": 4},
                },
            }},
        },
        # Nautilus sem sinergias: não entra no ranking.
        "Nautilus": {
            "jogos": 20, "vitorias": 10, "bans": 1,
            "rotas": {"UTILITY": {"jogos": 20, "vitorias": 10, "sinergias": {}}},
        },
        # ADCs não precisam de linha de suporte.
        "Jinx": {"jogos": 50, "vitorias": 25, "bans": 3},
        "Caitlyn": {"jogos": 45, "vitorias": 22, "bans": 1},
    },
}


class SinergiasApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

        async def obter_campeoes():
            return [dict(c) for c in CAMPEOES]

        async def resolver_id(nome):
            return nome if any(c["id"] == nome for c in CAMPEOES) else None

        patches = [
            mock.patch.object(main, "obter_campeoes", obter_campeoes),
            mock.patch.object(main, "resolver_id", resolver_id),
            mock.patch.object(main, "carregar_estatisticas", return_value=DADOS),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_ranking_por_win_rate(self):
        dados = self.client.get("/api/sinergias").json()
        self.assertEqual(dados["corte_minimo"], 5)
        self.assertEqual(dados["fonte"], "dados")
        # Thresh+Jinx 80% primeiro; depois as de 50% (mais jogos primeiro).
        self.assertEqual(
            [(d["suporte"]["id"], d["adc"]["id"], d["win"], d["jogos"], d["confianca"])
             for d in dados["duplas"]],
            [
                ("Thresh", "Jinx", 80.0, 10, "forte"),
                ("Lulu", "Jinx", 50.0, 12, "forte"),
                ("Thresh", "Caitlyn", 50.0, 6, "moderada"),
            ],
        )
        # Lulu+Caitlyn (4 jogos) fica fora do ranking.
        self.assertNotIn(
            ("Lulu", "Caitlyn"),
            [(d["suporte"]["id"], d["adc"]["id"]) for d in dados["duplas"]],
        )
        # ADCs com duplas, ordenados por nome.
        self.assertEqual(
            [a["id"] for a in dados["adcs"]], ["Caitlyn", "Jinx"])

    def test_filtro_por_adc(self):
        dados = self.client.get("/api/sinergias?adc=Jinx").json()
        self.assertEqual(dados["adc"]["id"], "Jinx")
        self.assertEqual(
            [(d["suporte"]["id"], d["win"]) for d in dados["duplas"]],
            [("Thresh", 80.0), ("Lulu", 50.0)],
        )
        dados = self.client.get("/api/sinergias?adc=Caitlyn").json()
        self.assertEqual(
            [(d["suporte"]["id"], d["win"]) for d in dados["duplas"]],
            [("Thresh", 50.0)],
        )

    def test_adc_desconhecido_404(self):
        self.assertEqual(
            self.client.get("/api/sinergias?adc=Zed").status_code, 404)

    def test_sem_duplas(self):
        with mock.patch.object(main, "carregar_estatisticas", return_value={
                "partidas": 10, "atualizado": "2026-12-11T00:00:00", "campeoes": {}}):
            dados = self.client.get("/api/sinergias").json()
        self.assertEqual(dados["duplas"], [])
        self.assertEqual(dados["adcs"], [])
        self.assertEqual(dados["fonte"], "sem_dados")


class SinergiasFrontendTest(unittest.TestCase):
    def test_pagina_existe_com_seo_adsense_e_filtro(self):
        html = (FRONTEND / "sinergias.html").read_text(encoding="utf-8")
        self.assertIn('data-i18n="title.sinergias"', html)
        self.assertIn('data-i18n-content="sinergias.meta"', html)
        self.assertIn("pagead2.googlesyndication.com", html)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", html)
        self.assertIn('id="filtro-adc"', html)
        self.assertIn('id="lista-duplas"', html)
        js = (FRONTEND / "js" / "sinergias.js").read_text(encoding="utf-8")
        self.assertIn("/api/sinergias", js)
        self.assertIn('get("adc")', js)
        self.assertIn("sinergias.amostraBaixa", js)
        self.assertIn("urlImagemSegura", js)

    def test_paridade_i18n_sinergias(self):
        i18n = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        for chave in ["nav.sinergias", "title.sinergias", "sinergias.meta",
                      "sinergias.titulo", "sinergias.ranking",
                      "sinergias.filtroLabel", "sinergias.amostraBaixa",
                      "sinergias.aviso"]:
            self.assertIn(chave, chaves_pt)

    def test_nav_e_sitemap(self):
        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="sinergias.html" data-i18n="nav.sinergias">Sinergias</a>', index)
        sitemap = (FRONTEND / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("sinergias.html", sitemap)
        main_py = (RAIZ / "backend" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"sinergias.html"', main_py)


if __name__ == "__main__":
    unittest.main()
