"""Frontend da seção Suporte: toggle Jungle|Suporte no header e paridade PT/EN."""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ / "frontend"
PAGINAS = [
    "index.html", "campeoes.html", "campeao.html", "rotas.html",
    "sobre.html", "privacidade.html", "termos.html", "contato.html",
]
# Toggle em todas menos Rotas (que é só selva). Nas estáticas, clicar
# leva pra campeoes.html?rota=...; nas de dados, alterna no lugar.
COM_TOGGLE = [p for p in PAGINAS if p != "rotas.html"]
ESTATICAS = ["sobre.html", "privacidade.html", "termos.html", "contato.html"]


def ler(*partes):
    return (FRONTEND.joinpath(*partes)).read_text(encoding="utf-8")


def header(html):
    return html.split("</header>", 1)[0]


class TestSuporteFrontend(unittest.TestCase):
    def test_navbar_sem_item_suporte(self):
        # "Suporte" solto na navbar parecia suporte do site, não a rota.
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                self.assertNotIn('data-i18n="nav.suporte"', html)
                nav = re.search(r'<nav class="navbar__links".*?</nav>',
                                html, re.S).group(0)
                self.assertNotIn("Suporte", nav)
                self.assertNotIn("rota=suporte", nav)

    def test_toggle_no_header_exceto_rotas(self):
        for pagina in COM_TOGGLE:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                # Um único controle por página, dentro do header.
                self.assertEqual(html.count('class="rota-seletor"'), 1)
                self.assertIn('class="rota-seletor"', header(html))
                self.assertIn('class="navbar__acoes"', header(html))
                self.assertIn('data-rota="selva"', html)
                self.assertIn('data-rota="suporte"', html)
                # Rótulos Jungle | Suporte; padrão Jungle pressionado.
                self.assertIn('data-i18n="rota.selva">Jungle</button>', html)
                self.assertIn('data-i18n="rota.suporte">Suporte</button>', html)
                selva = re.search(r'<button[^>]*data-rota="selva"[^>]*>', html)
                suporte = re.search(r'<button[^>]*data-rota="suporte"[^>]*>', html)
                self.assertIn('aria-pressed="true"', selva.group(0))
                self.assertIn('aria-pressed="false"', suporte.group(0))
        rotas = ler("rotas.html")
        self.assertNotIn('class="rota-seletor"', rotas)
        self.assertNotIn('data-rota=', rotas)

    def test_paginas_estaticas_levam_para_campeoes(self):
        for pagina in ESTATICAS:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                self.assertEqual(html.count('data-rota-destino="campeoes.html"'), 2)
        for pagina in ["index.html", "campeoes.html", "campeao.html"]:
            with self.subTest(pagina=pagina):
                self.assertNotIn("data-rota-destino", ler(pagina))
        i18n = ler("js", "i18n.js")
        self.assertIn("[data-rota-destino]", i18n)
        self.assertIn('"?rota=" + b.getAttribute("data-rota")', i18n)

    def test_js_usa_rota_na_api_e_preserva_links(self):
        for arquivo in ["home.js", "campeoes.js"]:
            js = ler("js", arquivo)
            self.assertIn("?rota=", js)
            self.assertIn("&rota=suporte", js)
            # Padrão Jungle: só vira suporte com ?rota=suporte explícito.
            self.assertIn('get("rota") === "suporte" ? "suporte" : "selva"', js)
        campeao = ler("js", "campeao.js")
        self.assertIn("?rota=${rota}", campeao)
        self.assertIn("metricas_suporte", campeao)
        self.assertIn("sinergias", campeao)
        self.assertIn("s.jogos >= 5", campeao)

    def test_paridade_i18n_pt_en(self):
        i18n = ler("js", "i18n.js")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        self.assertNotIn("nav.suporte", chaves_pt)
        for chave in ["rota.aria", "rota.selva", "rota.suporte",
                      "ch.sinergiaTitulo", "cj.metricaCuraAliados"]:
            self.assertIn(chave, chaves_pt)
        # "Jungle" é termo do jogo: igual nos dois idiomas.
        self.assertEqual(i18n.count('"rota.selva": "Jungle"'), 2)
        self.assertIn('"rota.suporte": "Suporte"', pt)
        self.assertIn('"rota.suporte": "Support"', en)

    def test_ordem_habilidades_comprimento_variavel(self):
        # Suporte conta desde o nível 1 (ordem parcial, até 9): a página
        # mostra a ordem com o comprimento real, sem exigir 18 níveis.
        campeao = ler("js", "campeao.js")
        self.assertNotIn("ordem.length === 18", campeao)
        self.assertIn("ordem.length > 0", campeao)
        self.assertIn('I18N.t("cj.seqNiveisAte", { n: ordem.length })', campeao)
        i18n = ler("js", "i18n.js")
        self.assertIn('"cj.seqNiveisAte": "Sequência dos níveis 1 ao {n}"', i18n)
        self.assertIn('"cj.seqNiveisAte": "Level 1 to {n} sequence"', i18n)


if __name__ == "__main__":
    unittest.main()
