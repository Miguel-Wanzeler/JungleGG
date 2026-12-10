import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import coletor  # noqa: E402

IDS = {64: "LeeSin", 254: "Vi", 412: "Thresh", 117: "Lulu", 236: "Lucian", 222: "Jinx"}


def participante(pid, champ, team, pos, win, **extra):
    base = {
        "participantId": pid,
        "championId": champ,
        "teamId": team,
        "teamPosition": pos,
        "win": win,
        "kills": 1,
        "deaths": 2,
        "assists": 10,
        "totalMinionsKilled": 30,
        "neutralMinionsKilled": 0,
        "goldEarned": 9000,
        "totalDamageDealtToChampions": 12000,
        "visionScore": 72,
        "wardsPlaced": 31,
        "wardsKilled": 8,
        "detectorWardsPlaced": 4,
        "visionWardsBoughtInGame": 5,
        "totalHealsOnTeammates": 1000,
        "totalDamageShieldedOnTeammates": 2000,
        "totalTimeCCDealt": 38,
        "timeCCingOthers": 30,
        "item0": 3865,
        "item1": 3117,
        "item2": 3109,
        "item3": 0,
        "item4": 0,
        "item5": 0,
        "perks": {
            "styles": [
                {"selections": [{"perk": 8439}, {"perk": 8446}]},
                {"selections": [{"perk": 8304}, {"perk": 8347}]},
            ]
        },
        "challenges": {"controlWardsPlaced": 4},
    }
    base.update(extra)
    return base


def partida():
    return {
        "info": {
            "queueId": coletor.ID_FILA,
            "gameDuration": 1800,
            "gameEndedInEarlySurrender": False,
            "participants": [
                participante(1, 64, 100, "JUNGLE", True),
                participante(2, 254, 200, "JUNGLE", False),
                participante(3, 412, 100, "UTILITY", True),
                participante(4, 117, 200, "UTILITY", False),
                participante(5, 236, 100, "BOTTOM", True),
                participante(6, 222, 200, "BOTTOM", False),
            ],
            "teams": [
                {"teamId": 100, "bans": [{"championId": 412}], "objectives": {}},
                {"teamId": 200, "bans": [{"championId": -1}], "objectives": {}},
            ],
        }
    }


def timeline(slots=None, pid=3):
    if slots is None:
        slots = [1, 2, 3] + [1] * 15
    eventos = [
        {"type": "SKILL_LEVEL_UP", "participantId": pid, "skillSlot": slot, "timestamp": i * 1000}
        for i, slot in enumerate(slots)
    ]
    return {
        "info": {
            "frames": [
                {
                    "timestamp": 60000,
                    "participantFrames": {
                        "3": {"position": {"x": 12000, "y": 3000}},
                        "4": {"position": {"x": 13000, "y": 2000}},
                    },
                    "events": eventos,
                }
            ]
        }
    }


def stats_vazias():
    return {"partidas": 0, "atualizado": None, "campeoes": {}}


