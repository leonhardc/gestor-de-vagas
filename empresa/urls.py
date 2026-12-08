from django.urls import path
from .views import (
    lista_vagas, explorar_vagas, detalhes_vaga, editar_vaga, salvar_vaga, cadastrar_vaga, cadastrar_empresa,
    lista_candidaturas, nova_candidatura, registrar_candidatura, editar_candidatura,
    melhorar_curriculo, salvar_vaga_externa,
)

app_name = 'vagas'

urlpatterns = [
    path('', lista_vagas, name='listar'),
    path('explorar/', explorar_vagas, name='explorar'),
    path('explorar/<int:radar_id>/salvar/', salvar_vaga_externa, name='salvar_externa'),
    path('candidaturas/', lista_candidaturas, name='candidaturas'),
    path('candidaturas/nova/', nova_candidatura, name='nova_candidatura'),
    path('candidaturas/<int:pk>/editar/', editar_candidatura, name='editar_candidatura'),
    path('cadastrar/', cadastrar_vaga, name='cadastrar'),
    path('<int:pk>/', detalhes_vaga, name='detalhes'),
    path('<int:pk>/editar/', editar_vaga, name='editar'),
    path('<int:pk>/salvar/', salvar_vaga, name='salvar'),
    path('<int:pk>/candidatura/', registrar_candidatura, name='registrar_candidatura'),
    path('<int:pk>/curriculo/', melhorar_curriculo, name='melhorar_curriculo'),
    path('empresa/cadastrar/', cadastrar_empresa, name='cadastrar_empresa'),
]
