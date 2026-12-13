"""API de consulta (R07, R08) e operação protegida de ingestão (R13).

Erros devolvem sempre {"erro": <código>, "detalhe": <texto>} com 400/401/403/404.
"""

from datetime import timedelta

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .agregacao import ALGORITMOS
from .contrato import GRANDEZAS
from .ingestao import RegistoInvalido, registar_uplink
from .models import Dispositivo, ModoAquisicao, Observacao, OrigemDados, Tentativa
from .serializers import DispositivoSerializer, ObservacaoSerializer


def _erro(codigo: str, detalhe: str) -> ValidationError:
    return ValidationError({"erro": codigo, "detalhe": detalhe})


def _intervalo(request):
    """Lê ?desde=&ate= (ISO 8601 com fuso, ex. 2026-11-17T10:00:00Z)."""
    resultado = []
    for nome in ("desde", "ate"):
        bruto = request.query_params.get(nome)
        if bruto is None:
            resultado.append(None)
            continue
        valor = parse_datetime(bruto.replace(" ", "+"))  # '+' em URLs chega como espaço
        if valor is None or timezone.is_naive(valor):
            raise _erro("data_invalida", f"'{nome}' tem de ser ISO 8601 com fuso horário")
        resultado.append(valor)
    desde, ate = resultado
    if desde and ate and desde > ate:
        raise _erro("intervalo_invalido", "'desde' é posterior a 'ate'")
    return desde, ate


def _filtrar(request):
    qs = Observacao.objects.select_related("dispositivo")
    device = request.query_params.get("device")
    grandeza = request.query_params.get("grandeza")
    if device:
        qs = qs.filter(dispositivo__device_id=device)
    if grandeza:
        if grandeza not in GRANDEZAS:
            raise _erro("grandeza_desconhecida", f"Admitidas: {', '.join(GRANDEZAS)}")
        qs = qs.filter(grandeza=grandeza)
    desde, ate = _intervalo(request)
    if desde:
        qs = qs.filter(received_at__gte=desde)
    if ate:
        qs = qs.filter(received_at__lt=ate)  # intervalo semiaberto [desde, ate)
    return qs.order_by("received_at", "id")


class DispositivoList(generics.ListAPIView):
    queryset = Dispositivo.objects.order_by("id")
    serializer_class = DispositivoSerializer


class ObservacaoList(generics.ListAPIView):
    """GET /api/observacoes/?device=&grandeza=&desde=&ate=&limit=&offset="""

    serializer_class = ObservacaoSerializer

    def get_queryset(self):
        return _filtrar(self.request)


class UltimaObservacao(APIView):
    """GET /api/dispositivos/<device_id>/ultima/ — última por grandeza, com desatualização."""

    def get(self, request, device_id: str):
        dispositivo = get_object_or_404(Dispositivo, device_id=device_id)
        limite = timedelta(minutes=settings.OBSERVATORIO["LIMITE_DESATUALIZACAO_MIN"])
        agora = timezone.now()
        resultado = {}
        for grandeza in GRANDEZAS:
            obs = (
                dispositivo.observacoes.filter(grandeza=grandeza)
                .order_by("-received_at", "-id")  # por tempo, não por ordem de inserção
                .first()
            )
            if obs is None:
                continue
            dados = ObservacaoSerializer(obs).data
            dados["idade_min"] = round((agora - obs.received_at).total_seconds() / 60, 1)
            dados["desatualizada"] = agora - obs.received_at > limite
            resultado[grandeza] = dados
        return Response({
            "device_id": device_id,
            "regra_desatualizacao_min": settings.OBSERVATORIO["LIMITE_DESATUALIZACAO_MIN"],
            "observacoes": resultado,
        })


class Agregacao(APIView):
    """GET /api/agregacoes/?device=&grandeza=&janela=15&desde=&ate=&algoritmo=dicionario|ordenado"""

    def get(self, request):
        if not request.query_params.get("device") or not request.query_params.get("grandeza"):
            raise _erro("parametro_em_falta", "'device' e 'grandeza' são obrigatórios")
        try:
            janela = int(request.query_params.get("janela", "15"))
        except ValueError:
            raise _erro("janela_invalida", "janela tem de ser inteiro (minutos)")
        if janela not in settings.OBSERVATORIO["JANELAS_MIN"]:
            raise _erro("janela_invalida", f"Admitidas: {settings.OBSERVATORIO['JANELAS_MIN']}")
        algoritmo = request.query_params.get("algoritmo", "dicionario")
        if algoritmo not in ALGORITMOS:
            raise _erro("algoritmo_invalido", f"Admitidos: {', '.join(ALGORITMOS)}")
        qs = _filtrar(request)
        pontos = list(qs.values_list("received_at", "valor"))
        grandeza = request.query_params["grandeza"]
        return Response({
            "device_id": request.query_params["device"],
            "grandeza": grandeza,
            "unidade": GRANDEZAS[grandeza].unidade,
            "janela_min": janela,
            "base_temporal": "received_at (aproximação: receção no TTS)",
            "tipo": "agregacao_de_medicoes",
            "janelas": ALGORITMOS[algoritmo](pontos, janela),
        })


class PodeIngerir(permissions.BasePermission):
    """Só utilizadores com a permissão Django 'observacoes.add_observacao'."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.has_perm("observacoes.add_observacao"))


class Ingestao(APIView):
    """POST /api/ingestao/?origem=real|synthetic — corpo: registo interpretado (formato JSONL M1)."""

    permission_classes = [permissions.IsAuthenticated, PodeIngerir]

    def post(self, request):
        origem = request.query_params.get("origem", OrigemDados.REAL)
        if origem not in OrigemDados.values:
            raise _erro("origem_invalida", f"Admitidas: {', '.join(OrigemDados.values)}")
        if not isinstance(request.data, dict):
            raise _erro("formato_invalido", "O corpo tem de ser um objeto JSON")
        try:
            r = registar_uplink(dict(request.data), origem=origem, modo=ModoAquisicao.CORRENTE)
        except RegistoInvalido as erro:
            raise _erro("registo_invalido", str(erro))
        codigo = status.HTTP_201_CREATED if r.estado == Tentativa.Estado.ACEITE else status.HTTP_200_OK
        return Response(
            {"estado": r.estado, "chave_evento": r.chave_evento,
             "observacoes_criadas": r.observacoes_criadas, "motivos": r.motivos},
            status=codigo,
        )
