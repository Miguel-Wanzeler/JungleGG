"""
COLETOR DE PARTIDAS DO JUNGLEGG

O que faz, em ordem:
  1. Pega jogadores de alto elo do Brasil (Challenger, Grandmaster, Master).
  2. Pega as partidas ranqueadas recentes de cada um.
  3. Baixa cada partida nova e conta, por campeão: jogos de jungle, vitórias,
     bans, kills, mortes, assistências, mapa e ordem de habilidades.
  4. Busca timelines novas e antigas para montar mapas e recuperar sequências.
  5. Agrega desempenho, builds e runas por lado e por jungler adversário.
  6. Salva tudo em data/estatisticas.json, que a rota /api/destaques lê.

Como rodar (dentro da pasta backend, com o ambiente virtual ativo):
    PowerShell:  $env:RIOT_API_KEY="RGAPI-sua-chave"
                 python coletor.py          (coleta até 300 partidas novas)
                 python coletor.py 1000     (coleta até 1000)

Pode rodar várias vezes: partidas já contadas são guardadas em
data/partidas_vistas.txt e nunca entram duas vezes. Timelines já processadas são
registradas em data/timelines_vistas.txt; recomendações, dados situacionais e
pathing real têm marcadores separados em data/recomendacoes_vistas.txt,
data/situacoes_vistas.txt e data/pathing_vistas.txt. O suporte (UTILITY) é
agregado em campeoes[id].rotas.UTILITY com marcador próprio
(data/suporte_vistas.txt) e backfill gradual, sem recontar a selva. Até 20 partidas antigas
por rodada são analisadas. Ordens antigas são recuperadas em lotes separados
de até 20 timelines por execução, sem duplicar as estatísticas do mapa; as
ordens do suporte têm marcador próprio (habilidades_suporte_vistas nas
estatísticas) e contam desde o nível 1, até os 9 primeiros level-ups, sem
mínimo, pois suporte quase nunca chega ao nível 18 exigido na selva. Dados
situacionais antigos também são recuperados em lotes de até 20 partidas, sem
recontar os resultados gerais. O pathing dos primeiros minutos é recuperado em
lotes de até 40 partidas antigas por execução, sem recontar outras estatísticas.
"""
import json
import os
import random
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import httpx

# ----------------------------------------------------------------------
# CONFIGURAÇÕES
# ----------------------------------------------------------------------
PLATAFORMA = "https://br1.api.riotgames.com"      # ligas e jogadores do Brasil
REGIAO = "https://americas.api.riotgames.com"     # partidas (Américas)
DDRAGON = "https://ddragon.leagueoflegends.com"
FILA = "RANKED_SOLO_5x5"
ID_FILA = 420                # 420 = ranqueada solo/duo
PAUSA = 1.25                 # segundos entre chamadas (~48 por minuto, abaixo do limite)
MAX_JOGADORES = 40           # quantos jogadores de alto elo usar por rodada
PARTIDAS_POR_JOGADOR = 10    # partidas recentes pedidas por jogador
SALVAR_A_CADA = 25           # salva o arquivo a cada X partidas (não perde nada se travar)
TAMANHO_GRADE_MAPA = 30      # resolução do mapa de calor (30 x 30 células)
LIMITE_COORDENADA_MAPA = 15000
MAX_TIMELINES_RETROATIVAS = 20  # limita chamadas extras por execução do coletor
MAX_HABILIDADES_RETROATIVAS = 20  # recupera ordens sem reprocessar mapas
MAX_SITUACOES_RETROATIVAS = 20  # cria dados por lado e matchup em lotes
MAX_SUPORTE_RETROATIVO = 20  # recupera suporte antigo sem recontar a selva
MAX_PATHING_RETROATIVO = 40  # recupera o pathing antigo sem recontar o restante
PATHING_LIMITE_MS = 390000  # primeiros 6:30 da partida
PATHING_RAIO_CAMPO = 1800  # distância máxima ao centro do campo observado
PATHING_BUCKET_TEMPO_MS = 15000  # histograma somável para calcular a mediana
MAX_BYTES_RESPOSTA = 25 * 1024 * 1024
MAX_RETRY_AFTER_SEGUNDOS = 120
_PADRAO_ID_EXTERNO = re.compile(r"[A-Za-z0-9_-]{1,128}")

# Pasta dos dados: por padrao backend/data. No Railway, DADOS_DIR aponta para
# o Volume (ex.: /app/backend/data) para os dados sobreviverem aos redeploys.
# Se a pasta estiver vazia, a semente do repo e copiada (ver _garantir_dados).
def _validar_dados_dir(valor):
    caminho = Path(valor).expanduser().resolve()
    if caminho == Path(caminho.anchor) or caminho == Path.home().resolve():
        raise RuntimeError("DADOS_DIR não pode apontar para a raiz do sistema nem para a home.")
    return caminho


PASTA_DADOS = _validar_dados_dir(
    os.environ.get("DADOS_DIR") or Path(__file__).resolve().parent / "data"
)
# A semente fica em data_seed (nunca sob o ponto de montagem do Volume,
# que esconde os arquivos da imagem naquele caminho).
PASTA_SEMENTE = Path(__file__).resolve().parent / "data_seed"
ARQUIVOS_VISTOS = ["partidas_vistas.txt", "timelines_vistas.txt", "recomendacoes_vistas.txt", "habilidades_vistas.txt", "situacoes_vistas.txt", "suporte_vistas.txt", "pathing_vistas.txt"]

def _garantir_dados():
    """Se a pasta de dados (ex.: Volume) estiver vazia, copia a semente do repo."""
    if PASTA_DADOS == PASTA_SEMENTE or ARQ_STATS.exists():
        return
    semente = PASTA_SEMENTE / "estatisticas.json"
    if not semente.exists():
        return
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(semente, ARQ_STATS)
    for nome in ARQUIVOS_VISTOS:
        origem = PASTA_SEMENTE / nome
        if origem.exists():
            shutil.copyfile(origem, PASTA_DADOS / nome)
ARQ_STATS = PASTA_DADOS / "estatisticas.json"
ARQ_VISTAS = PASTA_DADOS / "partidas_vistas.txt"
ARQ_TIMELINES = PASTA_DADOS / "timelines_vistas.txt"
ARQ_RECOMENDACOES = PASTA_DADOS / "recomendacoes_vistas.txt"
ARQ_HABILIDADES = PASTA_DADOS / "habilidades_vistas.txt"
ARQ_SITUACOES = PASTA_DADOS / "situacoes_vistas.txt"
ARQ_SUPORTE = PASTA_DADOS / "suporte_vistas.txt"
ARQ_PATHING = PASTA_DADOS / "pathing_vistas.txt"


class ChaveInvalida(Exception):
    """A Riot recusou a chave (inválida ou vencida)."""


# ----------------------------------------------------------------------
# CHAMADAS À API
# ----------------------------------------------------------------------
def _espera_retry_after(valor):
    try:
        espera = int(float(valor))
    except (TypeError, ValueError, OverflowError):
        espera = 10
    return max(0, min(espera, MAX_RETRY_AFTER_SEGUNDOS))


