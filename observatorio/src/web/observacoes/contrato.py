"""Contrato de domínio das grandezas aceites (R05 aplicado aos campos do sensor).

ATENÇÃO: as unidades e limites abaixo são uma PROPOSTA a confirmar com o
docente/documentação do HKT IAQ-900 O3. O decoded_payload observado vem de um
Payload Formatter do IAQ-1000 (ver r04_mqtt/docs/ANALISE_PAYLOADER.md), cuja
compatibilidade não está confirmada. Só entram grandezas listadas aqui: campos
não listados são ignorados (não se infere uma grandeza pelo nome).

`pir` (presença) fica deliberadamente fora: o enunciado proíbe inferências de
ocupação (secção 9).
"""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RegraGrandeza:
    unidade: str
    minimo: float
    maximo: float
    fator: float = 1.0  # fator de conversão explícito payload -> unidade (1.0 = nenhum)


GRANDEZAS: dict[str, RegraGrandeza] = {
    "temperature": RegraGrandeza("°C", -20.0, 60.0),
    "humidity": RegraGrandeza("%RH", 0.0, 100.0),
    "co2": RegraGrandeza("ppm", 0.0, 10000.0),
    "pm2_5": RegraGrandeza("µg/m³", 0.0, 1000.0),
    "pm10": RegraGrandeza("µg/m³", 0.0, 1000.0),
    "pressure": RegraGrandeza("hPa", 300.0, 1100.0),
}

# Campos que identificam uma mensagem de configuração/estado (não medições).
# Observado em 2026-11-17: payload com soft_ver/hard_ver/temperature_unit.
CAMPOS_CONFIGURACAO = {"soft_ver", "hard_ver", "sync_interval", "temperature_unit"}


class ValorInvalido(ValueError):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def normalizar_valor(grandeza: str, valor: object) -> float | None:
    """Mesmas regras S1–S3 do GL02 + limite físico configurado.

    None -> None (ausente, NUNCA zero); bool/str/outros -> tipo_invalido;
    NaN/inf -> nao_finito; fora do intervalo -> fora_do_intervalo.
    """
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValorInvalido("tipo_invalido")
    if not math.isfinite(valor):
        raise ValorInvalido("nao_finito")
    regra = GRANDEZAS[grandeza]
    convertido = float(valor) * regra.fator
    if not regra.minimo <= convertido <= regra.maximo:
        raise ValorInvalido("fora_do_intervalo")
    return convertido
