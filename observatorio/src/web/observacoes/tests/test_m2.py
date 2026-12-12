"""Testes M2 (R06, R07, R08, R09, R12, R13). Correr: python manage.py test -v 2"""

import copy
import random
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from observacoes.agregacao import agregar_dicionario, agregar_ordenado
from observacoes.ingestao import registar_uplink
from observacoes.models import Observacao, Tentativa

EVIDENCIA = Path(__file__).resolve().parents[2] / "../r04_mqtt/docs/evidencia/uplinks_reais_completo.jsonl"


def registo(uid: str, received_at: str, **decoded) -> dict:
    """Registo sintético no formato produzido por interpretar_uplink (M1)."""
    return {
        "source": "teste",
        "received_at": received_at,
        "ingested_at": received_at,
        "device": {"application_id": "app-teste", "device_id": "sim-01"},
        "event": {"f_cnt": 1, "f_port": 10, "correlation_ids": [f"gs:uplink:{uid}"]},
        "payload": {"decoded_payload": decoded or None},
        "raw_event_sanitized": {},
    }


class IngestaoTests(TestCase):
    def test_reproducao_da_evidencia_e_idempotente(self):
        call_command("importar_jsonl", str(EVIDENCIA), "--origem", "real", stdout=StringIO())
        n_obs, n_tent = Observacao.objects.count(), Tentativa.objects.count()
        self.assertGreater(n_obs, 0)
        call_command("importar_jsonl", str(EVIDENCIA), "--origem", "real", stdout=StringIO())
        self.assertEqual(Observacao.objects.count(), n_obs)          # observações não se repetem
        self.assertEqual(Tentativa.objects.count(), 2 * n_tent)      # tentativas podem repetir-se
        self.assertTrue(Observacao.objects.filter(modo_aquisicao="replay", origem="real").exists())

    def test_mesmo_valor_eventos_diferentes_sao_duas_observacoes(self):
        registar_uplink(registo("A", "2026-11-17T10:00:00Z", temperature=20.0))
        registar_uplink(registo("B", "2026-11-17T10:05:00Z", temperature=20.0))
        self.assertEqual(Observacao.objects.filter(grandeza="temperature").count(), 2)

    def test_ausente_nao_vira_zero(self):
        registar_uplink(registo("A", "2026-11-17T10:00:00Z", temperature=None, humidity=50))
        obs = Observacao.objects.get(grandeza="temperature")
        self.assertIsNone(obs.valor)
        self.assertEqual(obs.qualidade, "missing")

    def test_invalido_rejeita_campo_sem_parar_os_restantes(self):
        r = registar_uplink(registo("A", "2026-11-17T10:00:00Z", temperature="25", humidity=500, co2=800))
        self.assertEqual(r.observacoes_criadas, 1)
        self.assertEqual(
            {(m["campo"], m["motivo"]) for m in r.motivos},
            {("temperature", "tipo_invalido"), ("humidity", "fora_do_intervalo")},
        )

    def test_campos_nao_contratados_e_pir_sao_ignorados(self):
        registar_uplink(registo("A", "2026-11-17T10:00:00Z", co2=800, pir=1, tvoc=3))
        self.assertEqual(set(Observacao.objects.values_list("grandeza", flat=True)), {"co2"})

    def test_chegada_fora_de_ordem(self):
        registar_uplink(registo("NOVO", "2026-11-17T11:00:00Z", co2=900))
        registar_uplink(registo("VELHO", "2026-11-17T10:00:00Z", co2=500))
        self.assertTrue(Observacao.objects.get(chave_evento="gs:uplink:VELHO").chegada_atrasada)
        self.assertFalse(Observacao.objects.get(chave_evento="gs:uplink:NOVO").chegada_atrasada)