def _id_externo_valido(valor):
    return isinstance(valor, str) and bool(_PADRAO_ID_EXTERNO.fullmatch(valor))


def _ler_json_limitado(resposta):
    codificacao = resposta.headers.get("content-encoding", "")
    if "," in codificacao:
        return None
    tamanho = resposta.headers.get("content-length")
    if tamanho and tamanho.isdigit() and int(tamanho) > MAX_BYTES_RESPOSTA:
        return None
    corpo = bytearray()
    for trecho in resposta.iter_bytes():
        corpo.extend(trecho)
        if len(corpo) > MAX_BYTES_RESPOSTA:
            return None
    try:
        dados = json.loads(corpo)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return dados if isinstance(dados, (dict, list)) else None


def pegar(cliente, url, params=None):
    """
    GET na API da Riot, respeitando o limite de uso.
    Devolve o JSON, ou None se a partida não existir ou falhar várias vezes.
    """
    for _ in range(5):
        time.sleep(PAUSA)  # espera antes de TODA chamada, pra não estourar o limite
        espera = None
        with cliente.stream("GET", url, params=params) as resposta:
            if resposta.status_code == 200:
                return _ler_json_limitado(resposta)
            if resposta.status_code == 429:  # limite atingido: a Riot diz quanto esperar
                espera = _espera_retry_after(resposta.headers.get("Retry-After", "10"))
            elif resposta.status_code in (401, 403):
                raise ChaveInvalida("Chave inválida ou vencida (a de desenvolvimento dura 24h).")
            elif resposta.status_code == 404:
                return None
            elif resposta.status_code >= 500:  # problema do lado da Riot: tenta de novo
                espera = 5
            else:
                resposta.raise_for_status()
        if espera is not None:
            if espera > 5:
                print(f"  limite atingido, esperando {espera}s...")
            time.sleep(espera + 1)
    return None


def mapa_campeoes():
    """
    A partida traz o campeão como NÚMERO (ex: 62). O nosso site usa o id em texto
    (ex: "MonkeyKing"). O Data Dragon tem a tabela que liga um ao outro.
    """
    with httpx.Client(timeout=15) as c:
        with c.stream("GET", f"{DDRAGON}/api/versions.json") as resposta:
            resposta.raise_for_status()
            versoes = _ler_json_limitado(resposta)
        if (
            not isinstance(versoes, list)
            or not versoes
            or not isinstance(versoes[0], str)
            or not re.fullmatch(r"\d+\.\d+\.\d+", versoes[0])
        ):
            raise RuntimeError("Resposta inválida ao buscar a versão do Data Dragon.")
        versao = versoes[0]
        with c.stream(
            "GET", f"{DDRAGON}/cdn/{versao}/data/en_US/champion.json"
        ) as resposta:
            resposta.raise_for_status()
            dados = _ler_json_limitado(resposta)
    registros = dados.get("data") if isinstance(dados, dict) else None
    if not isinstance(registros, dict):
        raise RuntimeError("Resposta inválida ao buscar campeões do Data Dragon.")
    resultado = {}
    for v in registros.values():
        if not isinstance(v, dict):
            continue
        try:
            chave = int(v.get("key"))
        except (TypeError, ValueError):
            continue
        if isinstance(v.get("id"), str):
            resultado[chave] = v["id"]
    return resultado


# ----------------------------------------------------------------------
# ARQUIVOS (ler e salvar o que já foi coletado)
# ----------------------------------------------------------------------
def _somar_valores(base, semente):
    """Soma dois blocos de estatisticas, sem contar nada duas vezes no agregado.

    Como tudo aqui e contagem (jogos, vitorias, builds, runas, celulas do mapa),
    somar e o jeito certo de juntar dois conjuntos de partidas. Dicionarios
    somam chave a chave; listas (situacoes, itens) fazem uniao; textos
    (ex.: "atualizado") ficam com o mais recente.
    """
    if isinstance(base, dict) and isinstance(semente, dict):
        resultado = dict(base)
        for chave, valor in semente.items():
            resultado[chave] = (
                _somar_valores(resultado[chave], valor) if chave in resultado else valor
            )
        return resultado
    if (
        isinstance(base, (int, float))
        and isinstance(semente, (int, float))
        and not isinstance(base, bool)
        and not isinstance(semente, bool)
    ):
        return base + semente
    if isinstance(base, list) and isinstance(semente, list):
        return sorted(set(base) | set(semente))
    if isinstance(base, str) and isinstance(semente, str):
        return max(base, semente)
    return semente


def _ler_lista(caminho):
    return set(caminho.read_text(encoding="utf-8").split()) if caminho.exists() else set()


def _mesclar_semente(stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing):
    """Se a semente do repo tiver mais partidas que os dados atuais, soma os dois.

    Acontece quando o Volume ja tem dados novos (coletados depois do deploy) e
    a semente traz os dados antigos do repositorio: nenhum dos dois pode ser
    descartado. A sobreposicao (mesma partida nos dois) e descontada do total
    e as listas de partidas vistas sao unidas, entao nada e contado duas vezes.
    So roda uma vez: depois da soma, os dados atuais passam a ter mais partidas
    que a semente e a condicao nao se repete.
    """
    semente_stats = PASTA_SEMENTE / "estatisticas.json"
    if not semente_stats.exists():
        return stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing
    dados_semente = json.loads(semente_stats.read_text(encoding="utf-8"))
    if dados_semente.get("partidas", 0) <= stats.get("partidas", 0):
        return stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing
    vistas_semente = _ler_lista(PASTA_SEMENTE / "partidas_vistas.txt")
    sobreposicao = len(vistas & vistas_semente)
    total_base = stats.get("partidas", 0)
    stats = _somar_valores(stats, dados_semente)
    stats["partidas"] = total_base + dados_semente.get("partidas", 0) - sobreposicao
    stats["atualizado"] = max(
        stats.get("atualizado") or "", dados_semente.get("atualizado") or ""
    )
    vistas |= vistas_semente
    timelines |= _ler_lista(PASTA_SEMENTE / "timelines_vistas.txt")
    recomendacoes |= _ler_lista(PASTA_SEMENTE / "recomendacoes_vistas.txt")
    habilidades |= _ler_lista(PASTA_SEMENTE / "habilidades_vistas.txt")
    situacoes |= _ler_lista(PASTA_SEMENTE / "situacoes_vistas.txt")
    suporte |= _ler_lista(PASTA_SEMENTE / "suporte_vistas.txt")
    pathing |= _ler_lista(PASTA_SEMENTE / "pathing_vistas.txt")
    print(
        f"[coleta] Semente mesclada: +{dados_semente.get('partidas', 0) - sobreposicao} partidas "
        f"(sobreposicao: {sobreposicao}) — total {stats['partidas']}",
        flush=True,
    )
    return stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing


