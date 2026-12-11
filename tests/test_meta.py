"""Meta da semana (/api/meta + meta.html): top picks/bans/win por rota.

Regras que este teste trava:
- win só aparece com 30+ partidas (MIN_JOGOS); abaixo disso, win=None.
- ban é geral (não muda por rota); pick/win seguem a linha da rota.
- sem amostra na rota, as listas voltam vazias (nunca inventadas).
- frontend: página existe, usa /api/meta?rota=, tem SEO (meta description),
  AdSense + Cloudflare, e todas as chaves meta.* existem em PT e EN.
"""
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
        "id": id_, "nome": nome, "titulo": "", "classes": ["Fighter"],
        "icone": "https://ddragon.leagueoflegends.com/icone.png",
        "splash": "", "habilidades": [],
    }


CAMPEOES = [campeao("LeeSin", "Lee Sin"), campeao("Kindred", "Kindred"),
            campeao("Thresh", "Thresh")]

# Lee Sin: 40 jogos selva (win 60%), 5 jogos suporte (win None, abaixo do corte).
# Kindred: 50 jogos selva (win 40%). Thresh: só suporte, 35 jogos (win ~57%).
DADOS = {
    "partidas": 100,
    "atualizado": "2026-12-11T00:00:00",
    "campeoes": {
        "LeeSin": {
            "jogos": 40, "vitorias": 24, "bans": 20,
            "rotas": {"UTILITY": {
                "jogos": 5, "vitorias": 3, "bans": 0,
            }},
        },
        "Kindred": {"jogos": 50, "vitorias": 20, "bans": 2},
        "Thresh": {
            "jogos": 0, "vitorias": 0, "bans": 30,
            "rotas": {"UTILITY": {
                "jogos": 35, "vitorias": 20,
            }},
        },
    },
}


class MetaApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

        async def obter_campeoes():
            return [dict(c) for c in CAMPEOES]

        async def versao():
            return "16.23.1"

        patches = [
            mock.patch.object(main, "obter_campeoes", obter_campeoes),
            mock.patch.object(main, "obter_versao", versao),
            mock.patch.object(main, "carregar_estatisticas", return_value=DADOS),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_selva_top_picks_bans_wins(self):
        dados = self.client.get("/api/meta").json()
        self.assertEqual(
            (dados["rota"], dados["partidas"], dados["corte_minimo"],
             dados["versao"]),
            ("selva", 100, 30, "16.23.1"),
        )
        # Picks: Kindred (50) antes de Lee Sin (40); Thresh fora (0 jogos).
        self.assertEqual([c["id"] for c in dados["picks"]], ["Kindred", "LeeSin"])
        self.assertEqual([c["jogos"] for c in dados["picks"]], [50, 40])
        # Bans: geral — Lee Sin 20% antes de Kindred 2%; Thresh nem entra
        # (0 jogos na selva), mesmo tendo 30 bans no topo.
        self.assertEqual([c["id"] for c in dados["bans"]], ["LeeSin", "Kindred"])
        self.assertEqual([c["ban"] for c in dados["bans"]], [20.0, 2.0])
        # Wins: só com 30+ jogos; Lee Sin 60% antes de Kindred 40%.
        self.assertEqual(
            [(c["id"], c["win"]) for c in dados["wins"]],
            [("LeeSin", 60.0), ("Kindred", 40.0)],
        )

    def test_suporte_usa_linha_da_rota_e_corte(self):
        dados = self.client.get("/api/meta?rota=suporte").json()
        self.assertEqual(dados["rota"], "suporte")
        # Thresh lidera picks (35) e wins (57.1%); Lee Sin tem 5 jogos:
        # aparece em picks, mas sem win (abaixo do corte de 30).
        self.assertEqual([c["id"] for c in dados["picks"]], ["Thresh", "LeeSin"])
        lee = next(c for c in dados["picks"] if c["id"] == "LeeSin")
        self.assertIsNone(lee["win"])
        self.assertEqual(
            [(c["id"], c["win"]) for c in dados["wins"]],
            [("Thresh", 57.1)],
        )
        # Ban continua geral: Lee Sin 20% > Thresh 30%? Não — Thresh tem
        # 30 bans no topo (30%), Lee Sin 20%: Thresh lidera os bans.
        self.assertEqual([c["id"] for c in dados["bans"]], ["Thresh", "LeeSin"])

    def test_rota_invalida_rejeitada(self):
        self.assertEqual(self.client.get("/api/meta?rota=topo").status_code, 422)

    def test_sem_dados_listas_vazias(self):
        with mock.patch.object(main, "carregar_estatisticas", return_value={}):
            dados = self.client.get("/api/meta").json()
        self.assertEqual((dados["picks"], dados["bans"], dados["wins"]), ([], [], []))
        self.assertEqual(dados["partidas"], 0)


class MetaFrontendTest(unittest.TestCase):
    def test_pagina_existe_com_seo_adsense_e_rota(self):
        html = (FRONTEND / "meta.html").read_text(encoding="utf-8")
        self.assertIn('data-i18n="title.meta"', html)
        self.assertIn('data-i18n-content="meta.meta"', html)
        self.assertIn("pagead2.googlesyndication.com", html)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", html)
        self.assertIn('id="lista-picks"', html)
        self.assertIn('id="lista-bans"', html)
        self.assertIn('id="lista-wins"', html)
        self.assertIn('class="rota-seletor"', html)
        js = (FRONTEND / "js" / "meta.js").read_text(encoding="utf-8")
        self.assertIn("/api/meta?rota=", js)
        self.assertIn('get("rota") === "suporte" ? "suporte" : "selva"', js)
        self.assertIn("junglegg:lang", js)
        # Nenhum texto de campeão cru no HTML: tudo escapa no JS.
        self.assertNotIn("innerHTML = lista", js.replace("el.innerHTML", ""))

    def test_paridade_i18n_meta(self):
        i18n = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        for chave in ["nav.meta", "title.meta", "meta.meta", "meta.titulo",
                      "meta.picks", "meta.bans", "meta.wins", "meta.semDados",
                      "meta.corte", "meta.fonte"]:
            self.assertIn(chave, chaves_pt)

    def test_nav_e_sitemap(self):
        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="meta.html" data-i18n="nav.meta">Meta</a>', index)
        sitemap = (FRONTEND / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("meta.html", sitemap)
        # O sitemap dinâmico também lista a página.
        main_py = (RAIZ / "backend" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"meta.html"', main_py)


if __name__ == "__main__":
    unittest.main()
