"""Doação direta no site: página /apoie.html + coluna "Apoie" no rodapé.

Contexto (2026-12-11): o Paga um Café do JungleGG está em 404 desde
04/12/2026 e o suporte não respondeu. A PR #15 original apontava para
ele; esta versão aponta para os links do Mercado Pago já verificados
em 04/12/2026 (sem nenhum pagamento na verificação) e cria a página
/apoie.html. Vereditos registrados: Monetização e SEO aprovaram o
botão discreto agora, sem expectativa de renda (R$ 0 a R$ 10/mês com
o tráfego atual) e sem pop-up/botão fixo.

Regras travadas aqui:
- os 3 links do Mercado Pago são exatamente os verificados; nada de
  inventar outro destino de pagamento;
- links externos de pagamento: rel="nofollow noopener" e target="_blank";
- link interno para /apoie.html é dofollow (página do próprio site);
- QR Code: gerado a partir do link livre do Mercado Pago
  (https://link.mercadopago.com.br/junglegg), verificado por
  decodificação; sem Pix direto por enquanto e sem chave inventada —
  nunca usar CPF, telefone ou e-mail como chave;
- nada de "Paga um Café" / mepagaumcafe no site: o serviço quebrou;
- nada de pop-up, modal ou botão fixo pedindo doação.
"""
import importlib
import importlib.util
import re
import unittest
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ / "frontend"

PAGINAS = ["index.html", "campeoes.html", "campeao.html", "rotas.html",
           "meta.html", "counter.html", "guia-10min.html", "sinergias.html",
           "sobre.html", "apoie.html", "privacidade.html", "termos.html",
           "contato.html"]

MP_LIVRE = "https://link.mercadopago.com.br/junglegg"
MP_5 = "https://mpago.la/1MC36iG"
MP_15 = "https://mpago.la/1oQ7WXX"

CHAVES_APOIE = [
    "rodape.apoie", "rodape.apoieTexto", "rodape.apoieBotao",
    "title.apoie", "apoie.meta", "apoie.etiqueta", "apoie.titulo",
    "apoie.subtitulo", "apoie.porQueEtiqueta", "apoie.porQueTitulo",
    "apoie.porQueP1", "apoie.porQueP2", "apoie.valoresEtiqueta",
    "apoie.valoresTitulo", "apoie.valoresDesc", "apoie.valor5",
    "apoie.valor5Desc", "apoie.valor15", "apoie.valor15Desc",
    "apoie.valorLivre", "apoie.valorLivreDesc", "apoie.pixEtiqueta",
    "apoie.pixTitulo", "apoie.pixAlt", "apoie.pixDesc", "apoie.faqEtiqueta",
    "apoie.faqTitulo", "apoie.faq1P", "apoie.faq1R", "apoie.faq2P",
    "apoie.faq2R", "apoie.faq3P", "apoie.faq3R", "apoie.avisoTitulo",
    "apoie.avisoDesc", "sb.apoieEtiqueta", "sb.apoieTitulo",
    "sb.apoieDesc", "sb.apoieBotao",
]


def ler(nome):
    return (FRONTEND / nome).read_text(encoding="utf-8")


def decodificar_qr_svg(caminho_svg):
    """Decodifica o QR do SVG com o OpenCV (decodificador independente).

    Reconstrói a matriz de módulos a partir dos traços horizontais do
    <path class="qrline"> gerado pelo segno (M x y.5 h len, com saltos
    relativos m dx dy), renderiza a matriz numa imagem e decodifica com
    cv2.QRCodeDetector. Devolve o texto decodificado ("" se ilegível).
    """
    import cv2

    svg = Path(caminho_svg).read_text(encoding="utf-8")
    m = re.search(r'<path class="qrline"[^>]*d="([^"]+)"', svg)
    assert m, "path qrline não encontrado no SVG"
    partes = re.findall(r"[MmHh]|-?\d+(?:\.\d+)?", m.group(1))
    x = y = 0.0
    cmd = None
    corridas = []  # (x0, linha, comprimento)
    idx = 0
    while idx < len(partes):
        p = partes[idx]
        if p in "MmHh":
            cmd = p
            idx += 1
            continue
        if cmd == "M":
            x = float(partes[idx])
            y = float(partes[idx + 1])
            idx += 2
        elif cmd == "m":
            x += float(partes[idx])
            y += float(partes[idx + 1])
            idx += 2
        elif cmd in ("H", "h"):
            comp = float(partes[idx])
            idx += 1
            corridas.append((x, y, comp))
            x += comp
        else:
            raise ValueError(f"token inesperado {p!r} no path do QR")
    linhas = {}
    for x0, yy, comp in corridas:
        linhas.setdefault(int(yy - 0.5), []).append((int(x0), int(comp)))
    tamanho = max(
        max(x0 + comp for x0, comp in segs) for segs in linhas.values()
    )
    tamanho = max(tamanho, max(linhas) + 1)
    matriz = np.zeros((tamanho, tamanho), dtype=np.uint8)
    for linha, segs in linhas.items():
        for x0, comp in segs:
            matriz[linha, x0:x0 + comp] = 1
    escala = 10
    imagem = np.full(
        (tamanho * escala + 40, tamanho * escala + 40), 255, dtype=np.uint8
    )
    imagem[20:20 + tamanho * escala, 20:20 + tamanho * escala] = np.kron(
        1 - matriz, np.ones((escala, escala), dtype=np.uint8)
    ) * 255
    dados, _, _ = cv2.QRCodeDetector().detectAndDecode(imagem)
    return dados


