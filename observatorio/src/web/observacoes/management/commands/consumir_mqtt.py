"""Consumidor MQTT que grava na base de dados. Corre como processo separado da API.

Uso (num terminal distinto do runserver):
    python manage.py consumir_mqtt [--origem real|synthetic] [--jsonl caminho]

A configuração da ligação (MQTT_HOST, MQTT_USERNAME, ...) vem do .env do
consumidor R04 (omissão: ../r04_mqtt/.env, ou R04_ENV_PATH). Nunca é registada.
O TTS usa QoS 0: mensagens perdidas durante uma interrupção não são recuperadas.
"""

import logging
import os
import ssl
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from observacoes.consumidor import R04_RAIZ, preparar_caminho_r04, processar_mensagem
from observacoes.models import OrigemDados


class Command(BaseCommand):
    help = "Subscreve o The Things Stack por MQTT e persiste os uplinks."

    def add_arguments(self, parser):
        parser.add_argument("--origem", choices=OrigemDados.values, default=OrigemDados.REAL)
        parser.add_argument("--jsonl", type=Path, default=None, help="Guardar também cada registo em JSONL")

    def handle(self, *args, origem, jsonl, **opcoes):
        preparar_caminho_r04()
        import paho.mqtt.client as mqtt
        from observatorio.consumer.config import ConfiguracaoInvalida, carregar_configuracao

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        log = logging.getLogger("observatorio.consumidor")
        env = Path(os.getenv("R04_ENV_PATH") or R04_RAIZ / ".env")
        try:
            cfg = carregar_configuracao(env if env.is_file() else None)
        except ConfiguracaoInvalida as erro:
            raise CommandError(f"Configuração MQTT inválida: {erro}") from erro

        cliente = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=cfg.client_id, protocol=mqtt.MQTTv311,
        )
        cliente.username_pw_set(cfg.username, cfg.password)
        cliente.tls_set_context(ssl.create_default_context())
        cliente.tls_insecure_set(False)

        def ao_ligar(client, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                log.error("Ligação MQTT recusada: %s", reason_code)
                return
            client.subscribe(cfg.topic, qos=0)
            log.info("Subscrição ativa em %s (origem=%s)", cfg.topic, origem)

        def ao_receber(client, userdata, mensagem):
            try:
                processar_mensagem(mensagem.topic, mensagem.payload, origem=origem, destino_jsonl=jsonl)
            except Exception:  # noqa: BLE001 - um erro inesperado não pode matar o consumidor
                log.exception("Erro inesperado ao processar mensagem; tópico=%s", mensagem.topic)

        cliente.on_connect = ao_ligar
        cliente.on_message = ao_receber
        cliente.connect(cfg.host, cfg.port, cfg.keepalive)
        try:
            cliente.loop_forever()  # religa automaticamente após quedas
        except KeyboardInterrupt:
            log.info("Consumidor interrompido pelo utilizador")
