from .models import Notificacao


def notificacoes(request):
    if not request.user.is_authenticated:
        return {}
    return {
        "notificacoes_nao_lidas": Notificacao.objects.filter(
            usuario=request.user, lida=False
        ).count(),
    }
