# M2 — Persistência e API Django (bancada 07)

Esqueleto inicial da M2. Partilha o formato de dados do consumidor R04 (M1):
cada linha JSONL produzida por `interpretar_uplink` é o "registo" que a ingestão persiste.

## Arranque (Linux / Raspberry Pi)

```bash
cd src/web
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # preencher DJANGO_SECRET_KEY (ver abaixo)
python -c "import secrets; print(secrets.token_urlsafe(50))"   # gera a chave
python manage.py migrate
python manage.py test -v 2        # 13 testes
python manage.py importar_jsonl ../r04_mqtt/docs/evidencia/uplinks_reais_completo.jsonl --origem real
python manage.py createsuperuser
python manage.py runserver
```

## Ensaio de reinício (R06 + R07)

1. `importar_jsonl ...` → anotar `observacoes_criadas` (12 com a evidência de 17/11).
2. Parar o servidor (Ctrl+C). Voltar a arrancar `runserver`.
3. `GET /api/observacoes/` → as 12 continuam lá (base de dados em ficheiro).
4. Repetir `importar_jsonl ...` → `{"tentativas": {"duplicada": 11}, "observacoes_criadas": 0}`.

## Utilizadores e permissões (R13)

| Perfil | Como criar | Pode |
|---|---|---|
| anónimo | — | nada (401) |
| leitor | utilizador normal | `GET` de toda a API |
| operador | utilizador com permissão `observacoes.add_observacao` (no /admin/) | `GET` + `POST /api/ingestao/` |

Token: `POST /api/token/` com `username` e `password` → `{"token": "..."}`.
Usar em todos os pedidos: `Authorization: Token <token>`.

## Endpoints

| Método e caminho | Parâmetros | Resposta |
|---|---|---|
| `GET /api/dispositivos/` | `limit`, `offset` | lista de dispositivos |
| `GET /api/observacoes/` | `device`, `grandeza`, `desde`, `ate` (ISO 8601 com fuso, intervalo `[desde, ate)`), `limit`, `offset` | lista paginada, ordenada por `received_at` |
| `GET /api/dispositivos/<device_id>/ultima/` | — | última observação por grandeza + `idade_min` + `desatualizada` (regra `LIMITE_DESATUALIZACAO_MIN`) |
| `GET /api/agregacoes/` | `device`*, `grandeza`*, `janela` (5, 15, 60, 1440 min), `desde`, `ate`, `algoritmo` (`dicionario`/`ordenado`) | n, ausentes, média, mín., máx. por janela |
| `POST /api/ingestao/` | `origem` (`real`/`synthetic`); corpo = registo JSON | 201 aceite; 200 duplicada/sem medições/rejeitada |

Exemplo:
```bash
curl -H "Authorization: Token $T" \
  "http://127.0.0.1:8000/api/observacoes/?device=estgoh-lp-2627-b07&grandeza=co2&desde=2026-11-17T10:00:00Z&ate=2026-11-17T11:00:00Z"
```

## Erros

| Código | Quando | Corpo |
|---|---|---|
| 400 | data não ISO/sem fuso, `desde > ate`, grandeza/janela/algoritmo desconhecidos, corpo inválido | `{"erro": "<codigo>", "detalhe": "..."}` |
| 401 | sem credenciais / token inválido | `{"detail": "..."}` |
| 403 | autenticado sem permissão | `{"detail": "..."}` |
| 404 | dispositivo inexistente | `{"detail": "..."}` |

## Decisões a justificar no relatório

- **Chave de evento**: `gs:uplink:<ULID>` do TTS; fallback sha256(device|received_at|frm_payload). Não `f_cnt` (reinicia — observado 26,27,28 → 1,2) nem gateway (um uplink chega a vários gateways).
- **Idempotência na BD**: restrição única `(chave_evento, grandeza)`.
- **Tempos**: `measured_at` fica `null` (o sensor não o envia); análise usa `received_at` do TTS como aproximação, em UTC.
- **Dados atrasados**: aceites, marcados `chegada_atrasada`; "última" usa o tempo, não a ordem de inserção.
- **Contrato de grandezas** (`observacoes/contrato.py`): unidades e limites são PROPOSTA a confirmar com o docente; `pir` excluído (inferência de ocupação).
- **Mensagens de configuração** (com `soft_ver`/`hard_ver`...) não geram observações.

## Por fazer (M2)

- Ligar o consumidor MQTT (R04) a `observacoes.ingestao.registar_uplink` (comando `consumir_mqtt`).
- Benchmark R09 (`dicionario` vs `ordenado`) com volumes crescentes, registar tempos.
- Página Django simples de monitorização (opcional; a API já cobre R08).
- Confirmar base de dados do ambiente-base (PostgreSQL?) e unidades do sensor.
