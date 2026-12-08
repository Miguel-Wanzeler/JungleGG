import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import coletor  # noqa: E402
import main  # noqa: E402


IDS_CAMPEAO = {64: "LeeSin", 104: "Graves"}


def partida():
    return {
        "info": {
            "queueId": coletor.ID_FILA,
            "gameDuration": 1800,
            "gameEndedInEarlySurrender": False,
            "participants": [
                {
                    "participantId": 1,
                    "championId": 64,
                    "teamId": 100,
                    "teamPosition": "JUNGLE",
                    "win": True,
                },
                {
                    "participantId": 6,
                    "championId": 104,
                    "teamId": 200,
                    "teamPosition": "JUNGLE",
                    "win": False,
                },
            ],
        }
    }


def timeline(azul, vermelho):
    """Monta frames de minuto em minuto a partir de (posição, farm da selva)."""
    frames = []
    for indice in range(max(len(azul), len(vermelho))):
        participant_frames = {}
        if indice < len(azul):
            (x, y), farm = azul[indice]
            participant_frames["1"] = {
                "position": {"x": x, "y": y},
                "jungleMinionsKilled": farm,
            }
        if indice < len(vermelho):
            (x, y), farm = vermelho[indice]
            participant_frames["6"] = {
                "position": {"x": x, "y": y},
                "jungleMinionsKilled": farm,
            }
        frames.append(
            {
                "timestamp": indice * 60000,
                "participantFrames": participant_frames,
                "events": [],
            }
        )
    return {"info": {"frames": frames}}


def stats_vazias():
    return {"partidas": 1, "atualizado": None, "campeoes": {}}


class ExtracaoPathingTest(unittest.TestCase):
    def test_extrai_rotas_azul_e_vermelha(self):
        dados = timeline(
            azul=[
                ((7000, 3000), 0),
                ((7900, 4100), 1),   # Red
                ((8500, 2700), 2),   # Krugs
                ((6800, 5300), 3),   # Raptores
                ((5200, 6500), 4),   # Lobos
            ],
            vermelho=[
                ((8000, 12000), 0),
                ((11200, 7200), 1),  # Blue espelhado
                ((12900, 6600), 2),  # Gromp espelhado
                ((9800, 8500), 3),   # Lobos espelhado
                ((8200, 9700), 4),   # Raptores espelhado
            ],
        )
        stats = stats_vazias()

        processados = coletor.processar_pathing(
            partida(), dados, stats, IDS_CAMPEAO
        )

        self.assertEqual(processados, 2)
        azul = stats["campeoes"]["LeeSin"]["pathing_real"]["100"]
        self.assertEqual(azul["amostras"], 1)
        rota_azul = azul["rotas"]["Red>Krugs>Raptores>Lobos"]
        self.assertEqual(rota_azul["jogos"], 1)
        self.assertEqual(rota_azul["vitorias"], 1)
        self.assertEqual(rota_azul["tempos"]["Red"], {"60000": 1})

        vermelho = stats["campeoes"]["Graves"]["pathing_real"]["200"]
        self.assertEqual(vermelho["amostras"], 1)
        rota_vermelha = vermelho["rotas"]["Blue>Gromp>Lobos>Raptores"]
        self.assertEqual(rota_vermelha["jogos"], 1)
        self.assertEqual(rota_vermelha["vitorias"], 0)

    def test_rota_com_menos_de_tres_campos_nao_conta(self):
        dados = timeline(
            azul=[
                ((7000, 3000), 0),
                ((7900, 4100), 1),
                ((8500, 2700), 2),
                ((7000, 7000), 2),
            ],
            vermelho=[((8000, 12000), 0)],
        )
        stats = stats_vazias()

        processados = coletor.processar_pathing(
            partida(), dados, stats, IDS_CAMPEAO
        )

        self.assertEqual(processados, 0)
        self.assertNotIn("LeeSin", stats["campeoes"])

    def test_marcador_evita_dupla_contagem(self):
        dados = timeline(
            azul=[
                ((7000, 3000), 0),
                ((7900, 4100), 1),
                ((8500, 2700), 2),
                ((6800, 5300), 3),
            ],
            vermelho=[((8000, 12000), 0)],
        )
        stats = stats_vazias()
        marcadores = set()

        primeiro = coletor.processar_pathing_uma_vez(
            "BR1_1", partida(), dados, stats, IDS_CAMPEAO, marcadores
        )
        segundo = coletor.processar_pathing_uma_vez(
            "BR1_1", partida(), dados, stats, IDS_CAMPEAO, marcadores
        )

        self.assertEqual(primeiro, 1)
        self.assertEqual(segundo, 0)
        self.assertEqual(marcadores, {"BR1_1"})
        azul = stats["campeoes"]["LeeSin"]["pathing_real"]["100"]
        self.assertEqual(azul["amostras"], 1)
        self.assertEqual(azul["rotas"]["Red>Krugs>Raptores"]["jogos"], 1)


