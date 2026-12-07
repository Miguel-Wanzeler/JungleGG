import asyncio
import json
import re
import time
from urllib.parse import quote, urlparse

import httpx  # biblioteca pra fazer chamadas HTTP (pedir dados de outro site)

# Endereço base do Data Dragon, a "pasta pública" da Riot com dados e imagens
BASE = "https://ddragon.leagueoflegends.com"
_HOST_PERMITIDO = urlparse(BASE).hostname

# Idioma dos textos (nomes, descrições). pt_BR = português do Brasil
IDIOMA = "pt_BR"

# Quanto tempo guardamos cada resultado em memória antes de buscar de novo
CACHE_SEGUNDOS = 3600  # 1 hora
MAX_BYTES_RESPOSTA = 10 * 1024 * 1024
_PADRAO_VERSAO = re.compile(r"\d+\.\d+\.\d+")


class DadosExternosInvalidos(RuntimeError):
    """Resposta externa fora do formato/tamanho esperado."""


# ----------------------------------------------------------------------
# CACHE
# Um dicionário que guarda resultados já buscados.
# Formato: { "chave": (valor, momento_em_que_vence) }
# Assim não chamamos o Data Dragon a cada visita ao site.
# ----------------------------------------------------------------------
_cache = {}
_locks = {}


def _cache_get(chave: str):
    """Devolve o valor guardado, se existir e ainda não tiver vencido."""
    guardado = _cache.get(chave)
    if guardado and time.time() < guardado[1]:
        return guardado[0]
    return None


def _cache_set(chave: str, valor):
    """Guarda um valor com prazo de validade."""
    _cache[chave] = (valor, time.time() + CACHE_SEGUNDOS)


def _lock(chave: str):
    # Evita stampede: várias visitas simultâneas com cache frio fazem uma
    # única busca externa por chave e as demais reaproveitam o resultado.
    return _locks.setdefault(chave, asyncio.Lock())


# ----------------------------------------------------------------------
# FUNÇÕES AUXILIARES
# ----------------------------------------------------------------------
async def _buscar_json(url: str):
    """GET limitado e validado no Data Dragon.

    O teto de bytes e a rejeição de Content-Encoding empilhado mitigam
    respostas abusivas/descompressão excessiva mesmo com URLs fixas.
    """
    partes = urlparse(url)
    if (
        partes.scheme != "https"
        or partes.hostname != _HOST_PERMITIDO
        or partes.username
        or partes.password
    ):
        raise DadosExternosInvalidos("URL externa não permitida")

    async with httpx.AsyncClient(timeout=10) as client:
        async with client.stream("GET", url) as resposta:
            resposta.raise_for_status()
            codificacao = resposta.headers.get("content-encoding", "")
            if "," in codificacao:
                raise DadosExternosInvalidos("Codificação de resposta não permitida")
            tamanho = resposta.headers.get("content-length")
            if tamanho and tamanho.isdigit() and int(tamanho) > MAX_BYTES_RESPOSTA:
                raise DadosExternosInvalidos("Resposta externa grande demais")
            corpo = bytearray()
            async for trecho in resposta.aiter_bytes():
                corpo.extend(trecho)
                if len(corpo) > MAX_BYTES_RESPOSTA:
                    raise DadosExternosInvalidos("Resposta externa grande demais")
    try:
        return json.loads(corpo)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DadosExternosInvalidos("Resposta externa não é JSON válido") from exc


def _exigir_dict(valor, campo="resposta"):
    if not isinstance(valor, dict):
        raise DadosExternosInvalidos(f"Campo externo inválido: {campo}")
    return valor


def _exigir_lista(valor, campo="resposta"):
    if not isinstance(valor, list):
        raise DadosExternosInvalidos(f"Campo externo inválido: {campo}")
    return valor


def _texto(valor):
    return valor if isinstance(valor, str) else ""


def _arquivo_imagem(valor):
    return quote(_texto(valor), safe="._-")


