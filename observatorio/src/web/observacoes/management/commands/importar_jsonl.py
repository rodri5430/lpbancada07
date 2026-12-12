"""Reproduz um ficheiro JSONL guardado pelo consumidor (M1) para a base de dados.

Uso:
    python manage.py importar_jsonl ../r04_mqtt/docs/evidencia/uplinks_reais_completo.jsonl --origem real

As linhas são marcadas como modo "replay": conservam a origem real, mas ficam
assinaladas como reprodução (secção 4.3). Correr duas vezes não cria
observações novas (R06).
"""

import json
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from observacoes.ingestao import RegistoInvalido, registar_uplink
from observacoes.models import ModoAquisicao, OrigemDados


class Command(BaseCommand):
    help = "Importa (reproduz) um ficheiro JSONL de uplinks interpretados."

    def add_arguments(self, parser):
        parser.add_argument("ficheiro", type=Path)
        parser.add_argument("--origem", choices=[c.value for c in OrigemDados], required=True)

    def handle(self, *args, ficheiro: Path, origem: str, **opts):
        if not ficheiro.is_file():
            raise CommandError(f"Ficheiro não encontrado: {ficheiro}")
        estados: Counter[str] = Counter()
        observacoes = 0
        with ficheiro.open(encoding="utf-8") as fonte:
            for numero, linha in enumerate(fonte, 1):
                if not linha.strip():
                    continue
                try:
                    resultado = registar_uplink(json.loads(linha), origem=origem, modo=ModoAquisicao.REPRODUCAO)
                except (json.JSONDecodeError, RegistoInvalido) as erro:
                    estados["linha_invalida"] += 1
                    self.stderr.write(f"linha {numero}: {type(erro).__name__}")
                    continue  # uma linha má não interrompe as seguintes (R05)
                estados[resultado.estado] += 1
                observacoes += resultado.observacoes_criadas
        self.stdout.write(json.dumps({"tentativas": dict(estados), "observacoes_criadas": observacoes}))
