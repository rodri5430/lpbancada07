from django.contrib import admin

from .models import Dispositivo, Observacao, Tentativa


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    list_display = ["application_id", "device_id", "dev_eui"]


@admin.register(Tentativa)
class TentativaAdmin(admin.ModelAdmin):
    list_display = ["chave_evento", "estado", "origem", "modo_aquisicao", "received_at", "registado_em"]
    list_filter = ["estado", "origem", "modo_aquisicao"]


@admin.register(Observacao)
class ObservacaoAdmin(admin.ModelAdmin):
    list_display = ["dispositivo", "grandeza", "valor", "unidade", "qualidade", "received_at", "chegada_atrasada"]
    list_filter = ["grandeza", "qualidade", "origem", "modo_aquisicao"]
