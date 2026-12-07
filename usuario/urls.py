from django.urls import path
from .views import (
    login, logout, configuracoes, minha_conta, editar_item_perfil, excluir_item_perfil,
    lista_notificacoes, marcar_notificacoes_lidas, baixar_curriculo,
)

app_name = 'usuario'

urlpatterns = [
    path('login/', login, name='login'),
    path('logout/', logout, name='logout'),
    path('configuracoes/', configuracoes, name='configuracoes'),
    path('minha-conta/', minha_conta, name='minha_conta'),
    path('minha-conta/curriculo/', baixar_curriculo, name='baixar_curriculo'),
    path('notificacoes/', lista_notificacoes, name='notificacoes'),
    path('notificacoes/marcar-lidas/', marcar_notificacoes_lidas, name='marcar_notificacoes_lidas'),
    path('configuracoes/<str:tipo>/novo/', editar_item_perfil, name='adicionar_item_perfil'),
    path('configuracoes/<str:tipo>/<int:pk>/editar/', editar_item_perfil, name='editar_item_perfil'),
    path('configuracoes/<str:tipo>/<int:pk>/excluir/', excluir_item_perfil, name='excluir_item_perfil'),
]