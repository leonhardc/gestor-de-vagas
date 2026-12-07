from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from empresa.curriculo import (
    ErroCurriculo, ErroOllama, extrair_dados_curriculo_ollama, extrair_texto_curriculo,
)

from .forms import (
    FormLogin, ContaForm, PerfilForm, AparenciaForm, TelegramForm,
    HabilidadeForm, IdiomaForm, ExperienciaForm, FormacaoForm,
)
from .models import Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica, Notificacao, LembretePeriodico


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


def _chave_semantica(*valores):
    return tuple(" ".join(valor.split()).casefold() for valor in valores)


def _importar_dados_curriculo(perfil, dados):
    importados = 0

    idiomas_existentes = {
        _chave_semantica(nome)
        for nome in Idioma.objects.filter(usuario=perfil).values_list("nome", flat=True)
    }
    for idioma in dados["idiomas"]:
        chave = _chave_semantica(idioma["nome"])
        if chave not in idiomas_existentes:
            Idioma.objects.create(usuario=perfil, **idioma)
            idiomas_existentes.add(chave)
            importados += 1

    habilidades_existentes = {
        _chave_semantica(nome)
        for nome in Habilidade.objects.filter(usuario=perfil).values_list("nome", flat=True)
    }
    for habilidade in dados["habilidades"]:
        chave = _chave_semantica(habilidade["nome"])
        if chave not in habilidades_existentes:
            Habilidade.objects.create(usuario=perfil, **habilidade)
            habilidades_existentes.add(chave)
            importados += 1

    experiencias_existentes = {
        _chave_semantica(empresa, cargo)
        for empresa, cargo in ExperienciaProfissional.objects.filter(
            usuario=perfil
        ).values_list("empresa", "cargo")
    }
    for experiencia in dados["experiencias"]:
        chave = _chave_semantica(experiencia["empresa"], experiencia["cargo"])
        if chave not in experiencias_existentes:
            ExperienciaProfissional.objects.create(usuario=perfil, **experiencia)
            experiencias_existentes.add(chave)
            importados += 1

    formacoes_existentes = {
        _chave_semantica(instituicao, curso)
        for instituicao, curso in FormacaoAcademica.objects.filter(
            usuario=perfil
        ).values_list("instituicao", "curso")
    }
    for formacao in dados["formacoes"]:
        chave = _chave_semantica(formacao["instituicao"], formacao["curso"])
        if chave not in formacoes_existentes:
            FormacaoAcademica.objects.create(usuario=perfil, **formacao)
            formacoes_existentes.add(chave)
            importados += 1

    return importados


@login_required
@transaction.atomic
def configuracoes(request):
    perfil = Usuario.objects.filter(user=request.user).first() or Usuario(user=request.user)
    secao = request.POST.get("secao") if request.method == "POST" else None
    if secao == "telegram":
        lembrete, _ = LembretePeriodico.objects.get_or_create(usuario=request.user)
        lembrete = LembretePeriodico.objects.select_for_update().get(pk=lembrete.pk)
    else:
        lembrete = LembretePeriodico.objects.filter(usuario=request.user).first() or LembretePeriodico(usuario=request.user)
    chat_id_anterior = lembrete.telegram_chat_id
    formularios = {
        "conta": ContaForm(request.POST if secao == "conta" else None, instance=request.user, prefix="conta"),
        "senha": PasswordChangeForm(request.user, request.POST if secao == "senha" else None, prefix="senha"),
        "aparencia": AparenciaForm(request.POST if secao == "aparencia" else None, instance=perfil, prefix="aparencia"),
        "telegram": TelegramForm(request.POST if secao == "telegram" else None, instance=lembrete, prefix="telegram"),
    }
    formularios["senha"].fields["old_password"].widget.attrs.pop("autofocus", None)
    if request.method == "POST":
        if secao not in formularios:
            return HttpResponseBadRequest("Seção de configuração inválida.")
        form = formularios[secao]
        if form.is_valid():
            try:
                with transaction.atomic():
                    resultado = form.save()
            except IntegrityError:
                if secao == "telegram" and LembretePeriodico.objects.filter(
                    telegram_chat_id=form.cleaned_data["telegram_chat_id"]
                ).exclude(usuario=request.user).exists():
                    form.add_error("telegram_chat_id", "Este chat já está associado a outra conta.")
                    return render(request, "usuario/configuracoes.html", {
                        "formularios": formularios,
                        "configuracoes_ativa": True,
                        "telegram_disponivel": bool(settings.TELEGRAM_BOT_TOKEN),
                    })
                raise
            if secao == "senha":
                update_session_auth_hash(request, resultado)
            elif secao == "telegram" and resultado.telegram_chat_id != chat_id_anterior:
                Notificacao.objects.filter(usuario=request.user, telegram_pendente=True).update(telegram_pendente=False)
            messages.success(request, "Configurações salvas com sucesso.")
            return redirect(f'{reverse("usuario:configuracoes")}#{secao}')

    return render(request, "usuario/configuracoes.html", {
        "formularios": formularios,
        "configuracoes_ativa": True,
        "telegram_disponivel": bool(settings.TELEGRAM_BOT_TOKEN),
    })


@login_required
def minha_conta(request):
    perfil = Usuario.objects.filter(user=request.user).first() or Usuario(user=request.user)
    form = PerfilForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=perfil,
        prefix="perfil",
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        if request.FILES.get("perfil-curriculum"):
            try:
                with perfil.curriculum.open("rb") as arquivo:
                    texto_curriculo = extrair_texto_curriculo(arquivo)
                dados = extrair_dados_curriculo_ollama(
                    texto_curriculo,
                    base_url=settings.OLLAMA_BASE_URL,
                    modelo=settings.OLLAMA_MODEL,
                    timeout=settings.OLLAMA_TIMEOUT,
                )
                with transaction.atomic():
                    total_extraido = sum(len(itens) for itens in dados.values())
                    importados = _importar_dados_curriculo(perfil, dados)
            except (ErroCurriculo, ErroOllama) as erro:
                messages.error(
                    request,
                    f"Currículo salvo, mas não foi possível preencher os dados: {erro}",
                )
            except (FileNotFoundError, PermissionError):
                messages.error(
                    request,
                    "Currículo salvo, mas não foi possível acessar o arquivo para extrair os dados.",
                )
            else:
                if total_extraido == 0:
                    messages.info(
                        request,
                        "Currículo salvo. Nenhuma informação de idiomas, experiências, formações "
                        "ou habilidades foi encontrada.",
                    )
                elif importados == 0:
                    messages.info(
                        request,
                        "Currículo salvo. Os dados já cadastrados foram mantidos; nenhum item novo foi adicionado.",
                    )
                else:
                    messages.success(
                        request,
                        f"Currículo salvo. {importados} novo(s) item(ns) foram adicionados ao seu perfil.",
                    )
        else:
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
        "curriculo_cadastrado": bool(perfil.curriculum),
        "minha_conta_ativa": True,
    })


@login_required
def baixar_curriculo(request):
    perfil = get_object_or_404(Usuario, user=request.user)
    if not perfil.curriculum:
        raise Http404("Currículo não encontrado.")

    try:
        arquivo = perfil.curriculum.open("rb")
    except FileNotFoundError as erro:
        raise Http404("Arquivo do currículo não encontrado.") from erro

    nome_arquivo = perfil.curriculum.name.rsplit("/", 1)[-1]
    return FileResponse(arquivo, as_attachment=True, filename=nome_arquivo)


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
