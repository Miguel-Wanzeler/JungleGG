"""Guia "Primeiros 10 minutos" (/api/guia-10min + guia-10min.html).

Regras que este teste trava:
- O guia junta 3 dados já coletados: clear estimado, itens até 10 min e
  ordem de habilidades mais comum (prefixo de até 9 níveis, desde o 1).
- Clear é ESTIMADO por perfil (Lee Sin começa no Red, 0:38), não média.
- Na rota suporte não há clear nem itens de 10 min: voltam vazios, e a
  ordem de habilidades continua valendo.
- O refactor de _clear_estimado não muda /api/campeao (mesmo clear).
- Campeão desconhecido -> 404; rota inválida -> 422.
- Frontend: checklist com checkboxes salvos só no navegador, aviso de
  "padrão observado", SEO, AdSense, paridade i18n PT/EN.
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


def campeao(id_, nome, classes=None):
    return {
        "id": id_, "nome": nome, "titulo": "", "classes": classes or ["Fighter"],
        "icone": "https://ddragon.leagueoflegends.com/icone.png",
        "splash": "", "habilidades": [
            {"tecla": "Q", "nome": "Onda Sônica", "icone": "https://ddragon/q.png"},
            {"tecla": "W", "nome": "Protetor", "icone": "https://ddragon/w.png"},
            {"tecla": "E", "nome": "Tempestade", "icone": "https://ddragon/e.png"},
            {"tecla": "R", "nome": "Fúria do Dragão", "icone": "https://ddragon/r.png"},
        ],
    }


CAMPEOES = [campeao("LeeSin", "Lee Sin"), campeao("Thresh", "Thresh", ["Support"])]

DADOS = {
    "partidas": 100,
    "atualizado": "2026-12-11T00:00:00",
    "campeoes": {
        "LeeSin": {
            "jogos": 100, "vitorias": 50, "bans": 10,
            "kills": 500, "mortes": 400, "assistencias": 600,
            "itens_10_min": {"1101": 21, "1102": 6},
            "ordens_habilidades": {
                "W,Q,E,Q,Q,R,Q,E,Q": 9,
                "Q,W,E,Q,Q,R,Q,W,Q": 5,
            },
            "rotas": {"UTILITY": {
                "jogos": 5, "vitorias": 3,
                "ordens_habilidades": {"Q,W,E": 5},
            }},
        },
    },
}


class GuiaApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

        async def obter_campeao(nome):
            return next((dict(c) for c in CAMPEOES if c["id"] == nome), None)

        async def obter_campeoes():
            return [dict(c) for c in CAMPEOES]

        async def obter_itens(ids):
            return [
                {"id": i, "nome": f"Item {i}", "icone": f"https://ddragon/item/{i}.png",
                 "no_mapa": True, "comprando": True}
                for i in ids
            ]

        async def obter_runas(ids):
            return []

        patches = [
            mock.patch.object(main, "obter_campeao", obter_campeao),
            mock.patch.object(main, "obter_campeoes", obter_campeoes),
            mock.patch.object(main, "obter_itens_por_ids", obter_itens),
            mock.patch.object(main, "obter_runas_por_ids", obter_runas),
            mock.patch.object(main, "carregar_estatisticas", return_value=DADOS),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_guia_lee_sin_selva(self):
        dados = self.client.get("/api/guia-10min/LeeSin").json()
        self.assertEqual((dados["id"], dados["jogos"], dados["win"]), ("LeeSin", 100, 50.0))
        # Clear estimado do perfil Lee Sin: Red 0:38 primeiro.
        self.assertEqual(
            [(c["nome"], c["tempo"]) for c in dados["clear"]],
            [("Red", "0:38"), ("Krugs", "1:23"), ("Raptores", "2:08"),
             ("Lobos", "2:50"), ("Blue", "3:32"), ("Gromp", "4:10")],
        )
        # Itens até 10 min: 1101 em 21/27 = 77.8%; 1102 em 6/27 = 22.2%.
        self.assertEqual(
            [(e["itens"][0]["id"], e["jogos"], e["percentual"])
             for e in dados["itens_10_min"]],
            [("1101", 21, 77.8), ("1102", 6, 22.2)],
        )
        self.assertEqual(dados["amostra_itens_10_min"], 27)
        # Ordem mais comum (9 níveis) e amostras.
        self.assertEqual(dados["ordem_habilidades"],
                         ["W", "Q", "E", "Q", "Q", "R", "Q", "E", "Q"])
        self.assertEqual(
            (dados["amostra_habilidades"], dados["partidas_habilidades"]),
            (9, 14),
        )
        self.assertEqual(dados["fonte"], "dados")

    def test_suporte_sem_clear_nem_itens_mas_com_ordem(self):
        dados = self.client.get("/api/guia-10min/LeeSin?rota=suporte").json()
        self.assertEqual((dados["clear"], dados["itens_10_min"]), ([], []))
        self.assertEqual(dados["ordem_habilidades"], ["Q", "W", "E"])
        self.assertEqual(dados["amostra_habilidades"], 5)

    def test_campeao_desconhecido_404_e_rota_invalida_422(self):
        self.assertEqual(self.client.get("/api/guia-10min/Zed").status_code, 404)
        self.assertEqual(
            self.client.get("/api/guia-10min/LeeSin?rota=topo").status_code, 422)

    def test_refactor_nao_muda_clear_de_api_campeao(self):
        # _clear_estimado saiu de dentro de detalhar_campeao: o clear
        # devolvido por /api/campeao continua o mesmo perfil Lee Sin.
        dados = self.client.get("/api/campeao/LeeSin").json()
        self.assertEqual(
            [(c["nome"], c["tempo"]) for c in dados["clear"]],
            [("Red", "0:38"), ("Krugs", "1:23"), ("Raptores", "2:08"),
             ("Lobos", "2:50"), ("Blue", "3:32"), ("Gromp", "4:10")],
        )
        self.assertEqual(dados["ordem_habilidades"],
                         ["W", "Q", "E", "Q", "Q", "R", "Q", "E", "Q"])


class GuiaFrontendTest(unittest.TestCase):
    def test_pagina_existe_com_seo_adsense_e_checklist(self):
        html = (FRONTEND / "guia-10min.html").read_text(encoding="utf-8")
        self.assertIn('data-i18n="title.guia"', html)
        self.assertIn('data-i18n-content="guia.meta"', html)
        self.assertIn("pagead2.googlesyndication.com", html)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", html)
        self.assertIn('id="lista-passos"', html)
        self.assertIn('id="busca-guia"', html)
        self.assertIn('class="rota-seletor"', html)
        js = (FRONTEND / "js" / "guia-10min.js").read_text(encoding="utf-8")
        self.assertIn("/api/guia-10min/", js)
        self.assertIn("type=\"checkbox\"", js)
        self.assertIn("junglegg-guia-10min-", js)
        self.assertIn("localStorage", js)
        self.assertIn("guia.observado", js)
        self.assertIn("guia.aviso", html)

    def test_paridade_i18n_guia(self):
        i18n = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        for chave in ["nav.guia", "title.guia", "guia.meta", "guia.titulo",
                      "guia.passoClear", "guia.passoItens",
                      "guia.passoHabilidades", "guia.aviso", "guia.progresso"]:
            self.assertIn(chave, chaves_pt)

    def test_nav_e_sitemap(self):
        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="guia-10min.html" data-i18n="nav.guia">Guia 10 min</a>', index)
        sitemap = (FRONTEND / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("guia-10min.html", sitemap)
        main_py = (RAIZ / "backend" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"guia-10min.html"', main_py)


if __name__ == "__main__":
    unittest.main()