class SuporteColetorTest(unittest.TestCase):
    def test_separa_rotas_ban_confronto_sinergia_e_metricas(self):
        stats = stats_vazias()
        self.assertTrue(coletor.processar(partida(), stats, IDS))
        vistas = set()
        total = coletor.processar_suporte_uma_vez(
            "BR1_1", partida(), timeline(), stats, IDS, vistas
        )
        self.assertEqual(total, 2)
        self.assertEqual(stats["partidas"], 1)

        # Selva no topo, suporte em rotas.UTILITY, sem misturar.
        self.assertEqual(stats["campeoes"]["LeeSin"]["jogos"], 1)
        self.assertNotIn("rotas", stats["campeoes"]["LeeSin"])
        thresh = stats["campeoes"]["Thresh"]
        self.assertEqual(thresh["jogos"], 0)  # topo é a linha de selva
        suporte = thresh["rotas"]["UTILITY"]
        self.assertEqual(suporte["jogos"], 1)
        self.assertEqual(suporte["vitorias"], 1)
        self.assertEqual(suporte["assistencias"], 10)

        # Ban é geral: só no topo, nunca duplicado na linha de suporte.
        self.assertEqual(thresh["bans"], 1)
        self.assertNotIn("bans", suporte)

        # Confronto suporte x suporte e sinergia com o ADC aliado.
        confronto = suporte["confrontos"]["Lulu"]
        self.assertEqual((confronto["jogos"], confronto["vitorias"]), (1, 1))
        self.assertEqual(suporte["sinergias"]["Lucian"], {"jogos": 1, "vitorias": 1})

        # Builds/runas/habilidades/mapa também caem na linha de suporte.
        self.assertEqual(suporte["builds_partidas"], 1)
        self.assertEqual(suporte["runas_partidas"], 1)
        self.assertEqual(len(suporte["ordens_habilidades"]), 1)
        self.assertEqual(suporte["mapa_calor"]["partidas"], 1)

        # Métricas próprias de suporte por lado.
        metricas = suporte["por_lado"]["100"]["metricas"]
        self.assertEqual(metricas["visao_total"], 72)
        self.assertEqual(metricas["wards_colocadas"], 31)
        self.assertEqual(metricas["wards_controle_colocadas"], 4)
        self.assertEqual(metricas["wards_controle_compradas"], 5)
        self.assertEqual(metricas["cura_aliados"], 1000)
        self.assertEqual(metricas["escudo_aliados"], 2000)
        self.assertEqual(metricas["tempo_cc"], 38)

    def test_backfill_nao_reconta_suporte_nem_selva(self):
        stats = stats_vazias()
        coletor.processar(partida(), stats, IDS)
        vistas = set()
        coletor.processar_suporte_uma_vez("BR1_1", partida(), timeline(), stats, IDS, vistas)
        # Segunda chamada (backfill repetido) não conta nada de novo.
        total = coletor.processar_suporte_uma_vez(
            "BR1_1", partida(), timeline(), stats, IDS, vistas
        )
        self.assertEqual(total, 0)
        self.assertEqual(stats["partidas"], 1)
        self.assertEqual(stats["campeoes"]["LeeSin"]["jogos"], 1)
        self.assertEqual(stats["campeoes"]["Thresh"]["rotas"]["UTILITY"]["jogos"], 1)
        self.assertEqual(stats["campeoes"]["Thresh"]["bans"], 1)

    def test_duas_rotas_contam_desde_nivel_1_sem_minimo(self):
        # Suporte com 12 level-ups (não chegou ao 18): conta os 9 primeiros.
        stats = stats_vazias()
        slots = [1, 2, 3, 1, 1, 4, 1, 2, 1, 2, 4, 2]
        total = coletor.processar_ordens_habilidades(
            partida(), timeline(slots, pid=3), stats, IDS, "UTILITY"
        )
        self.assertEqual(total, 1)
        ordens = stats["campeoes"]["Thresh"]["rotas"]["UTILITY"]["ordens_habilidades"]
        self.assertEqual(ordens, {"Q,W,E,Q,Q,R,Q,W,Q": 1})

        # Suporte com poucos level-ups conta desde o nível 1, sem mínimo:
        # jogo curto entra com a sequência parcial que teve.
        stats = stats_vazias()
        total = coletor.processar_ordens_habilidades(
            partida(), timeline(slots[:3], pid=3), stats, IDS, "UTILITY"
        )
        self.assertEqual(total, 1)
        ordens = stats["campeoes"]["Thresh"]["rotas"]["UTILITY"]["ordens_habilidades"]
        self.assertEqual(ordens, {"Q,W,E": 1})

        # Selva idem: 12 level-ups viram prefixo-9, sem exigir nível 18.
        stats = stats_vazias()
        total = coletor.processar_ordens_habilidades(
            partida(), timeline(slots, pid=1), stats, IDS, "JUNGLE"
        )
        self.assertEqual(total, 1)
        ordens = stats["campeoes"]["LeeSin"]["ordens_habilidades"]
        self.assertEqual(ordens, {"Q,W,E,Q,Q,R,Q,W,Q": 1})

        # Selva com poucos level-ups também conta desde o nível 1.
        stats = stats_vazias()
        total = coletor.processar_ordens_habilidades(
            partida(), timeline(slots[:3], pid=1), stats, IDS, "JUNGLE"
        )
        self.assertEqual(total, 1)
        ordens = stats["campeoes"]["LeeSin"]["ordens_habilidades"]
        self.assertEqual(ordens, {"Q,W,E": 1})

    def test_retroativa_utility_nao_duplica_selva_nem_jogos(self):
        stats = stats_vazias()
        coletor.processar(partida(), stats, IDS)
        vistas = set()
        coletor.processar_suporte_uma_vez(
            "BR1_1", partida(), timeline(), stats, IDS, vistas
        )
        # Partida antiga já marcada na selva, ainda sem marcador de suporte:
        # a recuperação entra só pelas ordens UTILITY.
        habilidades_vistas = {"BR1_1"}
        habilidades_suporte_vistas = set()
        slots = [1, 2, 3, 1, 1, 4, 1, 2, 1, 2, 4, 2]
        selva, suporte = coletor.processar_habilidades_uma_vez(
            "BR1_1",
            partida(),
            timeline(slots, pid=3),
            stats,
            IDS,
            habilidades_vistas,
            habilidades_suporte_vistas,
        )
        self.assertEqual((selva, suporte), (0, 1))
        self.assertEqual(stats["partidas"], 1)
        self.assertEqual(stats["campeoes"]["LeeSin"]["jogos"], 1)
        self.assertNotIn("ordens_habilidades", stats["campeoes"]["LeeSin"])
        self.assertEqual(stats["campeoes"]["Thresh"]["bans"], 1)
        self.assertEqual(
            stats["campeoes"]["Thresh"]["rotas"]["UTILITY"]["jogos"], 1
        )

        # Segunda passada não conta nada de novo.
        selva, suporte = coletor.processar_habilidades_uma_vez(
            "BR1_1",
            partida(),
            timeline(slots, pid=3),
            stats,
            IDS,
            habilidades_vistas,
            habilidades_suporte_vistas,
        )
        self.assertEqual((selva, suporte), (0, 0))

    def test_suporte_uma_vez_marca_habilidades_suporte(self):
        stats = stats_vazias()
        marcador = set()
        coletor.processar_suporte_uma_vez(
            "BR1_1", partida(), timeline(), stats, IDS, set(), marcador
        )
        self.assertEqual(marcador, {"BR1_1"})

    def test_mescla_semente_soma_rotas_utility_e_marcador(self):
        with tempfile.TemporaryDirectory() as tmp:
            semente = Path(tmp)
            (semente / "estatisticas.json").write_text(
                json.dumps(
                    {
                        "partidas": 2,
                        "atualizado": None,
                        "campeoes": {
                            "Thresh": {
                                "jogos": 0,
                                "bans": 1,
                                "rotas": {"UTILITY": {"jogos": 2, "vitorias": 1}},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            (semente / "partidas_vistas.txt").write_text("a b", encoding="utf-8")
            (semente / "suporte_vistas.txt").write_text("b", encoding="utf-8")
            base = stats_vazias()
            base["partidas"] = 1
            base["campeoes"]["Thresh"] = {
                "jogos": 0,
                "bans": 0,
                "rotas": {"UTILITY": {"jogos": 1, "vitorias": 1}},
            }
            with mock.patch.object(coletor, "PASTA_SEMENTE", semente):
                resultado = coletor._mesclar_semente(
                    base, {"a"}, set(), set(), set(), set(), {"a"}, set()
                )
            stats, suporte = resultado[0], resultado[6]
            self.assertEqual(
                stats["campeoes"]["Thresh"]["rotas"]["UTILITY"]["jogos"], 3
            )
            self.assertEqual(suporte, {"a", "b"})


if __name__ == "__main__":
    unittest.main()
