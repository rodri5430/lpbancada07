"""Processamento de uma mensagem MQTT: interpretação (R04) + persistência (R06/R07).

Separado do cliente MQTT para poder ser testado sem rede. Usa a interpretação
estrutural do módulo r04_mqtt (`interpretar_uplink`) e `registar_uplink`.
Uma mensagem inválida ou uma falha da base de dados regista-se no log e NÃO
interrompe o consumidor (R05); as seguintes continuam a ser processadas.
"""

import logging
import sys
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, close_old_connections

from .ingestao import RegistoInvalido, registar_uplink
from .models import ModoAquisicao, OrigemDados

LOGGER = logging.getLogger("observatorio.consumidor")

R04_RAIZ = Path(settings.BASE_DIR).parent / "r04_mqtt"


def preparar_caminho_r04() -> None:
    """Torna importável `observatorio.consumer` (r04_mqtt/src) sem o instalar."""
    src = str(R04_RAIZ / "src")
    if src not in sys.path:
        sys.path.insert(0, src)


def processar_mensagem(topic: str, payload: bytes, *, origem: str = OrigemDados.REAL, destino_jsonl=None) -> str:
    """Devolve o estado da tentativa ou 'ignorada:<motivo>' / 'erro_bd'."""
    preparar_caminho_r04()
    from observatorio.consumer.event import UplinkInvalido, interpretar_uplink
    from observatorio.consumer.storage import guardar_jsonl

    try:
        registo = interpretar_uplink(topic, payload)
    except UplinkInvalido as erro:
        LOGGER.warning("Mensagem ignorada (%s); tópico=%s", erro, topic)
        return f"ignorada:{erro}"

    if destino_jsonl is not None:
        try:
            guardar_jsonl(destino_jsonl, registo)  # cópia em bruto (M1), útil para reprodução
        except OSError as erro:
            LOGGER.warning("Não foi possível escrever o JSONL (%s)", type(erro).__name__)

    close_old_connections()  # processo longo: evita ligações expiradas à BD
    try:
        resultado = registar_uplink(registo, origem=origem, modo=ModoAquisicao.CORRENTE)
    except RegistoInvalido as erro:
        LOGGER.warning("Registo inválido (%s); tópico=%s", erro, topic)
        return f"ignorada:{erro}"
    except DatabaseError as erro:
        LOGGER.error("Falha de base de dados (%s); mensagem não persistida", type(erro).__name__)
        return "erro_bd"

    LOGGER.info(
        "Uplink %s: dispositivo=%s evento=%s observações=%d",
        resultado.estado, registo["device"]["device_id"], resultado.chave_evento, resultado.observacoes_criadas,
    )
    return resultado.estado