def carregar():
    _garantir_dados()
    if ARQ_STATS.exists():
        stats = json.loads(ARQ_STATS.read_text(encoding="utf-8"))
    else:
        stats = {"partidas": 0, "atualizado": None, "campeoes": {}}
    vistas = set(ARQ_VISTAS.read_text(encoding="utf-8").split()) if ARQ_VISTAS.exists() else set()
    timelines = set(ARQ_TIMELINES.read_text(encoding="utf-8").split()) if ARQ_TIMELINES.exists() else set()
    recomendacoes = (
        set(ARQ_RECOMENDACOES.read_text(encoding="utf-8").split())
        if ARQ_RECOMENDACOES.exists() else set()
    )
    habilidades = (
        set(ARQ_HABILIDADES.read_text(encoding="utf-8").split())
        if ARQ_HABILIDADES.exists() else set()
    )
    situacoes = set(stats.get("situacoes_vistas", []))
    if ARQ_SITUACOES.exists():
        situacoes.update(ARQ_SITUACOES.read_text(encoding="utf-8").split())
    suporte = set(stats.get("suporte_vistas", []))
    if ARQ_SUPORTE.exists():
        suporte.update(ARQ_SUPORTE.read_text(encoding="utf-8").split())
    # Volume antigo não tem pathing_vistas.txt: começa vazio e o backfill
    # gradual preenche o marcador sem precisar migrar os dados na mão.
    pathing = set(stats.get("pathing_vistas", []))
    if ARQ_PATHING.exists():
        pathing.update(ARQ_PATHING.read_text(encoding="utf-8").split())
    (
        stats,
        vistas,
        timelines,
        recomendacoes,
        habilidades,
        situacoes,
        suporte,
        pathing,
    ) = _mesclar_semente(
        stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing
    )
    return stats, vistas, timelines, recomendacoes, habilidades, situacoes, suporte, pathing


