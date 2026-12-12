"""Serviço de ingestão partilhado pelo consumidor MQTT e pela reprodução (R02, R06).

Recebe o registo produzido por `observatorio.consumer.event.interpretar_uplink`
(o mesmo formato das linhas JSONL guardadas em M1) e persiste-o.

Política de idempotência:
  chave_evento = correlation id "gs:uplink:<ULID>" atribuído pelo TTS a cada
  uplink. Não se usa f_cnt (reinicia após rejoin; observado 26,27,28 -> 1,2)
  nem o gateway (a mesma transmissão chega a vários gateways). Sem esse id,
  usa-se sha256(device_id|received_at|frm_payload). Reproduzir a mesma linha
  gera uma nova Tentativa ("duplicada"), mas nenhuma Observacao nova.

Política de dados atrasados:
  aceites e guardados; ordenação e "última observação" usam received_at,
  nunca a ordem de inserção. São marcados com chegada_atrasada=True.
"""

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
from typing import Any

from django.db import IntegrityError, transaction
from django.utils.dateparse import parse_datetime

from .contrato import CAMPOS_CONFIGURACAO, GRANDEZAS, ValorInvalido, normalizar_valor
from .models import Dispositivo, ModoAquisicao, Observacao, OrigemDados, Tentativa


class RegistoInvalido(ValueError):
    """O registo não tem a estrutura mínima para ser associado a um dispositivo."""


@dataclass
class Resultado:
    estado: str
    chave_evento: str
    observacoes_criadas: int = 0
    motivos: list[dict[str, str]] = field(default_factory=list)


def calcular_chave_evento(registo: dict[str, Any]) -> str:
    for cid in registo.get("event", {}).get("correlation_ids") or []:
        if isinstance(cid, str) and cid.startswith("gs:uplink:"):
            return cid
    base = "|".join(
        str(x)
        for x in (
            registo.get("device", {}).get("device_id"),
            registo.get("received_at"),
            registo.get("payload", {}).get("frm_payload_base64"),
        )
    )
    return "sha256:" + hashlib.sha256(base.encode("utf-8")).hexdigest()


def _data(valor: Any) -> datetime | None:
    if not isinstance(valor, str):
        return None
    try:
        return parse_datetime(valor)  # aceita sufixo Z; nanos são truncados a micros
    except ValueError:
        return None


def registar_uplink(
    registo: dict[str, Any],
    *,
    origem: str = OrigemDados.REAL,
    modo: str = ModoAquisicao.CORRENTE,
) -> Resultado:
    """Persiste uma tentativa e, se for um evento novo, as suas observações."""
    device = registo.get("device") or {}
    if not device.get("device_id") or not device.get("application_id"):
        raise RegistoInvalido("dispositivo_em_falta")

    chave = calcular_chave_evento(registo)
    received_at = _data(registo.get("received_at"))
    ingested_at = _data(registo.get("ingested_at"))
    if ingested_at is None:
        raise RegistoInvalido("ingested_at_invalido")

    with transaction.atomic():
        dispositivo, _ = Dispositivo.objects.get_or_create(
            application_id=device["application_id"],
            device_id=device["device_id"],
            defaults={"dev_eui": device.get("dev_eui") or ""},
        )
        tentativa = Tentativa(
            chave_evento=chave,
            dispositivo=dispositivo,
            received_at=received_at,
            ingested_at=ingested_at,
            f_cnt=registo.get("event", {}).get("f_cnt"),
            origem=origem,
            modo_aquisicao=modo,
            evento_sanitizado=registo.get("raw_event_sanitized") or {},
        )

        if Observacao.objects.filter(chave_evento=chave).exists() or Tentativa.objects.filter(
            chave_evento=chave, estado__in=[Tentativa.Estado.ACEITE, Tentativa.Estado.SEM_MEDICOES]
        ).exists():
            tentativa.estado = Tentativa.Estado.DUPLICADA
            tentativa.save()
            return Resultado(tentativa.estado, chave)

        decoded = (registo.get("payload") or {}).get("decoded_payload")
        if received_at is None:
            tentativa.estado = Tentativa.Estado.REJEITADA
            tentativa.motivos = [{"campo": "received_at", "motivo": "tempo_em_falta"}]
            tentativa.save()
            return Resultado(tentativa.estado, chave, motivos=tentativa.motivos)
        if not isinstance(decoded, dict) or not decoded or CAMPOS_CONFIGURACAO & decoded.keys():
            tentativa.estado = Tentativa.Estado.SEM_MEDICOES
            tentativa.save()
            return Resultado(tentativa.estado, chave)

        tentativa.estado = Tentativa.Estado.ACEITE
        tentativa.save()
        motivos: list[dict[str, str]] = []
        criadas = 0
        for grandeza, regra in GRANDEZAS.items():
            if grandeza not in decoded:
                continue  # campo não enviado: não se cria observação (nem zero)
            try:
                valor = normalizar_valor(grandeza, decoded[grandeza])
            except ValorInvalido as erro:
                motivos.append({"campo": grandeza, "motivo": erro.motivo})
                continue  # rejeita só esta grandeza; as restantes prosseguem
            atrasada = Observacao.objects.filter(
                dispositivo=dispositivo, grandeza=grandeza, received_at__gt=received_at
            ).exists()
            try:
                with transaction.atomic():
                    Observacao.objects.create(
                        dispositivo=dispositivo,
                        chave_evento=chave,
                        grandeza=grandeza,
                        valor=valor,
                        unidade=regra.unidade,
                        qualidade=Observacao.Qualidade.AUSENTE if valor is None else Observacao.Qualidade.VALIDA,
                        measured_at=None,
                        received_at=received_at,
                        ingested_at=ingested_at,
                        origem=origem,
                        modo_aquisicao=modo,
                        chegada_atrasada=atrasada,
                        tentativa=tentativa,
                    )
                    criadas += 1
            except IntegrityError:
                # Rede de segurança: processamento concorrente do mesmo evento.
                pass

        if motivos:
            tentativa.motivos = motivos
            tentativa.save(update_fields=["motivos"])
        if criadas == 0 and motivos:
            tentativa.estado = Tentativa.Estado.REJEITADA
            tentativa.save(update_fields=["estado"])
        return Resultado(tentativa.estado, chave, criadas, motivos)
