from django.urls import path
from .views import lista_vagas, detalhes_vaga, cadastrar_vaga, cadastrar_empresa

app_name = 'vagas'

urlpatterns = [
    path('', lista_vagas, name='listar'),
    path('cadastrar/', cadastrar_vaga, name='cadastrar'),
    path('<int:pk>/', detalhes_vaga, name='detalhes'),
    path('empresa/cadastrar/', cadastrar_empresa, name='cadastrar_empresa'),
]
