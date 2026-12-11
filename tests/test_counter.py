"""Comparador "Qual jungler countera X?" (/api/counter + counter.html).

Regras que este teste trava:
- Counter é quem ganha MAIS do que perde do alvo (win > 50% no confronto
  direto, com 3+ jogos). Quem perde do alvo não entra na lista.
- Piores matchups do alvo: os confrontos dele, da menor para a maior win.
- Selo de amostra: forte >= 10 jogos, moderada >= 5, baixa < 5.
- Build/runas do counter: as mais frequentes daquele counter.
- Alvo desconhecido -> 404; rota inválida -> 422.
- Frontend: busca por campeão, ?alvo= na URL, selo de amostra, SEO,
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
        "id": id_, "nome": nome, "titulo": "", "classes": ["Fighter"],
        "icone": "https://ddragon.leagueoflegends.com/icone.png",
        "splash": "", "habilidades": [],
    }


CAMPEOES = [campeao("LeeSin", "Lee Sin"), campeao("Kindred", "Kindred"),
            campeao("Shaco", "Shaco"), campeao("Rammus", "Rammus")]

DADOS = {
    "partidas": 100,
    "atualizado": "2026-12-11T00:00:00",
    "campeoes": {
        # Alvo: Lee Sin 100 jogos, 50% win. Perde para Kindred (3/10) e
        # Rammus (1/4); ganha de Shaco (5/5).
        "LeeSin": {
            "jogos": 100, "vitorias": 50, "bans": 10,
            "confrontos": {
                "Kindred": {"jogos": 10, "vitorias": 3},
                "Rammus": {"jogos": 4, "vitorias": 1},
                "Shaco": {"jogos": 5, "vitorias": 5},
            },
        },
        # Kindred ganha de Lee Sin 7/10: é counter. Tem build e runas.
        "Kindred": {
            "jogos": 80, "vitorias": 48, "bans": 2,
            "confrontos": {"LeeSin": {"jogos": 10, "vitorias": 7}},
            "builds": {"3006,3031,6676": 5, "3006,3031,3036": 2},
            "paginas_runas": {
                json.dumps({"principal": [8005], "secundaria": [8106]}): 4,
            },
        },
        # Rammus ganha de Lee Sin 3/4: é counter, mas com amostra baixa.
        "Rammus": {
            "jogos": 30, "vitorias": 15, "bans": 0,
            "confrontos": {"LeeSin": {"jogos": 4, "vitorias": 3}},
        },
        # Shaco PERDE de Lee Sin 0/5: não pode aparecer como counter.
        "Shaco": {
            "jogos": 60, "vitorias": 30, "bans": 5,
            "confrontos": {"LeeSin": {"jogos": 5, "vitorias": 0}},
        },
    },
}


class CounterApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

        async def obter_campeoes():
            return [dict(c) for c in CAMPEOES]

        async def resolver_id(nome):
            return nome if any(c["id"] == nome for c in CAMPEOES) else None

        async def obter_itens(ids):
            return [
                {"id": i, "nome": f"Item {i}", "icone": f"https://ddragon.leagueoflegends.com/item/{i}.png",
                 "no_mapa": True, "comprando": True, "vira": None,
                 "custo_total": 3000, "tags": []}
                for i in ids
            ]

        async def obter_runas(ids):
            return [
                {"id": i, "nome": f"Runa {i}",
                 "icone": f"https://ddragon.leagueoflegends.com/runa/{i}.png"}
                for i in ids
            ]

        patches = [
            mock.patch.object(main, "obter_campeoes", obter_campeoes),
            mock.patch.object(main, "resolver_id", resolver_id),
            mock.patch.object(main, "obter_itens_por_ids", obter_itens),
            mock.patch.object(main, "obter_runas_por_ids", obter_runas),
            mock.patch.object(main, "carregar_estatisticas", return_value=DADOS),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_quem_countera_lee_sin(self):
        dados = self.client.get("/api/counter?alvo=LeeSin").json()
        self.assertEqual(dados["alvo"]["id"], "LeeSin")
        self.assertEqual((dados["alvo"]["jogos"], dados["alvo"]["win"]), (100, 50.0))
        self.assertEqual(dados["corte_confronto"], 3)
        # Counters: Kindred 70% (10j, forte) e Rammus 75% (4j, baixa).
        # Shaco (0%) fica FORA — perder do alvo não é counterar.
        self.assertEqual(
            [(c["id"], c["win"], c["jogos"], c["confianca"]) for c in dados["counters"]],
            [("Rammus", 75.0, 4, "baixa"), ("Kindred", 70.0, 10, "forte")],
        )
        kindred = next(c for c in dados["counters"] if c["id"] == "Kindred")
        # Build mais frequente (5 jogos) e runas mais frequentes do counter.
        self.assertEqual([i["id"] for i in kindred["build"]], ["3006", "3031", "6676"])
        self.assertEqual([r["id"] for r in kindred["runas"]], [8005, 8106])
        self.assertEqual(kindred["runas"][0]["grupo"], "Principal")

    def test_piores_matchups_do_alvo(self):
        dados = self.client.get("/api/counter?alvo=LeeSin").json()
        # Do ponto de vista do Lee Sin: Rammus 25% (4j) é pior que Kindred 30%.
        self.assertEqual(
            [(c["id"], c["win"]) for c in dados["piores"]],
            [("Rammus", 25.0), ("Kindred", 30.0), ("Shaco", 100.0)],
        )

    def test_alvo_desconhecido_404_e_rota_invalida_422(self):
        self.assertEqual(self.client.get("/api/counter?alvo=Zed").status_code, 404)
        self.assertEqual(
            self.client.get("/api/counter?alvo=LeeSin&rota=topo").status_code, 422)
        self.assertEqual(
            self.client.get("/api/counter").status_code, 422)  # sem alvo

    def test_sem_counters_mas_com_piores(self):
        dados = self.client.get("/api/counter?alvo=Rammus").json()
        # Ninguém ganha de Rammus com 3+ jogos (Lee Sin só ganha 1/4):
        # counters vazio, mas os piores matchups dele existem (Lee Sin 75%
        # do ponto de vista do Rammus), então a fonte continua "dados".
        self.assertEqual(dados["counters"], [])
        self.assertEqual(
            [(c["id"], c["win"]) for c in dados["piores"]],
            [("LeeSin", 75.0)],
        )
        self.assertEqual(dados["fonte"], "dados")


class CounterFrontendTest(unittest.TestCase):
    def test_pagina_existe_com_seo_adsense_e_busca(self):
        html = (FRONTEND / "counter.html").read_text(encoding="utf-8")
        self.assertIn('data-i18n="title.counter"', html)
        self.assertIn('data-i18n-content="counter.meta"', html)
        self.assertIn("pagead2.googlesyndication.com", html)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", html)
        self.assertIn('id="busca-alvo"', html)
        self.assertIn('id="lista-counters"', html)
        self.assertIn('id="lista-piores"', html)
        self.assertIn('class="rota-seletor"', html)
        js = (FRONTEND / "js" / "counter.js").read_text(encoding="utf-8")
        self.assertIn("/api/counter?alvo=", js)
        self.assertIn('get("alvo")', js)
        self.assertIn("counter.amostraBaixa", js)
        self.assertIn("urlImagemSegura", js)

    def test_paridade_i18n_counter(self):
        i18n = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        for chave in ["nav.counter", "title.counter", "counter.meta",
                      "counter.titulo", "counter.quemCountera", "counter.piores",
                      "counter.buildDoCounter", "counter.amostraBaixa",
                      "counter.aviso"]:
            self.assertIn(chave, chaves_pt)

    def test_nav_e_sitemap(self):
        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="counter.html" data-i18n="nav.counter">Counter</a>', index)
        sitemap = (FRONTEND / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("counter.html", sitemap)
        main_py = (RAIZ / "backend" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"counter.html"', main_py)


if __name__ == "__main__":
    unittest.main()
