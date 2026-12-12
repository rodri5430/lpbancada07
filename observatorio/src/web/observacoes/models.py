"""Modelo relacional do observatório (R07).

Três entidades:
- Dispositivo: identificação estável (aplicação + device_id), sem pessoas.
- Tentativa: cada entrega recebida/reproduzida. PODE repetir-se (registo de tentativas).
- Observacao: uma grandeza aceite de um evento. NÃO se repete: a restrição
  única (chave_evento, grandeza) garante idempotência na própria base de dados (R06).
"""

from django.db import models


class Dispositivo(models.Model):
    application_id = models.CharField(max_length=100)
    device_id = models.CharField(max_length=100)
    dev_eui = models.CharField(max_length=32, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["application_id", "device_id"], name="dispositivo_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.application_id}/{self.device_id}"


class OrigemDados(models.TextChoices):
    REAL = "real", "Real"
    SINTETICO = "synthetic", "Sintético"


class ModoAquisicao(models.TextChoices):
    CORRENTE = "live", "Aquisição corrente"
    REPRODUCAO = "replay", "Reprodução"


class Tentativa(models.Model):
    """Registo de cada mensagem recebida, aceite ou não."""

    class Estado(models.TextChoices):
        ACEITE = "aceite", "Aceite (gerou observações novas)"
        DUPLICADA = "duplicada", "Evento já processado"
        SEM_MEDICOES = "sem_medicoes", "Sem medições (ex.: sem decoded_payload ou configuração)"
        REJEITADA = "rejeitada", "Rejeitada"

    chave_evento = models.CharField(max_length=200, db_index=True)
    dispositivo = models.ForeignKey(Dispositivo, null=True, on_delete=models.PROTECT, related_name="tentativas")
    received_at = models.DateTimeField(null=True, help_text="Instante de receção indicado pelo TTS")
    ingested_at = models.DateTimeField(help_text="Instante em que o consumidor processou a mensagem")
    f_cnt = models.IntegerField(null=True)
    origem = models.CharField(max_length=20, choices=OrigemDados.choices)
    modo_aquisicao = models.CharField(max_length=20, choices=ModoAquisicao.choices)
    estado = models.CharField(max_length=20, choices=Estado.choices)
    motivos = models.JSONField(default=list, blank=True, help_text="Motivos de rejeição por campo")
    evento_sanitizado = models.JSONField(help_text="Evento original sem credenciais/tokens")
    registado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registado_em"]


class Observacao(models.Model):
    class Qualidade(models.TextChoices):
        VALIDA = "valid", "Válida"
        AUSENTE = "missing", "Ausente"

    dispositivo = models.ForeignKey(Dispositivo, on_delete=models.PROTECT, related_name="observacoes")
    chave_evento = models.CharField(max_length=200)
    grandeza = models.CharField(max_length=50)
    valor = models.FloatField(null=True, help_text="None = ausente; nunca convertido em zero")
    unidade = models.CharField(max_length=20)
    qualidade = models.CharField(max_length=10, choices=Qualidade.choices)
    # O sensor/TTS não fornece instante de medição: fica ausente, não é inventado.
    measured_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(help_text="Receção no TTS; usado como aproximação temporal")
    ingested_at = models.DateTimeField()
    origem = models.CharField(max_length=20, choices=OrigemDados.choices)
    modo_aquisicao = models.CharField(max_length=20, choices=ModoAquisicao.choices)
    chegada_atrasada = models.BooleanField(
        default=False,
        help_text="Chegou depois de outra observação mais recente do mesmo dispositivo/grandeza",
    )
    tentativa = models.ForeignKey(Tentativa, on_delete=models.PROTECT, related_name="observacoes")

    class Meta:
        ordering = ["received_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["chave_evento", "grandeza"], name="observacao_unica_por_evento"),
        ]
        indexes = [
            # Consulta típica da API: por dispositivo, grandeza e intervalo temporal.
            models.Index(fields=["dispositivo", "grandeza", "received_at"], name="obs_disp_grand_tempo"),
        ]

    def __str__(self) -> str:
        return f"{self.dispositivo} {self.grandeza}={self.valor} {self.unidade} @ {self.received_at}"