def _escrever_atomico(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(conteudo, encoding="utf-8")
    temporario.replace(caminho)


def salvar(
    stats,
    vistas,
    timelines,
    recomendacoes,
    habilidades,
    situacoes,
    suporte,
    pathing,
    habilidades_suporte=None,
):
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    stats["atualizado"] = datetime.now().isoformat(timespec="seconds")
    if habilidades_suporte is not None:
        stats["habilidades_suporte_vistas"] = sorted(habilidades_suporte)
    stats["situacoes_vistas"] = sorted(situacoes)
    stats["suporte_vistas"] = sorted(suporte)
    stats["pathing_vistas"] = sorted(pathing)
    stats["itens_10_min_vistas"] = sorted(set(stats.get("itens_10_min_vistas", [])))
    # Todos os arquivos são trocados atomicamente: se travar no meio, a
    # versão anterior continua íntegra.
    _escrever_atomico(ARQ_STATS, json.dumps(stats, ensure_ascii=False))
    _escrever_atomico(ARQ_VISTAS, "\n".join(sorted(vistas)))
    _escrever_atomico(ARQ_TIMELINES, "\n".join(sorted(timelines)))
    _escrever_atomico(ARQ_RECOMENDACOES, "\n".join(sorted(recomendacoes)))
    _escrever_atomico(ARQ_HABILIDADES, "\n".join(sorted(habilidades)))
    _escrever_atomico(ARQ_SITUACOES, "\n".join(sorted(situacoes)))
    _escrever_atomico(ARQ_SUPORTE, "\n".join(sorted(suporte)))
    _escrever_atomico(ARQ_PATHING, "\n".join(sorted(pathing)))


# ----------------------------------------------------------------------
# COLETA
# ----------------------------------------------------------------------
def listar_jogadores(cliente):
    """Pega os 'puuid' (identificador do jogador) de alto elo e sorteia alguns."""
    puuids = []
    for liga in ("challenger", "grandmaster", "master"):
        dados = pegar(cliente, f"{PLATAFORMA}/lol/league/v4/{liga}leagues/by-queue/{FILA}")
        for entrada in (dados or {}).get("entries", []):
            if _id_externo_valido(entrada.get("puuid")):
                puuids.append(entrada["puuid"])
        if len(puuids) >= MAX_JOGADORES * 3:
            break  # já temos jogadores de sobra, não precisa chamar a próxima liga
    if not puuids:
        print("Nenhum jogador encontrado. Confere a chave e a resposta de league-v4 no portal da Riot.")
    random.shuffle(puuids)  # sorteia pra não usar sempre os mesmos jogadores
    return puuids[:MAX_JOGADORES]


def coletar_ids(cliente, puuids, vistas, limite):
    """Lista os ids de partidas novas (que ainda não foram contadas)."""
    novos = []
    for i, puuid in enumerate(puuids, 1):
        ids = pegar(
            cliente,
            f"{REGIAO}/lol/match/v5/matches/by-puuid/{quote(puuid, safe='')}/ids",
            {"queue": ID_FILA, "type": "ranked", "start": 0, "count": PARTIDAS_POR_JOGADOR},
        ) or []
        if not isinstance(ids, list):
            ids = []
        for id_partida in ids:
            if _id_externo_valido(id_partida) and id_partida not in vistas and id_partida not in novos:
                novos.append(id_partida)
        print(f"  jogador {i}/{len(puuids)}: {len(novos)} partidas novas até agora")
        if len(novos) >= limite:
            break
    return novos[:limite]


def _adicionar_celula(contagens, posicao):
    """Incrementa a célula do mapa que contém uma posição válida."""
    if not isinstance(posicao, dict):
        return False
    x = posicao.get("x")
    y = posicao.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return False
    if not (0 <= x <= LIMITE_COORDENADA_MAPA and 0 <= y <= LIMITE_COORDENADA_MAPA):
        return False

    celula_x = min(int(x / LIMITE_COORDENADA_MAPA * TAMANHO_GRADE_MAPA), TAMANHO_GRADE_MAPA - 1)
    celula_y = min(int(y / LIMITE_COORDENADA_MAPA * TAMANHO_GRADE_MAPA), TAMANHO_GRADE_MAPA - 1)
    chave = f"{celula_x},{celula_y}"
    contagens[chave] = contagens.get(chave, 0) + 1
    return True


CENTROS_CAMPOS_AZUL = {
    "Gromp": (2100, 8400),
    "Blue": (3800, 7800),
    "Lobos": (5200, 6500),
    "Raptores": (6800, 5300),
    "Red": (7900, 4100),
    "Krugs": (8500, 2700),
}


def _campo_mais_proximo(posicao, team_id):
    """Campo do próprio lado mais próximo da posição, dentro do raio aceito."""
    if not isinstance(posicao, dict) or team_id not in (100, 200):
        return None
    x = posicao.get("x")
    y = posicao.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None
    if isinstance(x, bool) or isinstance(y, bool):
        return None

    melhor_campo = None
    melhor_distancia2 = None
    for nome, (centro_x, centro_y) in CENTROS_CAMPOS_AZUL.items():
        if team_id == 200:
            centro_x = LIMITE_COORDENADA_MAPA - centro_x
            centro_y = LIMITE_COORDENADA_MAPA - centro_y
        distancia2 = (x - centro_x) ** 2 + (y - centro_y) ** 2
        if melhor_distancia2 is None or distancia2 < melhor_distancia2:
            melhor_campo = nome
            melhor_distancia2 = distancia2
    if melhor_distancia2 is None or melhor_distancia2 > PATHING_RAIO_CAMPO ** 2:
        return None
    return melhor_campo


def _extrair_rota_pathing(participante, frames):
    """Extrai os campos observados no início da timeline de um jungler.

    A timeline traz snapshots espaçados (normalmente de minuto em minuto),
    não a posição contínua. Por isso só registramos um campo quando o farm
    da selva aumentou desde o snapshot anterior e o jungler está perto do
    centro desse campo. Não inferimos campos intermediários: se dois campos
    foram feitos entre snapshots, a sequência pode ficar parcial.
    """
    participant_id = participante.get("participantId")
    team_id = participante.get("teamId")
    if participant_id is None or team_id not in (100, 200):
        return []

    rota = []
    campos_vistos = set()
    farm_selva_anterior = None
    for frame in frames:
        timestamp = frame.get("timestamp", 0)
        if not isinstance(timestamp, (int, float)) or timestamp > PATHING_LIMITE_MS:
            continue
        participant_frames = frame.get("participantFrames", {})
        participant_frame = (
            participant_frames.get(str(participant_id))
            or participant_frames.get(participant_id)
            or {}
        )
        farm_selva = participant_frame.get("jungleMinionsKilled")
        if not isinstance(farm_selva, (int, float)) or isinstance(farm_selva, bool):
            continue

        aumentou = (
            farm_selva > 0
            if farm_selva_anterior is None
            else farm_selva > farm_selva_anterior
        )
        farm_selva_anterior = farm_selva
        if not aumentou:
            continue

        campo = _campo_mais_proximo(participant_frame.get("position"), team_id)
        if campo and campo not in campos_vistos:
            campos_vistos.add(campo)
            rota.append((campo, int(timestamp)))

    return rota if len(rota) >= 3 else []


def _linha_campeao(stats, campeao, rota="JUNGLE"):
    """Linha de estatísticas do campeão na rota.

    A selva continua no topo do campeão (formato histórico, sem migração);
    outras rotas vivem em rotas[ROTA], com o mesmo formato.
    """
    estatistica = stats["campeoes"].setdefault(
        campeao,
        {"jogos": 0, "vitorias": 0, "bans": 0, "kills": 0, "mortes": 0,
         "assistencias": 0, "confrontos": {}},
    )
    if rota == "JUNGLE":
        return estatistica
    return estatistica.setdefault("rotas", {}).setdefault(
        rota,
        {"jogos": 0, "vitorias": 0, "kills": 0, "mortes": 0,
         "assistencias": 0, "confrontos": {}},
    )


def processar_pathing(partida, timeline, stats, ids_campeao):
    """Agrega rotas iniciais observadas por campeão e lado.

    O formato é só contagens e histogramas, então a mescla da semente pode
    somar dois conjuntos sem guardar tempos brutos ilimitados:
    campeoes[id].pathing_real[lado] = {amostras, rotas: {sequência: {...}}}.
    """
    info = partida.get("info", {})
    if (
        info.get("queueId") != ID_FILA
        or info.get("gameEndedInEarlySurrender")
        or info.get("gameDuration", 0) < 300
    ):
        return 0

    frames = sorted(
        timeline.get("info", {}).get("frames", []),
        key=lambda frame: frame.get("timestamp", 0),
    )
    processados = 0
    for participante in info.get("participants", []):
        if participante.get("teamPosition") != "JUNGLE":
            continue
        campeao = ids_campeao.get(participante.get("championId"))
        team_id = participante.get("teamId")
        if not campeao or team_id not in (100, 200):
            continue

        rota = _extrair_rota_pathing(participante, frames)
        if len(rota) < 3:
            continue

        estatistica = stats["campeoes"].setdefault(
            campeao,
            {"jogos": 0, "vitorias": 0, "bans": 0, "kills": 0, "mortes": 0,
             "assistencias": 0, "confrontos": {}},
        )
        pathing = estatistica.setdefault("pathing_real", {})
        lado = pathing.setdefault(str(team_id), {"amostras": 0, "rotas": {}})
        lado["amostras"] = lado.get("amostras", 0) + 1

        chave_rota = ">".join(nome for nome, _ in rota)
        registro = lado.setdefault("rotas", {}).setdefault(
            chave_rota,
            {"jogos": 0, "vitorias": 0, "tempos": {}},
        )
        registro["jogos"] = registro.get("jogos", 0) + 1
        registro["vitorias"] = registro.get("vitorias", 0) + (
            1 if participante.get("win") else 0
        )
        tempos = registro.setdefault("tempos", {})
        for nome, tempo_ms in rota:
            bucket = str((tempo_ms // PATHING_BUCKET_TEMPO_MS) * PATHING_BUCKET_TEMPO_MS)
            histograma = tempos.setdefault(nome, {})
            histograma[bucket] = histograma.get(bucket, 0) + 1
        processados += 1
    return processados


def processar_pathing_uma_vez(
    id_partida, partida, timeline, stats, ids_campeao, pathing_vistas
):
    """Processa o pathing de uma partida no máximo uma vez."""
    if id_partida in pathing_vistas:
        return 0
    processados = processar_pathing(partida, timeline, stats, ids_campeao)
    pathing_vistas.add(id_partida)
    return processados


def processar_ordens_habilidades(partida, timeline, stats, ids_campeao, rota="JUNGLE"):
    """Conta ordens de habilidades observadas na rota.

    Na selva, só a sequência completa de 18 level-ups conta (comportamento
    histórico, sem mudar dado já publicado). No suporte, que quase nunca
    chega ao nível 18, a ordem conta desde o nível 1 com o que houver, até
    os 9 primeiros level-ups, sem mínimo — jogo curto entra com a sequência
    parcial que teve. Comprimentos diferentes caem em chaves diferentes e o
    site mostra o comprimento real da ordem mais comum.
    """
    info = partida.get("info", {})
    if (
        info.get("queueId") != ID_FILA
        or info.get("gameEndedInEarlySurrender")
        or info.get("gameDuration", 0) < 300
    ):
        return 0

    participantes = info.get("participants", [])
    campeoes_por_jogador = {}
    for participante in participantes:
        campeao = ids_campeao.get(participante.get("championId"))
        if participante.get("teamPosition") != rota or not campeao:
            continue
        campeoes_por_jogador[participante["participantId"]] = campeao
    if not campeoes_por_jogador:
        return 0

    por_jogador = {participant_id: [] for participant_id in campeoes_por_jogador}
    eventos = [
        evento
        for frame in timeline.get("info", {}).get("frames", [])
        for evento in frame.get("events", [])
    ]
    eventos.sort(key=lambda evento: evento.get("timestamp", 0))
    teclas = {1: "Q", 2: "W", 3: "E", 4: "R"}
    for evento in eventos:
        if evento.get("type") != "SKILL_LEVEL_UP":
            continue
        participant_id = evento.get("participantId")
        habilidade = teclas.get(evento.get("skillSlot"))
        if participant_id in por_jogador and habilidade:
            por_jogador[participant_id].append(habilidade)

    processados = 0
    for participant_id, ordem_habilidades in por_jogador.items():
        if rota == "UTILITY":
            if not ordem_habilidades:
                continue
            ordem_habilidades = ordem_habilidades[:9]
        elif len(ordem_habilidades) != 18:
            continue
        campeao = campeoes_por_jogador[participant_id]
        estatistica = _linha_campeao(stats, campeao, rota)
        ordens = estatistica.setdefault("ordens_habilidades", {})
        chave = ",".join(ordem_habilidades)
        ordens[chave] = ordens.get(chave, 0) + 1
        processados += 1
    return processados


def processar_habilidades_uma_vez(
    id_partida,
    partida,
    timeline,
    stats,
    ids_campeao,
    habilidades_vistas,
    habilidades_suporte_vistas,
):
    """Recupera ordens de habilidades de uma partida antiga, uma vez por rota.

    Selva e suporte têm marcadores separados: uma partida já marcada na
    selva ainda pode ganhar as ordens UTILITY (e vice-versa), sem recontar
    jogos, bans, total de partidas nem a outra rota.
    """
    selva = suporte = 0
    if id_partida not in habilidades_vistas:
        selva = processar_ordens_habilidades(
            partida, timeline, stats, ids_campeao, "JUNGLE"
        )
        habilidades_vistas.add(id_partida)
    if id_partida not in habilidades_suporte_vistas:
        suporte = processar_ordens_habilidades(
            partida, timeline, stats, ids_campeao, "UTILITY"
        )
        habilidades_suporte_vistas.add(id_partida)
    return selva, suporte


def processar_itens_10_min(partida, timeline, stats, ids_campeao):
    """Conta apenas os itens de patch da jungle comprados até os primeiros 10 minutos."""
    participantes = partida.get("info", {}).get("participants", [])
    junglers = {
        participante["participantId"]: ids_campeao[participante["championId"]]
        for participante in participantes
        if participante.get("teamPosition") == "JUNGLE"
        and ids_campeao.get(participante.get("championId"))
    }
    ids_patch_jungle = {
        "1035", "1039", "1101", "1102", "1103", "1107",
    }
    processados = 0
    for frame in timeline.get("info", {}).get("frames", []):
        for evento in frame.get("events", []):
            if (
                evento.get("type") != "ITEM_PURCHASED"
                or evento.get("timestamp", 10 ** 12) > 600000
            ):
                continue
            participante_id = evento.get("participantId")
            campeao = junglers.get(participante_id)
            item_id = str(evento.get("itemId", 0))
            if not campeao or item_id not in ids_patch_jungle:
                continue
            estatistica = stats["campeoes"].setdefault(
                campeao,
                {"jogos": 0, "vitorias": 0, "bans": 0, "kills": 0, "mortes": 0,
                 "assistencias": 0, "confrontos": {}},
            )
            patchs = estatistica.setdefault("itens_10_min", {})
            patchs[item_id] = patchs.get(item_id, 0) + 1
            processados += 1
    return processados


def processar_timeline(partida, timeline, stats, ids_campeao, rota="JUNGLE"):
    """Acumula posições e abates participados no mapa de cada jogador da rota."""
    participantes = partida.get("info", {}).get("participants", [])
    junglers = {}
    for participante in participantes:
        campeao = ids_campeao.get(participante.get("championId"))
        if participante.get("teamPosition") != rota or not campeao:
            continue
        junglers[participante["participantId"]] = participante
        estatistica = _linha_campeao(stats, campeao, rota)
        estatistica.setdefault(
            "mapa_calor",
            {"movimentacao": {}, "abates": {}, "partidas": 0, "amostras": 0},
        )
    if not junglers:
        return 0

    amostras_por_campeao = {}
    for frame in timeline.get("info", {}).get("frames", []):
        for participant_id, participant_frame in frame.get("participantFrames", {}).items():
            participante = junglers.get(int(participant_id))
            if not participante:
                continue
            campeao = ids_campeao[participante["championId"]]
            mapa = _linha_campeao(stats, campeao, rota)["mapa_calor"]
            if _adicionar_celula(mapa["movimentacao"], participant_frame.get("position")):
                amostras_por_campeao[campeao] = amostras_por_campeao.get(campeao, 0) + 1
                mapa["amostras"] += 1

    times_por_id = {p["participantId"]: p.get("teamId") for p in participantes}
    junglers_por_id = {
        participant_id: ids_campeao[participante["championId"]]
        for participant_id, participante in junglers.items()
    }
    for frame in timeline.get("info", {}).get("frames", []):
        for evento in frame.get("events", []):
            if evento.get("type") != "CHAMPION_KILL":
                continue
            envolvidos = {
                evento.get("killerId"),
                *(evento.get("assistingParticipantIds") or []),
            }
            participantes_jungler = [
                participante_id
                for participante_id in envolvidos
                if participante_id in junglers_por_id
                and times_por_id.get(participante_id) != times_por_id.get(evento.get("victimId"))
            ]
            if not participantes_jungler:
                continue
            for participante_id in participantes_jungler:
                campeao = junglers_por_id[participante_id]
                mapa = _linha_campeao(stats, campeao, rota)["mapa_calor"]
                _adicionar_celula(mapa["abates"], evento.get("position"))

    processar_ordens_habilidades(partida, timeline, stats, ids_campeao, rota)
    if rota == "JUNGLE":
        processar_itens_10_min(partida, timeline, stats, ids_campeao)

    for campeao in amostras_por_campeao:
        _linha_campeao(stats, campeao, rota)["mapa_calor"]["partidas"] += 1
    return sum(amostras_por_campeao.values())


def _registrar_builds_e_runas(estatistica, participante):
    itens = sorted({
        str(participante.get(f"item{indice}", 0))
        for indice in range(6)
        if int(participante.get(f"item{indice}", 0) or 0) > 0
    })
    if len(itens) >= 3:
        builds = estatistica.setdefault("builds", {})
        chave_build = ",".join(itens)
        builds[chave_build] = builds.get(chave_build, 0) + 1
        estatistica["builds_partidas"] = estatistica.get("builds_partidas", 0) + 1

    estilos = participante.get("perks", {}).get("styles", [])
    if len(estilos) < 2:
        return
    pagina = {
        "principal": [
            selecao.get("perk")
            for selecao in estilos[0].get("selections", [])
            if selecao.get("perk")
        ],
        "secundaria": [
            selecao.get("perk")
            for selecao in estilos[1].get("selections", [])
            if selecao.get("perk")
        ],
    }
    if not pagina["principal"] or not pagina["secundaria"]:
        return
    paginas = estatistica.setdefault("paginas_runas", {})
    chave_pagina = json.dumps(pagina, sort_keys=True, separators=(",", ":"))
    paginas[chave_pagina] = paginas.get(chave_pagina, 0) + 1
    estatistica["runas_partidas"] = estatistica.get("runas_partidas", 0) + 1


def processar_recomendacoes(partida, stats, ids_campeao, rota="JUNGLE"):
    """Conta itens finais e páginas de runas das partidas ranqueadas da rota."""
    info = partida.get("info", {})
    if (
        info.get("queueId") != ID_FILA
        or info.get("gameEndedInEarlySurrender")
        or info.get("gameDuration", 0) < 300
    ):
        return 0

    processados = 0
    for participante in info.get("participants", []):
        if participante.get("teamPosition") != rota:
            continue
        campeao = ids_campeao.get(participante.get("championId"))
        if not campeao:
            continue

        estatistica = _linha_campeao(stats, campeao, rota)
        processados += 1
        _registrar_builds_e_runas(estatistica, participante)
    return processados


def _adicionar_metrica(linha, chave, valor):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        return
    metricas = linha.setdefault("metricas", {})
    amostras = linha.setdefault("amostras_metricas", {})
    metricas[chave] = metricas.get(chave, 0) + valor
    amostras[chave] = amostras.get(chave, 0) + 1


def processar_situacoes(partida, stats, ids_campeao, rota="JUNGLE"):
    """Agrega desempenho por lado, adversário da rota, build, runas e macro."""
    info = partida.get("info", {})
    if (
        info.get("queueId") != ID_FILA
        or info.get("gameEndedInEarlySurrender")
        or info.get("gameDuration", 0) < 300
    ):
        return 0

    participantes = info.get("participants", [])
    junglers = [
        participante
        for participante in participantes
        if participante.get("teamPosition") == rota
        and ids_campeao.get(participante.get("championId"))
    ]
    kills_por_time = {}
    for participante in participantes:
        team_id = participante.get("teamId")
        kills_por_time[team_id] = (
            kills_por_time.get(team_id, 0) + participante.get("kills", 0)
        )

    duracao_minutos = max(info.get("gameDuration", 0) / 60, 1)
    objetivos_por_time = {
        time_.get("teamId"): time_.get("objectives", {})
        for time_ in info.get("teams", [])
    }
    processados = 0
    for jungler in junglers:
        team_id = jungler.get("teamId")
        if team_id not in (100, 200):
            continue
        id_campeao = ids_campeao[jungler["championId"]]
        estatistica = _linha_campeao(stats, id_campeao, rota)
        lado = str(team_id)
        por_lado = estatistica.setdefault("por_lado", {})
        linha_lado = por_lado.setdefault(lado, {
            "jogos": 0,
            "vitorias": 0,
            "builds": {},
            "paginas_runas": {},
            "metricas": {},
            "amostras_metricas": {},
            "objetivos": {},
        })
        linha_lado["jogos"] += 1
        linha_lado["vitorias"] += 1 if jungler.get("win") else 0
        _registrar_builds_e_runas(linha_lado, jungler)

        desafios = jungler.get("challenges", {})
        total_abates_time = kills_por_time.get(team_id, 0)
        if total_abates_time:
            participacao = (
                (jungler.get("kills", 0) + jungler.get("assists", 0))
                / total_abates_time
                * 100
            )
            _adicionar_metrica(linha_lado, "participacao_abates", participacao)
        _adicionar_metrica(
            linha_lado,
            "farm_por_minuto",
            (
                jungler.get("totalMinionsKilled", 0)
                + jungler.get("neutralMinionsKilled", 0)
            ) / duracao_minutos,
        )
        _adicionar_metrica(
            linha_lado,
            "ouro_por_minuto",
            jungler.get("goldEarned", 0) / duracao_minutos,
        )
        _adicionar_metrica(
            linha_lado,
            "dano_campeoes_por_minuto",
            jungler.get("totalDamageDealtToChampions", 0) / duracao_minutos,
        )
        if "visionScore" in jungler:
            _adicionar_metrica(
                linha_lado,
                "visao_por_minuto",
                jungler["visionScore"] / duracao_minutos,
            )
        for campo, chave in (
            ("wardsPlaced", "wards_colocadas"),
            ("wardsKilled", "wards_destruidas"),
        ):
            if campo in jungler:
                _adicionar_metrica(linha_lado, chave, jungler[campo])
        if rota == "UTILITY":
            for campo, chave in (
                ("visionScore", "visao_total"),
                ("detectorWardsPlaced", "wards_controle_colocadas"),
                ("visionWardsBoughtInGame", "wards_controle_compradas"),
                ("totalHealsOnTeammates", "cura_aliados"),
                ("totalDamageShieldedOnTeammates", "escudo_aliados"),
                ("totalTimeCCDealt", "tempo_cc"),
                ("timeCCingOthers", "tempo_cc_outros"),
            ):
                if campo in jungler:
                    _adicionar_metrica(linha_lado, chave, jungler[campo])
        for campo, chave in (
            ("controlWardsPlaced", "wards_controle"),
            ("enemyJungleMonsterKills", "acampamentos_inimigos"),
            ("scuttleCrabKills", "caranguejos"),
        ):
            if campo in desafios:
                _adicionar_metrica(linha_lado, chave, desafios[campo])

        objetivos = objetivos_por_time.get(team_id, {})
        acumulados = linha_lado.setdefault("objetivos", {})
        for chave, nome_riot in (
            ("dragoes", "dragon"),
            ("baroes", "baron"),
            ("arautos", "riftHerald"),
            ("void_grubs", "horde"),
            ("torres", "tower"),
        ):
            quantidade = objetivos.get(nome_riot, {}).get("kills")
            if quantidade is not None:
                acumulados[chave] = acumulados.get(chave, 0) + quantidade

        adversario = next(
            (
                outro
                for outro in junglers
                if outro.get("teamId") != team_id
            ),
            None,
        )
        if adversario:
            # championId desconhecido (campeão novo ou dado estranho) não
            # vira confronto: foi assim que nomes como 'Locke' e 'Zaahen'
            # (nomes de jogador, não de campeão) entraram nos dados antigos.
            id_adversario = ids_campeao.get(adversario["championId"])
            if not id_adversario:
                continue
            confronto = estatistica.setdefault("confrontos", {}).setdefault(
                id_adversario,
                {"jogos": 0, "vitorias": 0},
            )
            confronto_lado = confronto.setdefault("por_lado", {}).setdefault(
                lado,
                {"jogos": 0, "vitorias": 0, "builds": {}, "paginas_runas": {}},
            )
            confronto_lado["jogos"] += 1
            confronto_lado["vitorias"] += 1 if jungler.get("win") else 0
            _registrar_builds_e_runas(confronto_lado, jungler)
        processados += 1
    return processados


def _partida_valida(partida):
    info = partida.get("info", {})
    # Ignora outras filas, partidas muito curtas e remakes (ninguém jogou de verdade)
    return not (
        info.get("queueId") != ID_FILA
        or info.get("gameEndedInEarlySurrender")
        or info.get("gameDuration", 0) < 300
    )


def _processar_rota(partida, stats, ids_campeao, rota):
    """Soma jogos/KDA/confrontos dos jogadores de uma rota. Não conta bans
    nem o total de partidas: isso é da partida, não da rota."""
    info = partida.get("info", {})
    processados = 0
    for participante in info.get("participants", []):
        if participante.get("teamPosition") != rota:
            continue
        campeao = ids_campeao.get(participante.get("championId"))
        if not campeao:
            continue
        linha = _linha_campeao(stats, campeao, rota)
        linha["jogos"] = linha.get("jogos", 0) + 1
        linha["vitorias"] = linha.get("vitorias", 0) + (
            1 if participante.get("win") else 0
        )
        linha["kills"] = linha.get("kills", 0) + participante.get("kills", 0)
        linha["mortes"] = linha.get("mortes", 0) + participante.get("deaths", 0)
        linha["assistencias"] = linha.get("assistencias", 0) + participante.get("assists", 0)
        processados += 1

        confrontos = linha.setdefault("confrontos", {})
        for adversario in info.get("participants", []):
            if (
                adversario.get("teamPosition") != rota
                or adversario.get("teamId") == participante.get("teamId")
            ):
                continue
            campeao_adversario = ids_campeao.get(adversario.get("championId"))
            if not campeao_adversario:
                continue
            confronto = confrontos.setdefault(
                campeao_adversario, {"jogos": 0, "vitorias": 0}
            )
            confronto["jogos"] += 1
            confronto["vitorias"] += 1 if participante.get("win") else 0

        if rota == "UTILITY":
            # Sinergia: o ADC aliado é o BOTTOM do mesmo time.
            for aliado in info.get("participants", []):
                if (
                    aliado.get("teamPosition") != "BOTTOM"
                    or aliado.get("teamId") != participante.get("teamId")
                ):
                    continue
                campeao_adc = ids_campeao.get(aliado.get("championId"))
                if not campeao_adc:
                    continue
                sinergia = linha.setdefault("sinergias", {}).setdefault(
                    campeao_adc, {"jogos": 0, "vitorias": 0}
                )
                sinergia["jogos"] += 1
                sinergia["vitorias"] += 1 if participante.get("win") else 0
    return processados


def processar(partida, stats, ids_campeao):
    """Soma os números de UMA partida nas estatísticas. Devolve True se contou."""
    if not _partida_valida(partida):
        return False
    info = partida.get("info", {})

    # 1) Jogos de jungle: só quem terminou a partida na posição JUNGLE.
    # O suporte entra pelo processar_suporte_uma_vez, com marcador próprio,
    # para o backfill das partidas antigas não recontar a selva.
    _processar_rota(partida, stats, ids_campeao, "JUNGLE")

    # 2) Bans: cada time bane até 5 campeões (ban "vazio" vem como -1 e é
    # ignorado). Ban não tem rota: fica só no topo do campeão, sem duplicar
    # na linha de suporte.
    for time_ in info.get("teams", []):
        for ban in time_.get("bans", []):
            campeao = ids_campeao.get(ban.get("championId"))
            if campeao:
                _linha_campeao(stats, campeao)["bans"] += 1

    stats["partidas"] += 1
    return True


def processar_suporte_uma_vez(
    id_partida,
    partida,
    timeline,
    stats,
    ids_campeao,
    suporte_vistas,
    habilidades_suporte_vistas=None,
):
    """Agrega o suporte de uma partida no máximo uma vez.

    Junta jogos/confrontos/sinergia, builds/runas, situações/métricas e
    mapa/habilidades da timeline. Não mexe em bans, total de partidas nem
    na linha de selva, então serve igual para partida nova e backfill.
    """
    if id_partida in suporte_vistas:
        return 0
    suporte_vistas.add(id_partida)
    if not _partida_valida(partida):
        return 0
    processados = _processar_rota(partida, stats, ids_campeao, "UTILITY")
    processar_recomendacoes(partida, stats, ids_campeao, "UTILITY")
    processar_situacoes(partida, stats, ids_campeao, "UTILITY")
    if timeline:
        processar_timeline(partida, timeline, stats, ids_campeao, "UTILITY")
        if habilidades_suporte_vistas is not None:
            # As ordens UTILITY desta partida já entraram pela timeline:
            # marca para a recuperação retroativa não contar de novo.
            habilidades_suporte_vistas.add(id_partida)
    return processados


def main():
    try:
        limite = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    except ValueError:
        print("Limite inválido: informe um número inteiro entre 1 e 1000.")
        return
    if not 1 <= limite <= 1000:
        print("Limite inválido: informe um número inteiro entre 1 e 1000.")
        return
    chave = os.environ.get("RIOT_API_KEY") or input("Cole a chave da Riot (RGAPI-...): ").strip()

    ids_campeao = mapa_campeoes()
    (
        stats,
        vistas,
        timelines,
        recomendacoes,
        habilidades_vistas,
        situacoes_vistas,
        suporte_vistas,
        pathing_vistas,
    ) = carregar()
    # Marcador próprio das ordens UTILITY: começa vazio nos dados antigos,
    # então a recuperação retroativa preenche só as habilidades do suporte
    # das partidas já contadas, sem recontar jogos/bans/selva.
    habilidades_suporte_vistas = set(stats.get("habilidades_suporte_vistas", []))
    print(f"Já coletadas: {stats['partidas']} partidas. Meta desta rodada: até {limite} novas.")

    cliente = httpx.Client(headers={"X-Riot-Token": chave}, timeout=15)
    try:
        print("Buscando jogadores de alto elo...")
        puuids = listar_jogadores(cliente)
        print("Buscando partidas novas...")
        novos = coletar_ids(cliente, puuids, vistas, limite)

        print(
            f"Baixando {len(novos)} partidas e timelines "
            f"(cerca de {int(len(novos) * PAUSA * 2 / 60) + 1} min, mais o backfill)..."
        )
        for n, id_partida in enumerate(novos, 1):
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            vistas.add(id_partida)  # marca como vista mesmo se falhou, pra não insistir nela
            if partida:
                if processar(partida, stats, ids_campeao):
                    processar_recomendacoes(partida, stats, ids_campeao)
                    processar_situacoes(partida, stats, ids_campeao)
                    situacoes_vistas.add(id_partida)
                    recomendacoes.add(id_partida)
                    timeline = pegar(
                        cliente,
                        f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline",
                    )
                    if timeline:
                        amostras = processar_timeline(
                            partida,
                            timeline,
                            stats,
                            ids_campeao,
                        )
                        processar_pathing_uma_vez(
                            id_partida,
                            partida,
                            timeline,
                            stats,
                            ids_campeao,
                            pathing_vistas,
                        )
                        timelines.add(id_partida)
                        habilidades_vistas.add(id_partida)
                        stats.setdefault("itens_10_min_vistas", []).append(id_partida)
                        suportes = processar_suporte_uma_vez(
                            id_partida,
                            partida,
                            timeline,
                            stats,
                            ids_campeao,
                            suporte_vistas,
                            habilidades_suporte_vistas,
                        )
                        print(
                            f"  timeline : {amostras} posições de jungle, "
                            f"{suportes} suportes"
                        )
                    else:
                        print(f"  timeline indisponível; tentará novamente")
                else:
                    timelines.add(id_partida)
                    recomendacoes.add(id_partida)
                    situacoes_vistas.add(id_partida)
                    suporte_vistas.add(id_partida)
                    pathing_vistas.add(id_partida)
            else:
                timelines.add(id_partida)
                recomendacoes.add(id_partida)
                suporte_vistas.add(id_partida)
                pathing_vistas.add(id_partida)
            if n % SALVAR_A_CADA == 0:
                salvar(
                    stats,
                    vistas,
                    timelines,
                    recomendacoes,
                    habilidades_vistas,
                    situacoes_vistas,
                    suporte_vistas,
                    pathing_vistas,
                    habilidades_suporte_vistas,
                )
                print(f"  {n}/{len(novos)} baixadas, total contado: {stats['partidas']}")

        # Enriquece partidas antigas gradualmente, sem contar seus resultados duas vezes.
        pendentes = sorted(
            ((vistas - timelines) | (vistas - recomendacoes)) - set(novos)
        )[:MAX_TIMELINES_RETROATIVAS]
        if pendentes:
            print(f"Enriquecendo partidas antigas: {len(pendentes)} nesta execução...")
        for id_partida in pendentes:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            precisa_timeline = id_partida not in timelines
            precisa_recomendacao = id_partida not in recomendacoes
            if partida and precisa_recomendacao:
                total = processar_recomendacoes(partida, stats, ids_campeao)
                recomendacoes.add(id_partida)
                print(f"  recomendações antigas : {total} junglers")
            elif not partida:
                recomendacoes.add(id_partida)

            if partida and id_partida not in situacoes_vistas:
                total = processar_situacoes(partida, stats, ids_campeao)
                situacoes_vistas.add(id_partida)
                print(f"  dados por lado antigos : {total} junglers")

            if partida and precisa_timeline:
                timeline = pegar(
                    cliente,
                    f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline",
                )
                if timeline:
                    amostras = processar_timeline(partida, timeline, stats, ids_campeao)
                    processar_pathing_uma_vez(
                        id_partida,
                        partida,
                        timeline,
                        stats,
                        ids_campeao,
                        pathing_vistas,
                    )
                    print(f"  timeline antiga : {amostras} posições de jungle")
                    habilidades_vistas.add(id_partida)
                    stats.setdefault("itens_10_min_vistas", []).append(id_partida)
                else:
                    print(f"  timeline antiga indisponível")
                    continue
                timelines.add(id_partida)

        # Refaz a leitura das timelines antigas para recuperar skill orders.
        # Selva e suporte têm marcadores separados: partida antiga já marcada
        # na selva ainda entra aqui pelas ordens UTILITY que faltam (só as
        # habilidades, sem recontar jogos/bans/total).
        pendentes_habilidades = sorted(
            ((timelines - habilidades_vistas) | (vistas - habilidades_suporte_vistas))
            - set(novos)
        )[:MAX_HABILIDADES_RETROATIVAS]
        if pendentes_habilidades:
            print(
                "Recuperando ordens de habilidades de partidas antigas: "
                f"{len(pendentes_habilidades)} nesta execução..."
            )
        for id_partida in pendentes_habilidades:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            if not partida:
                print(f"  partida indisponível para recuperar habilidades")
                continue
            timeline = pegar(
                cliente,
                f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline",
            )
            if not timeline:
                print(f"  timeline indisponível para recuperar habilidades")
                continue
            ordens_selva, ordens_suporte = processar_habilidades_uma_vez(
                id_partida,
                partida,
                timeline,
                stats,
                ids_campeao,
                habilidades_vistas,
                habilidades_suporte_vistas,
            )
            processar_pathing_uma_vez(
                id_partida,
                partida,
                timeline,
                stats,
                ids_campeao,
                pathing_vistas,
            )
            print(f"  ordens antigas : {ordens_selva} selva, {ordens_suporte} suporte")

        # Recupera patches iniciais das timelines já coletadas, sem recontar mapas.
        pendentes_patch = sorted(
            (set(timelines) - set(stats.get("itens_10_min_vistas", [])))
            - set(novos)
        )[:20]
        for id_partida in pendentes_patch:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            timeline = (
                pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline")
                if partida else None
            )
            if partida and timeline:
                processados = processar_itens_10_min(
                    partida,
                    timeline,
                    stats,
                    ids_campeao,
                )
                processar_pathing_uma_vez(
                    id_partida,
                    partida,
                    timeline,
                    stats,
                    ids_campeao,
                    pathing_vistas,
                )
                stats.setdefault("itens_10_min_vistas", []).append(id_partida)
                print(f"  patch inicial antigo : {processados} compras")

        # Recupera só o pathing das timelines antigas, sem recontar mapa,
        # builds, situações ou resultados gerais já agregados.
        pendentes_pathing = sorted(
            (vistas - pathing_vistas) - set(novos)
        )[:MAX_PATHING_RETROATIVO]
        if pendentes_pathing:
            print(
                "Recuperando pathing real de partidas antigas: "
                f"{len(pendentes_pathing)} nesta execução..."
            )
        for id_partida in pendentes_pathing:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            if not partida:
                print(f"  partida indisponível para pathing")
                continue
            timeline = pegar(
                cliente,
                f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline",
            )
            if not timeline:
                print(f"  timeline indisponível para pathing")
                continue
            rotas = processar_pathing_uma_vez(
                id_partida,
                partida,
                timeline,
                stats,
                ids_campeao,
                pathing_vistas,
            )
            print(f"  pathing antigo : {rotas} rotas observadas")

        pendentes_situacoes = sorted(
            (vistas - situacoes_vistas) - set(novos)
        )[:MAX_SITUACOES_RETROATIVAS]
        if pendentes_situacoes:
            print(
                "Recuperando dados por lado e matchup de partidas antigas: "
                f"{len(pendentes_situacoes)} nesta execução..."
            )
        for id_partida in pendentes_situacoes:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            if not partida:
                print(f"  partida indisponível para situacionais: {id_partida}")
                continue
            total = processar_situacoes(partida, stats, ids_campeao)
            situacoes_vistas.add(id_partida)
            print(f"  dados por lado antigos : {total} junglers")

        # Recupera só o suporte das partidas antigas, sem recontar selva,
        # bans ou o total de partidas. Precisa da timeline para mapa e
        # habilidades entrarem junto, uma única vez.
        pendentes_suporte = sorted(
            (vistas - suporte_vistas) - set(novos)
        )[:MAX_SUPORTE_RETROATIVO]
        if pendentes_suporte:
            print(
                "Recuperando suporte de partidas antigas: "
                f"{len(pendentes_suporte)} nesta execução..."
            )
        for id_partida in pendentes_suporte:
            partida = pegar(cliente, f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}")
            if not partida:
                print(f"  partida indisponível para suporte: {id_partida}")
                continue
            timeline = pegar(
                cliente,
                f"{REGIAO}/lol/match/v5/matches/{quote(id_partida, safe='')}/timeline",
            )
            if not timeline:
                print(f"  timeline indisponível para suporte: {id_partida}")
                continue
            total = processar_suporte_uma_vez(
                id_partida,
                partida,
                timeline,
                stats,
                ids_campeao,
                suporte_vistas,
                habilidades_suporte_vistas,
            )
            print(f"  suporte antigo : {total} suportes")
        salvar(
            stats,
            vistas,
            timelines,
            recomendacoes,
            habilidades_vistas,
            situacoes_vistas,
            suporte_vistas,
            pathing_vistas,
            habilidades_suporte_vistas,
        )
    except KeyboardInterrupt:
        print("\nInterrompido. Salvando o que já foi coletado...")
    except ChaveInvalida as erro:
        print(f"\n{erro}")
    finally:
        salvar(
            stats,
            vistas,
            timelines,
            recomendacoes,
            habilidades_vistas,
            situacoes_vistas,
            suporte_vistas,
            pathing_vistas,
            habilidades_suporte_vistas,
        )  # salva sempre, mesmo se deu erro
        cliente.close()

    print(f"Pronto. Total: {stats['partidas']} partidas.")


if __name__ == "__main__":
    main()