class ApiTests(TestCase):
    def setUp(self):
        for i, (uid, t, v) in enumerate([
            ("A", "2026-11-17T10:01:00Z", 500), ("B", "2026-11-17T10:10:00Z", 700),
            ("C", "2026-11-17T10:20:00Z", 900), ("D", "2026-11-17T09:00:00Z", 400),  # D chega atrasada
        ]):
            registar_uplink(registo(uid, t, co2=v))
        self.leitor = User.objects.create_user("leitor", password="x")
        self.operador = User.objects.create_user("operador", password="x")
        self.operador.user_permissions.add(Permission.objects.get(codename="add_observacao"))
        self.api = APIClient()

    def test_anonimo_recebe_401(self):
        self.assertEqual(self.api.get("/api/observacoes/").status_code, 401)

    def test_filtro_por_dispositivo_e_intervalo(self):
        self.api.force_authenticate(self.leitor)
        r = self.api.get("/api/observacoes/", {"device": "sim-01", "grandeza": "co2",
                                                "desde": "2026-11-17T10:00:00Z", "ate": "2026-11-17T10:20:00Z"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([o["valor"] for o in r.json()["results"]], [500, 700])  # [desde, ate) por tempo

    def test_datas_invalidas_dao_400(self):
        self.api.force_authenticate(self.leitor)
        for params in ({"desde": "ontem"}, {"desde": "2026-11-17T10:00:00"},
                       {"desde": "2026-11-18T00:00:00Z", "ate": "2026-11-17T00:00:00Z"}):
            with self.subTest(params=params):
                r = self.api.get("/api/observacoes/", params)
                self.assertEqual(r.status_code, 400)
                self.assertIn("erro", r.json())

    def test_ultima_usa_tempo_e_nao_ordem_de_insercao(self):
        self.api.force_authenticate(self.leitor)
        r = self.api.get("/api/dispositivos/sim-01/ultima/").json()
        self.assertEqual(r["observacoes"]["co2"]["valor"], 900)   # não 400 (a última inserida)
        self.assertTrue(r["observacoes"]["co2"]["desatualizada"])   # dados de 2026-11-17

    def test_agregacao(self):
        self.api.force_authenticate(self.leitor)
        r = self.api.get("/api/agregacoes/", {"device": "sim-01", "grandeza": "co2", "janela": 15})
        self.assertEqual(r.status_code, 200)
        janelas = r.json()["janelas"]
        self.assertEqual([(j["inicio"], j["n"], j["media"]) for j in janelas], [
            ("2026-11-17T09:00:00Z", 1, 400), ("2026-11-17T10:00:00Z", 2, 600), ("2026-11-17T10:15:00Z", 1, 900),
        ])
        self.assertEqual(r.json()["unidade"], "ppm")

    def test_ingestao_autorizada_e_rejeitada(self):
        corpo = registo("NOVO", "2026-11-17T12:00:00Z", co2=1000)
        self.api.force_authenticate(self.leitor)
        self.assertEqual(self.api.post("/api/ingestao/", corpo, format="json").status_code, 403)
        self.api.force_authenticate(self.operador)
        self.assertEqual(self.api.post("/api/ingestao/", corpo, format="json").status_code, 201)
        repetido = self.api.post("/api/ingestao/", corpo, format="json")
        self.assertEqual((repetido.status_code, repetido.json()["estado"]), (200, "duplicada"))


class AgregacaoAlternativasTests(TestCase):
    """R09: as duas alternativas dão o mesmo resultado com os mesmos dados."""

    def test_resultados_iguais(self):
        rng = random.Random(42)
        base = datetime(2026, 11, 17, tzinfo=timezone.utc)
        pontos = [(base + timedelta(seconds=rng.randint(0, 86400)), rng.choice([None, rng.uniform(400, 2000)]))
                  for _ in range(2000)]
        for janela in (5, 15, 60):
            self.assertEqual(agregar_dicionario(copy.copy(pontos), janela), agregar_ordenado(copy.copy(pontos), janela))
