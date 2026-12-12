from django.urls import path

from . import views

urlpatterns = [
    path("dispositivos/", views.DispositivoList.as_view(), name="dispositivos"),
    path("dispositivos/<str:device_id>/ultima/", views.UltimaObservacao.as_view(), name="ultima"),
    path("observacoes/", views.ObservacaoList.as_view(), name="observacoes"),
    path("agregacoes/", views.Agregacao.as_view(), name="agregacoes"),
    path("ingestao/", views.Ingestao.as_view(), name="ingestao"),
]
