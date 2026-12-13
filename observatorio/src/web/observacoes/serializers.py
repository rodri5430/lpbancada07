from rest_framework import serializers

from .models import Dispositivo, Observacao


class DispositivoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dispositivo
        fields = ["id", "application_id", "device_id", "dev_eui"]


class ObservacaoSerializer(serializers.ModelSerializer):
    device_id = serializers.CharField(source="dispositivo.device_id", read_only=True)
    # Explicita ao cliente que o tempo apresentado é o de receção, não de medição.
    base_temporal = serializers.SerializerMethodField()
    tipo = serializers.SerializerMethodField()

    class Meta:
        model = Observacao
        fields = [
            "id", "device_id", "chave_evento", "grandeza", "valor", "unidade", "qualidade",
            "measured_at", "received_at", "ingested_at", "base_temporal",
            "origem", "modo_aquisicao", "chegada_atrasada", "tipo",
        ]

    def get_base_temporal(self, obj) -> str:
        return "measured_at" if obj.measured_at else "received_at (aproximação: receção no TTS)"

    def get_tipo(self, obj) -> str:
        return "medicao"  # distingue de "estimativa"/"simulacao" (M3)
