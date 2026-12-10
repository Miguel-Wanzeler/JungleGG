import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402


def campeao(id_, nome):
    return {
        "id": id_, "nome": nome, "titulo": "", "classes": ["Support"],
        "icone": "", "splash": "", "habilidades": [],
    }


CAMPEOES = [
    campeao("Thresh", "Thresh"),
    campeao("Lulu", "Lulu"),
    campeao("Lucian", "Lucian"),
    campeao("LeeSin", "Lee Sin"),
]

DADOS = {
    "partidas": 100,
    "atualizado": "2026-12-08T00:00:00",
    "campeoes": {
        "Thresh": {
            "jogos": 40, "vitorias": 20, "bans": 5,
            "kills": 80, "mortes": 160, "assistencias": 320,
            "rotas": {"UTILITY": {
                "jogos": 50, "vitorias": 30,
                "kills": 100, "mortes": 100, "assistencias": 500,
                "builds": {}, "builds_partidas": 50,
                "paginas_runas": {}, "runas_partidas": 50,
                "ordens_habilidades": {"Q,W,E": 50},
                "confrontos": {"Lulu": {"jogos": 10, "vitorias": 6}},
                "sinergias": {"Lucian": {"jogos": 20, "vitorias": 12}},
                "por_lado": {"100": {
                    "jogos": 50, "vitorias": 30,
                    "metricas": {"visao_total": 3600, "wards_colocadas": 1550},
                    "amostras_metricas": {"visao_total": 50, "wards_colocadas": 50},
                }},
                "mapa_calor": {
                    "partidas": 50, "amostras": 500,
                    "movimentacao": {"1,2": 7}, "abates": {},
                },
            }},
        },
        "LeeSin": {
            "jogos": 40, "vitorias": 24, "bans": 10,
            "kills": 200, "mortes": 100, "assistencias": 200,
        },
    },
}


class SuporteApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

        async def obter_campeoes():
            return [dict(c) for c in CAMPEOES]

        async def obter_campeao(nome):
            return next((dict(c) for c in CAMPEOES if c["id"] == nome), None)

        async def resolver_id(nome):
            return nome if any(c["id"] == nome for c in CAMPEOES) else None

        async def mapa():
            return "mapa.png"

        async def versao():
            return "16.23.1"

        patches = [
            mock.patch.object(main, "obter_campeoes", obter_campeoes),
            mock.patch.object(main, "obter_campeao", obter_campeao),
            mock.patch.object(main, "resolver_id", resolver_id),
            mock.patch.object(main, "obter_mapa_summoners_rift", mapa),
            mock.patch.object(main, "obter_versao", versao),
            mock.patch.object(main, "carregar_estatisticas", return_value=DADOS),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_campeoes_padrao_identico_selva_e_suporte_separado(self):
        padrao = self.client.get("/api/campeoes").json()
        selva = self.client.get("/api/campeoes?rota=selva").json()
        self.assertEqual(padrao, selva)
        thresh_selva = next(c for c in selva if c["id"] == "Thresh")
        self.assertEqual((thresh_selva["jogos"], thresh_selva["pick"]), (40, 20.0))

        suporte = self.client.get("/api/campeoes?rota=suporte").json()
        thresh = next(c for c in suporte if c["id"] == "Thresh")
        # pick = 50/(100*2); ban geral do topo (5/100), sem duplicar.
        self.assertEqual(
            (thresh["jogos"], thresh["win"], thresh["pick"], thresh["ban"]),
            (50, 60.0, 25.0, 5.0),
        )
        lee = next(c for c in suporte if c["id"] == "LeeSin")
        self.assertEqual((lee["jogos"], lee["win"], lee["pick"]), (0, None, 0))

    def test_detalhe_suporte_sem_clear_com_metricas_e_sinergia(self):
        dados = self.client.get("/api/campeao/Thresh?rota=suporte").json()
        self.assertEqual((dados["jogos"], dados["win"], dados["pick"], dados["ban"]),
                         (50, 60.0, 25.0, 5.0))
        self.assertEqual(dados["clear"], [])
        self.assertIsNone(dados["pathing_real"])
        self.assertEqual(dados["itens_10_min"], [])
        self.assertEqual(dados["metricas_suporte"]["visao_total"], 72.0)
        self.assertEqual(dados["metricas_suporte"]["wards_colocadas"], 31.0)
        self.assertEqual(dados["sinergias"][0]["id"], "Lucian")
        self.assertEqual(dados["sinergias"][0]["win"], 60.0)
        self.assertEqual(dados["forte"][0]["id"], "Lulu")

    def test_detalhe_sem_dados_suporte_gracioso_e_padrao_selva(self):
        suporte = self.client.get("/api/campeao/LeeSin?rota=suporte").json()
        self.assertEqual(suporte["jogos"], 0)
        self.assertEqual(suporte["clear"], [])
        self.assertEqual(suporte["sinergias"], [])
        selva = self.client.get("/api/campeao/LeeSin").json()
        self.assertEqual(selva["jogos"], 40)
        self.assertTrue(selva["clear"])
        self.assertNotIn("sinergias", selva)

    def test_destaques_e_mapa_suporte(self):
        destaques = self.client.get("/api/destaques?rota=suporte").json()
        self.assertEqual(destaques["rota"], "suporte")
        self.assertEqual([c["id"] for c in destaques["campeoes"]], ["Thresh"])
        self.assertEqual(destaques["campeoes"][0]["pick"], 25.0)
        self.assertEqual(destaques["campeoes"][0]["ban"], 5.0)

        mapa = self.client.get("/api/campeao/Thresh/mapa?rota=suporte").json()
        self.assertEqual(mapa["partidas"], 50)
        self.assertEqual(len(mapa["movimentacao"]), 1)

    def test_rota_invalida_422(self):
        for url in (
            "/api/campeoes?rota=mid",
            "/api/campeao/Thresh?rota=mid",
            "/api/destaques?rota=mid",
            "/api/campeao/Thresh/mapa?rota=mid",
        ):
            self.assertEqual(self.client.get(url).status_code, 422, url)

    def test_ordem_antiga_18_soma_no_prefixo_9(self):
        # Dados antigos da selva têm ordens completas de 18; as novas são
        # prefixos de até 9. A API trunca na agregação e soma no mesmo
        # bucket, sem migração: 30 antigas + 12 novas = amostra 42.
        dados = copy.deepcopy(DADOS)
        dados["campeoes"]["LeeSin"]["ordens_habilidades"] = {
            "Q,W,E,Q,Q,R,Q,W,Q,Q,W,W,W,E,E,R,E,E": 30,
            "Q,W,E,Q,Q,R,Q,W,Q": 12,
            "W,Q,E": 5,
        }
        with mock.patch.object(main, "carregar_estatisticas", return_value=dados):
            selva = self.client.get("/api/campeao/LeeSin").json()
        self.assertEqual(
            selva["ordem_habilidades"],
            ["Q", "W", "E", "Q", "Q", "R", "Q", "W", "Q"],
        )
        self.assertEqual(selva["amostra_habilidades"], 42)
        self.assertEqual(selva["partidas_habilidades"], 47)


if __name__ == "__main__":
    unittest.main()
