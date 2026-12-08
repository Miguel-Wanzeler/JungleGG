"""Frontend da seção Suporte: navbar, seletor de rota e paridade PT/EN."""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ / "frontend"
PAGINAS = [
    "index.html", "campeoes.html", "campeao.html", "rotas.html",
    "sobre.html", "privacidade.html", "termos.html", "contato.html",
]


def ler(*partes):
    return (FRONTEND.joinpath(*partes)).read_text(encoding="utf-8")


class TestSuporteFrontend(unittest.TestCase):
    def test_navbar_suporte_nas_oito_paginas(self):
        for pagina in PAGINAS:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                self.assertIn('href="campeoes.html?rota=suporte"', html)
                self.assertIn('data-i18n="nav.suporte"', html)

    def test_seletor_rota_nas_tres_paginas(self):
        for pagina in ["index.html", "campeoes.html", "campeao.html"]:
            with self.subTest(pagina=pagina):
                html = ler(pagina)
                self.assertIn('class="rota-seletor"', html)
                self.assertIn('data-rota="selva"', html)
                self.assertIn('data-rota="suporte"', html)
                self.assertIn('aria-pressed=', html)

    def test_js_usa_rota_na_api_e_preserva_links(self):
        for arquivo in ["home.js", "campeoes.js"]:
            js = ler("js", arquivo)
            self.assertIn("?rota=", js)
            self.assertIn("&rota=suporte", js)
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
        for chave in ["nav.suporte", "rota.selva", "rota.suporte",
                      "ch.sinergiaTitulo", "cj.metricaCuraAliados"]:
            self.assertIn(chave, chaves_pt)


if __name__ == "__main__":
    unittest.main()
