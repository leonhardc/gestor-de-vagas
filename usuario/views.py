from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import (
    FormLogin, ContaForm, PerfilForm, AparenciaForm,
    HabilidadeForm, IdiomaForm, ExperienciaForm, FormacaoForm,
)
from .models import Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica, Notificacao


TIPOS_PERFIL = {
    "habilidade": (Habilidade, HabilidadeForm, "Habilidade", "Habilidades"),
    "idioma": (Idioma, IdiomaForm, "Idioma", "Idiomas"),
    "experiencia": (ExperienciaProfissional, ExperienciaForm, "Experiência", "Experiências"),
    "formacao": (FormacaoAcademica, FormacaoForm, "Formação", "Formações"),
}


def _tipo_perfil(tipo):
    if tipo not in TIPOS_PERFIL:
        raise Http404("Tipo de perfil não encontrado.")
    return TIPOS_PERFIL[tipo]


@login_required
@transaction.atomic
def configuracoes(request):
    perfil = Usuario.objects.filter(user=request.user).first() or Usuario(user=request.user)
    secao = request.POST.get("secao") if request.method == "POST" else None
    formularios = {
        "conta": ContaForm(request.POST if secao == "conta" else None, instance=request.user, prefix="conta"),
        "senha": PasswordChangeForm(request.user, request.POST if secao == "senha" else None, prefix="senha"),
        "aparencia": AparenciaForm(request.POST if secao == "aparencia" else None, instance=perfil, prefix="aparencia"),
    }
    formularios["senha"].fields["old_password"].widget.attrs.pop("autofocus", None)
    if request.method == "POST":
        if secao not in formularios:
            return HttpResponseBadRequest("Seção de configuração inválida.")
        form = formularios[secao]
        if form.is_valid():
            resultado = form.save()
            if secao == "senha":
                update_session_auth_hash(request, resultado)
            messages.success(request, "Configurações salvas com sucesso.")
            return redirect(f'{reverse("usuario:configuracoes")}#{secao}')

    return render(request, "usuario/configuracoes.html", {
        "formularios": formularios,
        "configuracoes_ativa": True,
    })


@login_required
@transaction.atomic
def minha_conta(request):
    perfil = Usuario.objects.filter(user=request.user).first() or Usuario(user=request.user)
    form = PerfilForm(request.POST if request.method == "POST" else None, instance=perfil, prefix="perfil")
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Perfil profissional salvo com sucesso.")
        return redirect(f'{reverse("usuario:minha_conta")}#perfil')

    secoes_profissionais = [
        {
            "tipo": tipo,
            "titulo": titulo,
            "nome": nome,
            "itens": modelo.objects.filter(usuario__user=request.user).order_by("pk"),
        }
        for tipo, (modelo, _, nome, titulo) in TIPOS_PERFIL.items()
    ]
    return render(request, "usuario/minha_conta.html", {
        "form": form,
        "secoes_profissionais": secoes_profissionais,
        "minha_conta_ativa": True,
    })


@login_required
@transaction.atomic
def editar_item_perfil(request, tipo, pk=None):
    modelo, form_class, nome, _ = _tipo_perfil(tipo)
    item = get_object_or_404(modelo, pk=pk, usuario__user=request.user) if pk is not None else None
    form = form_class(request.POST if request.method == "POST" else None, instance=item)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        if item.pk is None:
            item.usuario, _ = Usuario.objects.get_or_create(user=request.user)
        item.save()
        messages.success(request, "Registro salvo com sucesso.")
        return redirect(f'{reverse("usuario:minha_conta")}#{tipo}')
    return render(request, "usuario/item_perfil.html", {
        "form": form,
        "nome": nome,
        "item": item,
        "tipo": tipo,
        "minha_conta_ativa": True,
    })


@login_required
def excluir_item_perfil(request, tipo, pk):
    modelo, _, nome, _ = _tipo_perfil(tipo)
    item = get_object_or_404(modelo, pk=pk, usuario__user=request.user)
    if request.method == "POST":
        item.delete()
        messages.success(request, "Registro removido com sucesso.")
        return redirect(f'{reverse("usuario:minha_conta")}#{tipo}')
    return render(request, "usuario/excluir_item_perfil.html", {
        "item": item,
        "nome": nome,
        "tipo": tipo,
        "minha_conta_ativa": True,
    })


@login_required
def lista_notificacoes(request):
    itens = Notificacao.objects.filter(usuario=request.user)
    pagina = Paginator(itens, 20).get_page(request.GET.get("page"))
    return render(request, "usuario/notificacoes.html", {
        "pagina": pagina,
        "notificacoes_ativa": True,
    })


@login_required
@require_POST
def marcar_notificacoes_lidas(request):
    Notificacao.objects.filter(usuario=request.user, lida=False).update(lida=True)
    return redirect("usuario:notificacoes")

# Função de autenticação personalizada que utiliza o usuário e senha fornecidos
def authenticate(usuario, senha):
    from django.contrib.auth import authenticate as django_authenticate
    return django_authenticate(username=usuario, password=senha)

# Funções de autenticação e gerenciamento de login/logout do usuário
def login(request):
    if request.method == 'GET':
        formulario_login = FormLogin()
        return render(request, template_name='usuario/login.html', context={'form':formulario_login})
    if request.method == 'POST':
        usuario = request.POST.get('usuario')
        senha = request.POST.get('senha')
        auth = authenticate(usuario, senha)
        if auth:
            return redirect('vagas:listar')
        else:
            # Renderizar novamente o formulário de login com mensagem de erro
            formulario_login = FormLogin()
            return render(request, template_name='usuario/login.html', context={'form': formulario_login, 'erro': 'Usuário ou senha inválidos'})

def logout(request):
    from django.contrib.auth import logout as auth_logout
    auth_logout(request)
    return redirect('vagas:listar')
