"""Testes M2 de integração e interrupção (R06, R07, R12).

Usam as mensagens reais de 17/11/2026 guardadas na M1, em modo reprodução.
"""

import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from observacoes.ingestao import registar_uplink
from observacoes.models import Observacao, Tentativa

from .test_m2 import EVIDENCIA, registo

DEVICE = "estgoh-lp-2627-b07"


class IntegracaoTests(TestCase):
    """Percurso completo: ficheiro JSONL -> validação -> base de dados -> API."""

    def test_mensagens_reais_chegam_a_api(self):
        call_command("importar_jsonl", str(EVIDENCIA), "--origem", "real", stdout=StringIO())
        api = APIClient()
        api.force_authenticate(User.objects.create_user("leitor", password="x"))

        lista = api.get("/api/observacoes/", {"device": DEVICE}).json()
        self.assertEqual(lista["count"], 12)
        self.assertEqual({o["origem"] for o in lista["results"]}, {"real"})
        self.assertEqual({o["modo_aquisicao"] for o in lista["results"]}, {"replay"})

        ultima = api.get(f"/api/dispositivos/{DEVICE}/ultima/").json()
        self.assertEqual(ultima["observacoes"]["co2"]["valor"], 2318)

        agregado = api.get("/api/agregacoes/", {"device": DEVICE, "grandeza": "co2", "janela": 60}).json()
        self.assertEqual(agregado["janelas"][0]["n"], 2)
        self.assertEqual(agregado["janelas"][0]["media"], (2409 + 2318) / 2)


class InterrupcaoTests(TestCase):
    def test_falha_a_meio_nao_deixa_dados_parciais(self):
        mensagem = registo("FALHA", "2026-11-17T10:00:00Z", temperature=20.0, humidity=50)
        criar = Observacao.objects.create
        chamadas = []

        def falhar_na_segunda(**campos):
            chamadas.append(campos)
            if len(chamadas) == 2:
                raise RuntimeError("interrupção simulada")
            return criar(**campos)

        with mock.patch.object(Observacao.objects, "create", side_effect=falhar_na_segunda):
            with self.assertRaises(RuntimeError):
                registar_uplink(mensagem)

        self.assertEqual(Observacao.objects.count(), 0)
        self.assertEqual(Tentativa.objects.count(), 0)

        # Depois da falha, a mesma mensagem é processada por inteiro.
        self.assertEqual(registar_uplink(mensagem).observacoes_criadas, 2)

    def test_linha_corrompida_nao_interrompe_as_seguintes(self):
        boa = json.dumps(registo("BOA", "2026-11-17T10:00:00Z", co2=600))
        with tempfile.TemporaryDirectory() as pasta:
            ficheiro = Path(pasta) / "misto.jsonl"
            ficheiro.write_text('{"cortada": \n' + boa + "\n", encoding="utf-8")
            call_command("importar_jsonl", str(ficheiro), "--origem", "synthetic",
                         stdout=StringIO(), stderr=StringIO())
        self.assertEqual(Observacao.objects.count(), 1)