def _limpar_html(texto: str) -> str:
    """Os textos da Riot vêm com tags HTML (<br>, <font>...). Aqui tiramos elas."""
    texto = re.sub(r"<br\s*/?>", " ", _texto(texto))
    texto = re.sub(r"<[^>]+>", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


async def obter_versao() -> str:
    """Descobre a versão mais recente do jogo (usada nos links de imagem e dados)."""
    versao = _cache_get("versao")
    if versao:
        return versao
    async with _lock("versao"):
        versao = _cache_get("versao")
        if versao:
            return versao
        versoes = _exigir_lista(await _buscar_json(f"{BASE}/api/versions.json"), "versions")
        if not versoes or not isinstance(versoes[0], str) or not _PADRAO_VERSAO.fullmatch(versoes[0]):
            raise DadosExternosInvalidos("Versão externa inválida")
        versao = versoes[0]
        _cache_set("versao", versao)
        return versao


async def obter_mapa_summoners_rift() -> str:
    """URL da imagem do mapa principal na versão mais recente do Data Dragon."""
    versao = await obter_versao()
    return f"{BASE}/cdn/{versao}/img/map/map11.png"


# ----------------------------------------------------------------------
# CAMPEÕES (lista completa)
# ----------------------------------------------------------------------
async def obter_campeoes():
    """Devolve a lista de todos os campeões, usando o cache quando possível."""
    lista = _cache_get("campeoes")
    if lista:
        return lista
    async with _lock("campeoes"):
        lista = _cache_get("campeoes")
        if lista:
            return lista
        versao = await obter_versao()
        dados = _exigir_dict(
            await _buscar_json(f"{BASE}/cdn/{versao}/data/{IDIOMA}/champion.json")
        )
        registros = _exigir_dict(dados.get("data"), "data")
        campeoes = []
        for c in registros.values():
            if not isinstance(c, dict) or not isinstance(c.get("id"), str):
                continue
            imagem = c.get("image") if isinstance(c.get("image"), dict) else {}
            campeoes.append(
                {
                    "id": c["id"],
                    "nome": _texto(c.get("name")),
                    "titulo": _texto(c.get("title")),
                    "classes": [tag for tag in c.get("tags", []) if isinstance(tag, str)],
                    "icone": f"{BASE}/cdn/{versao}/img/champion/{_arquivo_imagem(imagem.get('full'))}",
                    "splash": f"{BASE}/cdn/img/champion/splash/{quote(c['id'], safe='')}_0.jpg",
                }
            )
        campeoes.sort(key=lambda c: c["nome"])
        _cache_set("campeoes", campeoes)
        return campeoes


async def resolver_id(texto: str):
    """
    Converte o que o usuário digitou no id interno do campeão.
    Aceita o id ("MonkeyKing") ou o nome ("Wukong"), sem diferenciar maiúsculas.
    Devolve None se não achar.
    """
    texto = texto.strip().lower()
    for c in await obter_campeoes():
        if texto in (c["id"].lower(), c["nome"].lower()):
            return c["id"]
    return None


# ----------------------------------------------------------------------
# CAMPEÃO (detalhes: passiva e habilidades)
# ----------------------------------------------------------------------
async def obter_campeao(texto: str):
    """Devolve os detalhes de um campeão, ou None se ele não existir."""
    id_campeao = await resolver_id(texto)
    if id_campeao is None:
        return None

    chave = f"campeao:{id_campeao}"
    guardado = _cache_get(chave)
    if guardado:
        return guardado
    async with _lock(chave):
        guardado = _cache_get(chave)
        if guardado:
            return guardado
        versao = await obter_versao()
        dados = _exigir_dict(
            await _buscar_json(
                f"{BASE}/cdn/{versao}/data/{IDIOMA}/champion/{quote(id_campeao, safe='')}.json"
            )
        )
        registros = _exigir_dict(dados.get("data"), "data")
        c = _exigir_dict(registros.get(id_campeao), "campeao")
        spells = _exigir_lista(c.get("spells"), "spells")
        habilidades = []
        for tecla, s in zip(["Q", "W", "E", "R"], spells):
            if not isinstance(s, dict):
                continue
            imagem = s.get("image") if isinstance(s.get("image"), dict) else {}
            habilidades.append(
                {
                    "tecla": tecla,
                    "nome": _texto(s.get("name")),
                    "descricao": _limpar_html(s.get("description", "")),
                    "recarga": _texto(s.get("cooldownBurn")),
                    "custo": _texto(s.get("costBurn")),
                    "alcance": _texto(s.get("rangeBurn")),
                    "icone": f"{BASE}/cdn/{versao}/img/spell/{_arquivo_imagem(imagem.get('full'))}",
                }
            )
        imagem = c.get("image") if isinstance(c.get("image"), dict) else {}
        passiva = c.get("passive") if isinstance(c.get("passive"), dict) else {}
        imagem_passiva = passiva.get("image") if isinstance(passiva.get("image"), dict) else {}
        resultado = {
            "id": id_campeao,
            "nome": _texto(c.get("name")),
            "titulo": _texto(c.get("title")),
            "classes": [tag for tag in c.get("tags", []) if isinstance(tag, str)],
            "icone": f"{BASE}/cdn/{versao}/img/champion/{_arquivo_imagem(imagem.get('full'))}",
            "splash": f"{BASE}/cdn/img/champion/splash/{quote(id_campeao, safe='')}_0.jpg",
            "passiva": {
                "nome": _texto(passiva.get("name")),
                "descricao": _limpar_html(passiva.get("description", "")),
                "icone": f"{BASE}/cdn/{versao}/img/passive/{_arquivo_imagem(imagem_passiva.get('full'))}",
            },
            "habilidades": habilidades,
        }
        _cache_set(chave, resultado)
        return resultado


# ----------------------------------------------------------------------
# ITENS
# ----------------------------------------------------------------------
async def _carregar_itens():
    """Baixa o item.json e devolve um dicionário { id_do_item: dados_limpos }."""
    itens = _cache_get("itens")
    if itens:
        return itens
    async with _lock("itens"):
        itens = _cache_get("itens")
        if itens:
            return itens
        versao = await obter_versao()
        dados = _exigir_dict(
            await _buscar_json(f"{BASE}/cdn/{versao}/data/{IDIOMA}/item.json")
        )
        dados_en = _exigir_dict(
            await _buscar_json(f"{BASE}/cdn/{versao}/data/en_US/item.json")
        )
        registros = _exigir_dict(dados.get("data"), "data")
        registros_en = _exigir_dict(dados_en.get("data"), "data")
        itens = {}
        for id_item, i in registros.items():
            if not isinstance(i, dict):
                continue
            ouro = i.get("gold") if isinstance(i.get("gold"), dict) else {}
            imagem = i.get("image") if isinstance(i.get("image"), dict) else {}
            registro_en = registros_en.get(id_item) if isinstance(registros_en.get(id_item), dict) else {}
            itens[str(id_item)] = {
                "id": str(id_item),
                "nome": _texto(i.get("name")),
                "nome_en": _texto(registro_en.get("name")),
                "resumo": _texto(i.get("plaintext")),
                "descricao": _limpar_html(i.get("description", "")),
                "custo_total": ouro.get("total") if isinstance(ouro.get("total"), (int, float)) else 0,
                "custo_base": ouro.get("base") if isinstance(ouro.get("base"), (int, float)) else 0,
                "compra_de": [str(v) for v in i.get("from", []) if isinstance(v, (str, int))],
                "vira": [str(v) for v in i.get("into", []) if isinstance(v, (str, int))],
                "tags": [tag for tag in i.get("tags", []) if isinstance(tag, str)],
                "icone": f"{BASE}/cdn/{versao}/img/item/{_arquivo_imagem(imagem.get('full'))}",
                "no_mapa": bool((i.get("maps") or {}).get("11", False)) if isinstance(i.get("maps"), dict) else False,
                "comprando": bool(ouro.get("purchasable", False)),
            }
        _cache_set("itens", itens)
        return itens


async def obter_itens_por_ids(ids: list[str]):
    """Devolve os itens pedidos. Ids que não existem são ignorados."""
    todos = await _carregar_itens()
    return [todos[i] for i in ids if i in todos]


async def obter_runas_por_ids(ids: list[int]):
    """Devolve nome e ícone oficiais das runas selecionadas."""
    runas = _cache_get("runas")
    if runas is None:
        async with _lock("runas"):
            runas = _cache_get("runas")
            if runas is None:
                versao = await obter_versao()
                dados = _exigir_lista(
                    await _buscar_json(
                        f"{BASE}/cdn/{versao}/data/{IDIOMA}/runesReforged.json"
                    ),
                    "runas",
                )
                runas = {}
                for arvore in dados:
                    if not isinstance(arvore, dict):
                        continue
                    for slot in arvore.get("slots", []) if isinstance(arvore.get("slots"), list) else []:
                        if not isinstance(slot, dict):
                            continue
                        for runa in slot.get("runes", []) if isinstance(slot.get("runes"), list) else []:
                            if not isinstance(runa, dict) or not isinstance(runa.get("id"), int):
                                continue
                            runas[runa["id"]] = {
                                "id": runa["id"],
                                "nome": _texto(runa.get("name")),
                                "icone": f"{BASE}/cdn/img/{quote(_texto(runa.get('icon')), safe='/._-')}",
                            }
                _cache_set("runas", runas)
    return [runas[id_runa] for id_runa in ids if id_runa in runas]


async def buscar_itens(nome: str, max_ouro: int | None = None):
    """
    Busca itens pelo nome (parte do nome serve).
    Se max_ouro for informado, só traz itens que custam até esse valor.
    Mostra só itens comprados no Summoner's Rift, no máximo 20.
    """
    todos = await _carregar_itens()
    nome = nome.strip().lower()

    achados = []
    for item in todos.values():
        if not item["no_mapa"] or not item["comprando"]:
            continue
        if nome and nome not in item["nome"].lower() and nome not in item["nome_en"].lower():
            continue
        if max_ouro is not None and item["custo_total"] > max_ouro:
            continue
        achados.append(item)

    achados.sort(key=lambda i: i["custo_total"])
    return achados[:20]