class TestApoiePagina(unittest.TestCase):
    def test_pagina_existe_com_seo_adsense_e_conteudo(self):
        html = ler("apoie.html")
        self.assertIn('data-i18n="title.apoie"', html)
        self.assertIn('data-i18n-content="apoie.meta"', html)
        self.assertIn("pagead2.googlesyndication.com", html)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", html)
        self.assertIn('data-i18n="apoie.titulo"', html)
        self.assertIn('data-i18n="apoie.faq1P"', html)
        self.assertIn('data-i18n="apoie.faq2P"', html)
        self.assertIn('data-i18n="apoie.faq3P"', html)
        self.assertIn('data-i18n="apoie.avisoDesc"', html)
        # texto principal em PT tem entre 300 e 500 palavras
        i18n = ler("js/i18n.js")
        pt = i18n.split("\n    en: {", 1)[0]
        chaves_texto = ["apoie.subtitulo", "apoie.porQueP1", "apoie.porQueP2",
                        "apoie.valoresDesc", "apoie.pixDesc", "apoie.faq1R",
                        "apoie.faq2R", "apoie.faq3R", "apoie.avisoDesc"]
        palavras = 0
        for chave in chaves_texto:
            m = re.search(r'"' + re.escape(chave) + r'": "([^"]*)"', pt)
            self.assertIsNotNone(m, f"chave {chave} ausente em PT")
            palavras += len(m.group(1).split())
        self.assertGreaterEqual(palavras, 300)
        self.assertLessEqual(palavras, 500)

    def test_links_mercado_pago_exatos_com_nofollow(self):
        html = ler("apoie.html")
        for url in (MP_LIVRE, MP_5, MP_15):
            self.assertIn(url, html)
            # cada link de pagamento abre em nova aba e não passa autoridade
            padrao = re.compile(
                r'<a[^>]*href="' + re.escape(url) + r'"[^>]*>')
            m = padrao.search(html)
            self.assertIsNotNone(m, f"link {url} ausente")
            self.assertIn('target="_blank"', m.group(0))
            self.assertIn('rel="nofollow noopener"', m.group(0))

    def test_qr_apoie_do_link_livre(self):
        import xml.etree.ElementTree as ET
        html = ler("apoie.html")
        self.assertIn('data-i18n="apoie.pixTitulo"', html)
        self.assertIn('src="assets/qr-apoie.svg?v=1"', html)
        self.assertIn('data-i18n-alt="apoie.pixAlt"', html)
        # o QR não é "em breve": ele existe e é um SVG válido
        self.assertNotIn("em breve", html.lower())
        qr = FRONTEND / "assets" / "qr-apoie.svg"
        self.assertTrue(qr.is_file())
        raiz = ET.parse(qr).getroot()
        self.assertTrue(raiz.tag.endswith("svg"))
        # sem Pix direto por enquanto: nenhum payload Pix nem CPF como
        # chave em lugar nenhum da página
        self.assertNotIn("br.gov.bcb.pix", html)
        self.assertNotIn("000201", html)
        self.assertNotRegex(html, r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
        # o rótulo não pode dizer "Pix direto": o QR codifica a URL do
        # Mercado Pago, não um payload Pix
        i18n = ler("js/i18n.js")
        self.assertNotIn("Pix direto", i18n)
        self.assertNotIn("Direct Pix", i18n)
        self.assertNotIn("Pix direto", html)
        # prova reproduzível: decodifica o QR do SVG com um decodificador
        # independente (OpenCV) e exige exatamente o link livre
        cv2 = importlib.import_module("cv2") if importlib.util.find_spec("cv2") else None
        self.assertIsNotNone(cv2, "OpenCV (cv2) necessário para decodificar o QR")
        dados = decodificar_qr_svg(qr)
        self.assertEqual(dados, MP_LIVRE)

    def test_textos_apoie_sem_afirmacao_falsa(self):
        # o site tem AdSense em verificação: não pode afirmar que não
        # tem anúncios; o correto é gratuito, sem cadastro e sem paywall
        i18n = ler("js/i18n.js")
        self.assertNotIn("não tem anúncios", i18n)
        self.assertNotIn("has no ads", i18n)
        self.assertIn("sem cadastro e sem paywall", i18n)
        self.assertIn("no sign-up and no paywall", i18n)
        sobre = ler("sobre.html")
        self.assertNotIn("não tem anúncios", sobre)

    def test_layout_apoie_em_uma_coluna_no_celular(self):
        # em 360px os cards de valores e o bloco da Sobre não podem
        # estourar: em @media (max-width: 640px) os dois grids viram 1fr
        css = ler("css/listas.css")
        bloco = css.split("@media (max-width: 640px)", 1)[1]
        regras = re.findall(r"\.apoie-valores \{[^}]*\}", bloco)
        self.assertTrue(
            any("grid-template-columns: 1fr" in r for r in regras),
            "regra mobile de .apoie-valores ausente")
        regras = re.findall(r"\.sobre-bloco--apoie \{[^}]*\}", bloco)
        self.assertTrue(
            any("grid-template-columns: 1fr" in r for r in regras),
            "regra mobile de .sobre-bloco--apoie ausente")

    def test_sem_paga_um_cafe_e_sem_popup(self):
        for nome in PAGINAS:
            html = ler(nome)
            self.assertNotIn("mepagaumcafe", html.lower(), nome)
            self.assertNotIn("paga um café", html.lower(), nome)
        html = ler("apoie.html")
        self.assertNotIn("popup", html.lower())
        self.assertNotIn("modal", html.lower())
        # o botão de doação não é fixo/flutuante: a regra .botao-apoie
        # não tem position (o "position: fixed" que existe no style.css
        # é do link "pular para o conteúdo", pré-existente, e não é
        # do botão de doação)
        css = ler("css/style.css")
        m = re.search(r"\.botao-apoie \{[^}]*\}", css)
        self.assertIsNotNone(m)
        self.assertNotIn("position", m.group(0))

    def test_rodape_apoie_em_todas_as_paginas(self):
        for nome in PAGINAS:
            html = ler(nome)
            self.assertIn('data-i18n="rodape.apoie"', html, nome)
            # link interno para a página própria: dofollow, mesma aba
            m = re.search(
                r'<a class="botao-apoie" href="apoie\.html"[^>]*>', html)
            self.assertIsNotNone(m, f"botao Apoie ausente em {nome}")
            self.assertNotIn("nofollow", m.group(0), nome)
            self.assertNotIn("target=", m.group(0), nome)

    def test_bloco_apoie_na_sobre(self):
        sobre = ler("sobre.html")
        self.assertIn('data-i18n="sb.apoieTitulo"', sobre)
        self.assertIn('data-i18n="sb.apoieDesc"', sobre)
        self.assertIn('<a class="botao-apoie" href="apoie.html"', sobre)

    def test_paridade_i18n_apoie(self):
        i18n = ler("js/i18n.js")
        pt, en = i18n.split("\n    en: {", 1)
        chaves_pt = set(re.findall(r'"([\w.]+)":', pt))
        chaves_en = set(re.findall(r'"([\w.]+)":', en))
        self.assertEqual(chaves_pt, chaves_en)
        for chave in CHAVES_APOIE:
            self.assertIn(chave, chaves_pt, f"{chave} ausente em PT")
            self.assertIn(chave, chaves_en, f"{chave} ausente em EN")

    def test_sitemap_tem_apoie(self):
        sitemap = ler("sitemap.xml")
        self.assertIn("apoie.html", sitemap)
        main_py = (RAIZ / "backend" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"apoie.html"', main_py)


if __name__ == "__main__":
    unittest.main()
