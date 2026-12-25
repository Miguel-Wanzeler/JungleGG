"""Correções de UI/UX do front (Meta, Suporte e navegação).

Bugs travados aqui (vistos ao vivo em 2026-12-11):
1. /meta.html: a caixa "Como ler o meta" mostrava "<b>Taxa de vitória</b>"
   cru e "Taxa de vitória só com {n}+ partidas" — o <b> vinha de uma
   tradução aplicada com textContent (data-i18n) e o {n} nunca era
   interpolado. Os cards dos rankings eram brancos com texto branco:
   --fundo-card não existia e o fallback era #fff no tema escuro.
2. /campeoes.html?rota=suporte: a lista mostrava os 173 campeões, com
   junglers de 0 partidas na rota — a API devolve o catálogo inteiro
   nas duas rotas, então o filtro é no front (jogos > 0 na rota).
3. Navegação: Meta e Counter sumiam em algumas páginas — o menu do
   header e do rodapé agora é o mesmo nas 10 páginas.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ / "frontend"

PAGINAS = ["index.html", "rotas.html", "campeoes.html", "meta.html",
           "counter.html", "sobre.html", "campeao.html", "privacidade.html",
           "termos.html", "contato.html", "guia-10min.html",
           "sinergias.html", "guias.html", "apoie.html"]
NAV_ESPERADO = ["/", "rotas.html", "campeoes.html", "meta.html",
                "counter.html", "guia-10min.html", "guias.html",
                "sinergias.html",
                "sobre.html"]


def ler(nome):
    return (FRONTEND / nome).read_text(encoding="utf-8")


def links_nav(html):
    nav = re.search(r'<nav class="navbar__links".*?</nav>', html, re.S)
    assert nav, "sem <nav class=\"navbar__links\">"
    return re.findall(r'href="([^"]+)"', nav.group(0))


def links_rodape(html):
    rodape = re.search(
        r'<h3 data-i18n="rodape.navegacao">Navegação</h3>\s*<ul>(.*?)</ul>',
        html, re.S)
    assert rodape, "sem coluna Navegação no rodapé"
    return re.findall(r'href="([^"]+)"', rodape.group(1))


class TestMetaSemTextoCru(unittest.TestCase):
    def test_guia_usa_data_i18n_html(self):
        meta = ler("meta.html")
        # <b> da tradução só renderiza com innerHTML; com data-i18n
        # (textContent) ele aparecia cru na tela.
        self.assertIn('data-i18n-html="dir.guiaP1"', meta)
        self.assertNotIn('data-i18n="dir.guiaP1"', meta)

    def test_corte_interpola_numero(self):
        meta = ler("meta.html")
        self.assertIn("data-i18n-vars='{\"n\": 30}'", meta)
        i18n = ler("js/i18n.js")
        self.assertIn("data-i18n-vars", i18n)
        # O {n} da chave meta.corte vira "30+" nas duas línguas.
        self.assertIn('"meta.corte": "Taxa de vitória só com {n}+ partidas."', i18n)
        self.assertIn('"meta.corte": "Win rate only with {n}+ matches."', i18n)

    def test_cards_meta_fundo_escuro(self):
        css = ler("css/style.css")
        raiz = re.search(r":root \{(.*?)\}", css, re.S).group(1)
        self.assertIn("--fundo-card: #161B22", raiz)
        self.assertIn("--texto-secundario: #A0AEC0", raiz)
        listas = ler("css/listas.css")
        # Sem fallback branco: se a variável sumir, o card continua escuro.
        self.assertNotIn("--fundo-card, #fff", listas)
        self.assertIn("background: var(--fundo-card, #161B22)", listas)
        # Win verde/vermelho do tema (legível no escuro), não o verde/
        # vermelho escuro de fundo claro que sumia no card branco.
        self.assertIn(".meta-item__valor.bom { color: var(--verde); }", listas)
        self.assertIn(".meta-item__valor.ruim { color: var(--vermelho); }", listas)


class TestSuporteFiltraRota(unittest.TestCase):
    def test_lista_so_com_quem_jogou_a_rota(self):
        js = ler("js/campeoes.js")
        # A API devolve os 173 nas duas rotas; o desenho da lista
        # descarta quem tem 0 jogos na rota selecionada — é isso que
        # tira os junglers da lista de Suporte e corrige o contador
        # (que é calculado a partir da lista filtrada).
        self.assertIn("campeao.jogos > 0", js)
        self.assertIn("jogouRota", js)


class TestNavegacaoHarmonizada(unittest.TestCase):
    def test_header_igual_nas_10_paginas(self):
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                self.assertEqual(links_nav(ler(pagina)), NAV_ESPERADO)

    def test_rodape_igual_nas_10_paginas(self):
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                self.assertEqual(links_rodape(ler(pagina)), NAV_ESPERADO)

    def test_aria_current_so_na_pagina_atual(self):
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                nav = re.search(r'<nav class="navbar__links".*?</nav>', html, re.S).group(0)
                atuais = re.findall(r'href="([^"]+)" aria-current="page"', nav)
                # Páginas fora do menu (campeão, privacidade, termos,
                # contato) não têm item próprio: nenhum aria-current.
                # A home é "/" na navegação (URL limpa, sem index.html).
                href_atual = "/" if pagina == "index.html" else pagina
                esperado = [href_atual] if href_atual in NAV_ESPERADO else []
                self.assertEqual(atuais, esperado)

    def test_chaves_nav_existem_pt_en(self):
        i18n = ler("js/i18n.js")
        for chave in ["nav.meta", "nav.counter", "nav.guia", "nav.guias", "nav.sinergias"]:
            self.assertIn(f'"{chave}"', i18n)


if __name__ == "__main__":
    unittest.main()