class MarcadorPathingTest(unittest.TestCase):
    def test_volume_antigo_sem_marcador_e_salvar_carregar(self):
        with tempfile.TemporaryDirectory() as tmp:
            dados_dir = Path(tmp) / "dados"
            semente_dir = Path(tmp) / "semente"
            dados_dir.mkdir()
            semente_dir.mkdir()
            (dados_dir / "estatisticas.json").write_text(
                json.dumps(stats_vazias()), encoding="utf-8"
            )

            with mock.patch.multiple(
                coletor,
                PASTA_DADOS=dados_dir,
                PASTA_SEMENTE=semente_dir,
                ARQ_STATS=dados_dir / "estatisticas.json",
                ARQ_VISTAS=dados_dir / "partidas_vistas.txt",
                ARQ_TIMELINES=dados_dir / "timelines_vistas.txt",
                ARQ_RECOMENDACOES=dados_dir / "recomendacoes_vistas.txt",
                ARQ_HABILIDADES=dados_dir / "habilidades_vistas.txt",
                ARQ_SITUACOES=dados_dir / "situacoes_vistas.txt",
                ARQ_SUPORTE=dados_dir / "suporte_vistas.txt",
                ARQ_PATHING=dados_dir / "pathing_vistas.txt",
            ):
                carregado = coletor.carregar()
                self.assertEqual(carregado[-1], set())

                stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, _ = carregado
                coletor.salvar(
                    stats,
                    vistas,
                    timelines,
                    recomendacoes,
                    habilidades,
                    situacoes,
                    suporte,
                    {"BR1_1"},
                )
                self.assertEqual(
                    (dados_dir / "pathing_vistas.txt").read_text(encoding="utf-8"),
                    "BR1_1",
                )
                self.assertEqual(coletor.carregar()[-1], {"BR1_1"})

    def test_mescla_semente_une_marcador_pathing(self):
        with tempfile.TemporaryDirectory() as tmp:
            semente_dir = Path(tmp)
            (semente_dir / "estatisticas.json").write_text(
                json.dumps({"partidas": 2, "atualizado": None, "campeoes": {}}),
                encoding="utf-8",
            )
            (semente_dir / "partidas_vistas.txt").write_text("a b", encoding="utf-8")
            (semente_dir / "pathing_vistas.txt").write_text("BR1_seed", encoding="utf-8")

            with mock.patch.object(coletor, "PASTA_SEMENTE", semente_dir):
                resultado = coletor._mesclar_semente(
                    stats_vazias(),
                    {"a"},
                    set(),
                    set(),
                    set(),
                    set(),
                    set(),
                    {"BR1_old"},
                )

            self.assertEqual(resultado[-1], {"BR1_old", "BR1_seed"})


class ApiPathingTest(unittest.TestCase):
    def test_mediana_histograma(self):
        self.assertEqual(
            main._mediana_histograma({"60000": 1, "90000": 1}),
            67500,
        )
        self.assertEqual(
            main._mediana_histograma({"60000": 1, "90000": 2}),
            97500,
        )
        self.assertIsNone(main._mediana_histograma({}))

    def test_formata_principal_frequencia_win_e_alternativas(self):
        stats = {
            "pathing_real": {
                "100": {
                    "amostras": 12,
                    "rotas": {
                        "Red>Krugs>Raptores": {
                            "jogos": 6,
                            "vitorias": 4,
                            "tempos": {
                                "Red": {"60000": 6},
                                "Krugs": {"120000": 6},
                                "Raptores": {"180000": 6},
                            },
                        },
                        "Blue>Gromp>Lobos": {
                            "jogos": 5,
                            "vitorias": 2,
                            "tempos": {
                                "Blue": {"60000": 5},
                                "Gromp": {"120000": 5},
                                "Lobos": {"180000": 5},
                            },
                        },
                    },
                }
            }
        }

        resultado = main._formatar_pathing_real(stats)

        azul = resultado["100"]
        self.assertTrue(azul["utilizavel"])
        self.assertEqual(azul["amostras"], 12)
        principal = azul["rota_principal"]
        self.assertEqual(
            [passo["nome"] for passo in principal["passos"]],
            ["Red", "Krugs", "Raptores"],
        )
        self.assertEqual(principal["passos"][0]["tempo_ms"], 67500)
        self.assertEqual(principal["passos"][0]["tempo"], "1:08")
        self.assertEqual(principal["frequencia"], 50.0)
        self.assertEqual(principal["win"], 66.7)
        self.assertEqual(len(azul["alternativas"]), 2)
        self.assertEqual(resultado["200"]["amostras"], 0)
        self.assertFalse(resultado["200"]["utilizavel"])

    def test_amostra_insuficiente_usa_fallback(self):
        stats = {
            "pathing_real": {
                "100": {
                    "amostras": 9,
                    "rotas": {
                        "Red>Krugs>Raptores": {
                            "jogos": 9,
                            "vitorias": 9,
                            "tempos": {
                                "Red": {"60000": 9},
                                "Krugs": {"120000": 9},
                                "Raptores": {"180000": 9},
                            },
                        }
                    },
                }
            }
        }

        azul = main._formatar_pathing_real(stats)["100"]

        self.assertEqual(azul["amostras"], 9)
        self.assertFalse(azul["utilizavel"])
        self.assertIsNone(azul["rota_principal"])
        self.assertEqual(azul["alternativas"], [])


if __name__ == "__main__":
    unittest.main()
