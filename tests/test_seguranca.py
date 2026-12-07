import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import coletor  # noqa: E402
import main  # noqa: E402
from services import ddragon  # noqa: E402


class AmbienteTest(unittest.TestCase):
    def test_env_int_valida_faixa_e_formato(self):
        with mock.patch.dict("os.environ", {"TESTE_LIMITE": "1001"}):
            with self.assertRaises(RuntimeError):
                main._env_int("TESTE_LIMITE", 300, 1, 1000)
        with mock.patch.dict("os.environ", {"TESTE_LIMITE": "abc"}):
            with self.assertRaises(RuntimeError):
                main._env_int("TESTE_LIMITE", 300, 1, 1000)

    def test_allowed_hosts_rejeita_wildcard_global(self):
        self.assertEqual(
            main._validar_allowed_hosts("example.com,localhost:8000"),
            ["example.com", "localhost:8000"],
        )
        with self.assertRaises(RuntimeError):
            main._validar_allowed_hosts("*")

    def test_public_base_url_e_dados_dir(self):
        self.assertEqual(
            main._validar_public_base_url("https://example.com/"),
            "https://example.com",
        )
        with self.assertRaises(RuntimeError):
            main._validar_public_base_url("https://user:pass@example.com")
        with self.assertRaises(RuntimeError):
            main._validar_dados_dir("/")


class HeadersStatusParametrosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="https://localhost")

    def setUp(self):
        main._RATE_LIMIT_REGISTROS.clear()

    def test_headers_seguranca_e_cache(self):
        resposta = self.client.get("/api/coleta/status")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.headers["strict-transport-security"], "max-age=31536000")
        self.assertEqual(resposta.headers["cross-origin-opener-policy"], "same-origin")
        self.assertEqual(resposta.headers["cross-origin-resource-policy"], "same-origin")
        self.assertEqual(resposta.headers["cache-control"], "no-store")
        self.assertIn("payment=()", resposta.headers["permissions-policy"])

    def test_status_publico_minimizado_mantem_partidas(self):
        resposta = self.client.get("/api/coleta/status")
        dados = resposta.json()["dados"]
        self.assertIn("partidas", dados)
        self.assertNotIn("pasta", dados)
        self.assertNotIn("arquivo_bytes", dados)
        self.assertNotIn("disco_total_mb", dados)
        self.assertNotIn("disco_livre_mb", dados)

    def test_itens_deduplica_e_valida_ids(self):
        async def fake_obter(ids):
            return [{"id": item_id} for item_id in ids]

        with mock.patch.object(main, "obter_itens_por_ids", fake_obter):
            resposta = self.client.get("/api/itens?ids=3057,3057,3044")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), [{"id": "3057"}, {"id": "3044"}])
        self.assertEqual(self.client.get("/api/itens?ids=3057,abc").status_code, 422)
        muitos = ",".join(str(i) for i in range(21))
        self.assertEqual(self.client.get(f"/api/itens?ids={muitos}").status_code, 422)

    def test_busca_e_nome_tem_limites(self):
        self.assertEqual(
            self.client.get("/api/itens/buscar?max_ouro=10001").status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/itens/buscar?nome=" + "a" * 65).status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/campeao/" + "a" * 65).status_code,
            422,
        )

    def test_rate_limit_status(self):
        requisicao = SimpleNamespace(
            url=SimpleNamespace(path="/api/coleta/status"),
            headers={},
            client=SimpleNamespace(host="203.0.113.10"),
        )
        for _ in range(60):
            self.assertFalse(main._rate_limit_excedido(requisicao))
        self.assertTrue(main._rate_limit_excedido(requisicao))

    def test_sitemap_canonico_e_escapado(self):
        dados = {
            "atualizado": "2026-12-07T00:00:00",
            "campeoes": {"A&B<script>": {"jogos": 30}},
        }
        with (
            mock.patch.object(main, "PUBLIC_BASE_URL", "https://example.com"),
            mock.patch.object(main, "carregar_estatisticas", return_value=dados),
        ):
            resposta = self.client.get("/sitemap.xml")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("https://example.com/campeao.html?id=A%26B%3Cscript%3E", resposta.text)
        self.assertNotIn("<script>", resposta.text)


class ColetorSegurancaTest(unittest.TestCase):
    def test_retry_after_limitado_e_id_validado(self):
        self.assertEqual(coletor._espera_retry_after("99999"), 120)
        self.assertEqual(coletor._espera_retry_after("invalido"), 10)
        self.assertTrue(coletor._id_externo_valido("BR1_123"))
        self.assertFalse(coletor._id_externo_valido("../segredo"))

    def test_json_limitado_rejeita_encoding_empilhado_e_schema(self):
        class Resposta:
            def __init__(self, corpo, headers=None):
                self._corpo = corpo
                self.headers = headers or {}

            def iter_bytes(self):
                yield self._corpo

        self.assertEqual(
            coletor._ler_json_limitado(Resposta(b'{"ok": true}')),
            {"ok": True},
        )
        self.assertIsNone(
            coletor._ler_json_limitado(
                Resposta(b'{"ok": true}', {"content-encoding": "gzip, br"})
            )
        )
        self.assertIsNone(coletor._ler_json_limitado(Resposta(b'"texto"')))

    def test_escrita_atomica(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "vistas.txt"
            coletor._escrever_atomico(caminho, "BR1_1")
            self.assertEqual(caminho.read_text(encoding="utf-8"), "BR1_1")
            self.assertFalse((Path(tmp) / "vistas.txt.tmp").exists())


class DataDragonSegurancaTest(unittest.TestCase):
    def test_rejeita_host_externo(self):
        with self.assertRaises(ddragon.DadosExternosInvalidos):
            asyncio.run(ddragon._buscar_json("https://example.com/versions.json"))

    def test_versao_invalida_e_rejeitada(self):
        async def fake_buscar(url):
            return ["../segredo"]

        ddragon._cache.clear()
        with mock.patch.object(ddragon, "_buscar_json", fake_buscar):
            with self.assertRaises(ddragon.DadosExternosInvalidos):
                asyncio.run(ddragon.obter_versao())
        ddragon._cache.clear()


if __name__ == "__main__":
    unittest.main()
