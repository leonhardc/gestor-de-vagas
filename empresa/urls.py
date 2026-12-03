from django.urls import path
from .views import lista_vagas, detalhes_vaga, editar_vaga, salvar_vaga, cadastrar_vaga, cadastrar_empresa

app_name = 'vagas'

urlpatterns = [
    path('', lista_vagas, name='listar'),
    path('explorar/', lista_vagas, {'explorar': True}, name='explorar'),
    path('cadastrar/', cadastrar_vaga, name='cadastrar'),
    path('<int:pk>/', detalhes_vaga, name='detalhes'),
    path('<int:pk>/editar/', editar_vaga, name='editar'),
    path('<int:pk>/salvar/', salvar_vaga, name='salvar'),
    path('empresa/cadastrar/', cadastrar_empresa, name='cadastrar_empresa'),
]
