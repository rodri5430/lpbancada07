"""Agregação por janela temporal (R08) com duas alternativas para R09.

Ambas recebem a mesma lista de (instante, valor|None) e devolvem o mesmo
resultado, para comparar desempenho com dados iguais:

- agregar_dicionario: uma passagem, buckets num dict -> O(n) + ordenação dos buckets.
- agregar_ordenado:   ordena por instante e usa itertools.groupby -> O(n log n).

Valores None (ausentes) não entram na média/min/máx, mas são contados.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from itertools import groupby

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def inicio_janela(instante: datetime, minutos: int) -> datetime:
    segundos = minutos * 60
    decorridos = int((instante - EPOCH).total_seconds())
    return EPOCH + timedelta(seconds=decorridos - decorridos % segundos)


def _resumo(inicio: datetime, minutos: int, valores: list[float | None]) -> dict:
    presentes = [v for v in valores if v is not None]
    return {
        "inicio": inicio.isoformat().replace("+00:00", "Z"),
        "fim": (inicio + timedelta(minutes=minutos)).isoformat().replace("+00:00", "Z"),
        "n": len(presentes),
        "ausentes": len(valores) - len(presentes),
        "media": sum(presentes) / len(presentes) if presentes else None,
        "minimo": min(presentes) if presentes else None,
        "maximo": max(presentes) if presentes else None,
    }


def agregar_dicionario(pontos: Iterable[tuple[datetime, float | None]], minutos: int) -> list[dict]:
    buckets: dict[datetime, list[float | None]] = {}
    for instante, valor in pontos:
        buckets.setdefault(inicio_janela(instante, minutos), []).append(valor)
    return [_resumo(k, minutos, buckets[k]) for k in sorted(buckets)]


def agregar_ordenado(pontos: Iterable[tuple[datetime, float | None]], minutos: int) -> list[dict]:
    ordenados = sorted(pontos, key=lambda p: p[0])
    return [
        _resumo(inicio, minutos, [v for _, v in grupo])
        for inicio, grupo in groupby(ordenados, key=lambda p: inicio_janela(p[0], minutos))
    ]


ALGORITMOS = {"dicionario": agregar_dicionario, "ordenado": agregar_ordenado}
