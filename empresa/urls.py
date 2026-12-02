from django.urls import path
from .views import lista_vagas, cadastrar_vaga, cadastrar_empresa

app_name = 'vagas'

urlpatterns = [
    path('', lista_vagas, name='listar'),
    path('cadastrar/', cadastrar_vaga, name='cadastrar'),
    path('empresa/cadastrar/', cadastrar_empresa, name='cadastrar_empresa'),
]
