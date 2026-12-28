"""Comparação de desempenho das duas agregações (R09), com dados sintéticos.

Uso:  python manage.py comparar_agregacao
"""

import platform
import random
import timeit
from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand

from observacoes.agregacao import agregar_dicionario, agregar_ordenado


class Command(BaseCommand):
    help = "Mede agregar_dicionario e agregar_ordenado com os mesmos dados."

    def handle(self, *args, **opcoes):
        base = datetime(2026, 11, 17, tzinfo=timezone.utc)
        rng = random.Random(42)
        self.stdout.write(f"Python {platform.python_version()} em {platform.machine()}; melhor de 5; janela 15 min")
        self.stdout.write("pontos | ordem | dicionario (ms) | ordenado (ms)")
        for n in (1_000, 10_000, 100_000):
            ordenados = [(base + timedelta(seconds=30 * i), rng.uniform(400, 2000)) for i in range(n)]
            baralhados = ordenados.copy()
            rng.shuffle(baralhados)
            for nome, pontos in (("por tempo", ordenados), ("baralhada", baralhados)):
                assert agregar_dicionario(pontos, 15) == agregar_ordenado(pontos, 15)
                tempos = [
                    min(timeit.repeat(lambda: f(pontos, 15), number=1, repeat=5)) * 1000
                    for f in (agregar_dicionario, agregar_ordenado)
                ]
                self.stdout.write(f"{n} | {nome} | {tempos[0]:.1f} | {tempos[1]:.1f}")
