"""Testes do consumidor (sem rede): mensagem TTS -> interpretação -> BD -> API (R04, R06, R12)."""

import json
from pathlib import Path
from unittest import mock

from django.db import DatabaseError
from django.test import TestCase

from observacoes.consumidor import processar_mensagem
from observacoes.models import Observacao, Tentativa

TOPICO = "v3/aplicacao-exemplo-nao-real@ttn/devices/sensor-exemplo-nao-real/up"
FIXTURE = Path(__file__).resolve().parents[3] / "r04_mqtt" / "tests" / "fixtures" / "uplink_tts_sintetico.json"


def evento(uid="u1", **decoded):
    base = json.loads(FIXTURE.read_text(encoding="utf-8"))
    base["correlation_ids"] = [f"gs:uplink:{uid}"]
    base["uplink_message"]["decoded_payload"] = decoded
    return json.dumps(base).encode()


class ConsumidorTests(TestCase):
    def test_mensagem_valida_e_persistida_como_corrente(self):
        self.assertEqual(processar_mensagem(TOPICO, evento(co2=700, temperature=21.5), origem="synthetic"), "aceite")
        obs = Observacao.objects.get(grandeza="co2")
        self.assertEqual((obs.valor, obs.origem, obs.modo_aquisicao), (700, "synthetic", "live"))
        self.assertEqual(Observacao.objects.count(), 2)

    def test_mesma_mensagem_duas_vezes_nao_duplica_observacoes(self):
        msg = evento(co2=700)
        processar_mensagem(TOPICO, msg)
        self.assertEqual(processar_mensagem(TOPICO, msg), "duplicada")
        self.assertEqual((Observacao.objects.count(), Tentativa.objects.count()), (1, 2))

    def test_mensagem_invalida_e_ignorada_e_a_seguinte_processa(self):
        self.assertTrue(processar_mensagem(TOPICO, b"{nao json").startswith("ignorada:"))
        self.assertTrue(processar_mensagem("v3/x/devices/y/up", evento(co2=1)).startswith("ignorada:"))
        self.assertEqual(processar_mensagem(TOPICO, evento("u2", co2=800)), "aceite")
        self.assertEqual(Observacao.objects.count(), 1)

    def test_falha_da_bd_nao_levanta_excecao(self):
        with mock.patch("observacoes.consumidor.registar_uplink", side_effect=DatabaseError("x")):
            self.assertEqual(processar_mensagem(TOPICO, evento(co2=1)), "erro_bd")

    def test_jsonl_opcional(self):
        import tempfile
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "out.jsonl"
            processar_mensagem(TOPICO, evento(co2=900), destino_jsonl=destino)
            self.assertEqual(len(destino.read_text(encoding="utf-8").splitlines()), 1)
