from urllib.parse import urlsplit

from django.http import HttpResponse, HttpResponseBadRequest
from django.db.models import Prefetch
from django.db import transaction
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from empresa.models import Vaga
from django.contrib import messages
from .forms import (
    BuscaVagasExternasForm, VagaForm, EmpresaForm, CandidaturaForm, NovaCandidaturaForm,
)
from .models import Empresa, Candidatura, VagaExternaSalva
from usuario.models import Usuario
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.conf import settings
from django.core import signing
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .constants import modelo_de_trabalho_choices, tipo_de_emprego_choices
from .curriculo import ErroCurriculo, ErroOllama, extrair_texto_curriculo, melhorar_curriculo_ollama
from .radar_empregos import (
    ErroRadarEmpregos, buscar_vagas_radar, criar_links_busca,
)


_CAMPOS_VAGA_EXTERNA = (
    "titulo", "empresa", "localizacao", "url", "modalidade_label",
    "contrato_label", "salario_label", "fonte", "publicado_em",
)
_ASSINATURA_VAGA_EXTERNA = "vaga-externa-radar"

@login_required
def lista_vagas(request):
    somente_salvas = request.GET.get("salvas") == "1"
    if somente_salvas and request.GET.get("aba") == "externas":
        return render(request, "vagas/vagas_externas_salvas.html", {
            "somente_salvas": True,
            "aba_externas": True,
            "vagas_externas": VagaExternaSalva.objects.filter(user=request.user),
        })

    # Obter o objeto Usuario do usuário logado
    try:
        usuario = Usuario.objects.get(user=request.user)
    except Usuario.DoesNotExist:
        usuario = None
    
    # Filtrar vagas apenas das empresas do usuário logado
    if usuario:
        vagas = Vaga.objects.filter(
            empresa__usuario=usuario
        ).select_related("empresa").order_by("empresa__nome", "-data_cadastro")
        total_vagas = vagas.count()
        total_favoritas = vagas.filter(salva_por=usuario).count()
        total_candidaturas = Candidatura.objects.filter(
            usuario=usuario, vaga__empresa__usuario=usuario,
        ).count()
        if somente_salvas:
            vagas = vagas.filter(salva_por=usuario)
        vagas = vagas.prefetch_related(
            Prefetch(
                "salva_por",
                queryset=Usuario.objects.filter(pk=usuario.pk),
                to_attr="salva_pelo_usuario",
            )
        )
    else:
        # Se não tiver um objeto Usuario, retorna lista vazia
        vagas = Vaga.objects.none()
        total_vagas = 0
        total_favoritas = 0
        total_candidaturas = 0

    return render(
        request,
        "vagas/lista_vagas.html",
        {
            "vagas": vagas,
            "total_vagas": total_vagas,
            "total_favoritas": total_favoritas,
            "total_candidaturas": total_candidaturas,
            "somente_salvas": somente_salvas,
            "explorar": False,
            "modelos_de_trabalho": modelo_de_trabalho_choices,
            "tipos_de_emprego": tipo_de_emprego_choices,
        }
    )


@login_required
def explorar_vagas(request):
    form = BuscaVagasExternasForm(request.GET)
    filtros_validos = form.is_valid()

    try:
        pagina = int(request.GET.get("pagina", "1"))
        if pagina < 1:
            raise ValueError
    except ValueError:
        pagina = 1
        erro_pagina = "A página solicitada é inválida."
    else:
        erro_pagina = ""

    vagas = []
    tem_proxima_pagina = False
    total_vagas = 0
    paginas = 0
    erro_busca = erro_pagina
    filtros = form.cleaned_data if filtros_validos else {
        "termo": "",
        "uf": "",
        "regiao": "",
        "modalidade": "",
        "contrato": "",
        "senioridade": "",
    }
    links_busca = criar_links_busca(
        filtros["termo"], filtros["regiao"], filtros["uf"],
    )
    if filtros_validos and not erro_busca:
        try:
            resultado = buscar_vagas_radar(pagina=pagina, **filtros)
        except ErroRadarEmpregos as erro:
            erro_busca = str(erro)
        else:
            vagas = [vaga.copy() for vaga in resultado["vagas"]]
            tem_proxima_pagina = resultado["tem_proxima_pagina"]
            total_vagas = resultado["total"]
            paginas = resultado["paginas"]

    ids_validos = {
        vaga["id"] for vaga in vagas
        if isinstance(vaga.get("id"), str) and vaga["id"].isascii()
        and vaga["id"].isdigit() and len(vaga["id"]) <= 19
        and 0 < int(vaga["id"]) <= 9223372036854775807
        and str(int(vaga["id"])) == vaga["id"]
    }
    ids_salvos = set(VagaExternaSalva.objects.filter(
        user=request.user, radar_id__in=ids_validos,
    ).values_list("radar_id", flat=True))
    for vaga in vagas:
        if vaga.get("id") not in ids_validos:
            continue
        vaga["salva"] = int(vaga["id"]) in ids_salvos
        dados_vaga = {campo: vaga[campo] for campo in _CAMPOS_VAGA_EXTERNA}
        if dados_vaga["publicado_em"] is not None:
            dados_vaga["publicado_em"] = dados_vaga["publicado_em"].isoformat()
        vaga["token_salvar"] = signing.dumps(
            {"user": request.user.pk, "id": vaga["id"], "vaga": dados_vaga},
            salt=_ASSINATURA_VAGA_EXTERNA,
            compress=True,
        )

    return render(request, "vagas/explorar_vagas.html", {
        "explorar": True,
        "form": form,
        "links_busca": links_busca,
        "vagas_externas": vagas,
        "total_vagas": total_vagas,
        "paginas": paginas,
        "pagina": pagina,
        "tem_pagina_anterior": pagina > 1,
        "tem_proxima_pagina": tem_proxima_pagina,
        "tem_paginacao": (
            not erro_busca and filtros_validos and (pagina > 1 or tem_proxima_pagina)
        ),
        "erro_busca": erro_busca,
        "filtros_validos": filtros_validos,
    })


@login_required
@require_POST
def salvar_vaga_externa(request, radar_id):
    if radar_id < 1 or radar_id > 9223372036854775807:
        return HttpResponseBadRequest("Identificador de vaga inválido.")

    acao = request.POST.get("acao")
    if acao == "salvar":
        try:
            dados = signing.loads(
                request.POST.get("vaga", ""), salt=_ASSINATURA_VAGA_EXTERNA,
                max_age=24 * 60 * 60,
            )
        except signing.BadSignature:
            return HttpResponseBadRequest("Dados da vaga inválidos ou expirados. Atualize a busca e tente novamente.")
        if dados.get("user") != request.user.pk or dados.get("id") != str(radar_id):
            return HttpResponseBadRequest("Dados da vaga não correspondem à sua conta ou à vaga selecionada.")
        VagaExternaSalva.objects.get_or_create(
            user=request.user, radar_id=radar_id, defaults=dados["vaga"],
        )
    elif acao == "remover":
        vaga = get_object_or_404(VagaExternaSalva, user=request.user, radar_id=radar_id)
        vaga.delete()
    else:
        return HttpResponseBadRequest("Ação inválida.")

    if request.POST.get("origem") == "salvas":
        return redirect(f'{reverse("vagas:listar")}?salvas=1&aba=externas')
    retorno = request.POST.get("retorno", "")
    if url_has_allowed_host_and_scheme(retorno, allowed_hosts={request.get_host()}):
        partes = urlsplit(retorno)
        if not partes.netloc and partes.path == reverse("vagas:explorar"):
            return redirect(retorno)
    return redirect("vagas:explorar")


@login_required
@require_POST
@transaction.atomic
def salvar_vaga(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa__usuario"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    acao = request.POST.get("acao")
    if acao == "salvar":
        vaga.salva_por.add(vaga.empresa.usuario)
    elif acao == "remover":
        vaga.salva_por.remove(vaga.empresa.usuario)
    else:
        return HttpResponseBadRequest("Ação inválida.")

    if request.POST.get("origem") == "salvas":
        return redirect(f'{reverse("vagas:listar")}?salvas=1')
    if request.POST.get("origem") == "explorar":
        return redirect("vagas:explorar")
    return redirect("vagas:listar")


@login_required
def detalhes_vaga(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    candidatura = Candidatura.objects.filter(vaga=vaga, usuario__user=request.user).first()
    perfil = Usuario.objects.filter(user=request.user).first()
    return render(request, "vagas/detalhes_vaga.html", {
        "vaga": vaga,
        "candidatura": candidatura,
        "perfil_curriculum_disponivel": bool(perfil and perfil.curriculum),
    })


@login_required
@require_POST
def melhorar_curriculo(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    perfil = Usuario.objects.filter(user=request.user).first()
    if not perfil or not perfil.curriculum:
        messages.error(request, "Envie seu currículo em Minha conta antes de adaptá-lo à vaga.")
        return redirect("vagas:detalhes", pk=vaga.pk)

    try:
        with perfil.curriculum.open("rb") as arquivo:
            texto_curriculo = extrair_texto_curriculo(arquivo)
        curriculo_otimizado = melhorar_curriculo_ollama(
            texto_curriculo,
            vaga,
            base_url=settings.OLLAMA_BASE_URL,
            modelo=settings.OLLAMA_MODEL,
            timeout=settings.OLLAMA_TIMEOUT,
        )
    except (ErroCurriculo, ErroOllama) as erro:
        messages.error(request, str(erro))
        curriculo_otimizado = None
    except (FileNotFoundError, PermissionError) as erro:
        messages.error(request, "Não foi possível acessar o arquivo do currículo salvo.")
        curriculo_otimizado = None

    candidatura = Candidatura.objects.filter(vaga=vaga, usuario__user=request.user).first()
    return render(request, "vagas/detalhes_vaga.html", {
        "vaga": vaga,
        "candidatura": candidatura,
        "perfil_curriculum_disponivel": True,
        "curriculo_otimizado": curriculo_otimizado,
    })


@login_required
@require_POST
@transaction.atomic
def registrar_candidatura(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa__usuario"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    Candidatura.objects.get_or_create(
        vaga=vaga,
        usuario=vaga.empresa.usuario,
        defaults={"status": "pendente"},
    )
    return redirect("vagas:candidaturas")


@login_required
def lista_candidaturas(request):
    candidaturas = Candidatura.objects.filter(
        usuario__user=request.user,
        vaga__empresa__usuario__user=request.user,
    ).select_related("vaga__empresa").order_by("-aplicado_em", "-pk")
    return render(request, "candidaturas/lista.html", {
        "candidaturas": candidaturas,
        "candidaturas_ativa": True,
    })


@login_required
@transaction.atomic
def nova_candidatura(request):
    form = NovaCandidaturaForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        vaga = form.cleaned_data["vaga"]
        _, criada = Candidatura.objects.get_or_create(
            vaga=vaga,
            usuario=vaga.empresa.usuario,
            defaults={"status": "pendente"},
        )
        if criada:
            return redirect("vagas:candidaturas")
        form.add_error("vaga", "Esta vaga já possui uma candidatura cadastrada.")
    return render(request, "candidaturas/nova.html", {
        "form": form,
        "candidaturas_ativa": True,
    })


@login_required
@transaction.atomic
def editar_candidatura(request, pk):
    candidatura = get_object_or_404(
        Candidatura.objects.select_related("vaga__empresa"),
        pk=pk,
        usuario__user=request.user,
        vaga__empresa__usuario__user=request.user,
    )
    form = CandidaturaForm(
        request.POST if request.method == "POST" else None,
        instance=candidatura,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("vagas:candidaturas")
    return render(request, "candidaturas/editar.html", {
        "form": form,
        "candidatura": candidatura,
        "candidaturas_ativa": True,
    })


@login_required
@transaction.atomic
def editar_vaga(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa__usuario"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    form = VagaForm(
        request.POST if request.method == "POST" else None,
        instance=vaga,
        usuario=vaga.empresa.usuario,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("vagas:detalhes", pk=vaga.pk)

    return render(request, "vagas/editar_vaga.html", {"form": form, "vaga": vaga})


@login_required
@transaction.atomic
def cadastrar_empresa(request):
    
    if request.method == "POST":
        form = EmpresaForm(request.POST)

        if form.is_valid():
            empresa = form.save(commit=False)
            # Associa a empresa ao usuário logado
            try:
                usuario = Usuario.objects.get(user=request.user)
                empresa.usuario = usuario
            except Usuario.DoesNotExist:
                messages.error(
                    request,
                    "Erro: Perfil de usuário não encontrado."
                )
                return redirect("vagas:listar")
            
            empresa.save()

            messages.success(
                request,
                f"Empresa '{empresa.nome}' cadastrada com sucesso!"
            )

            return redirect("vagas:listar")

    else:
        form = EmpresaForm()

    return render(
        request,
        "empresa/cadastrar_empresa.html",
        {"form": form}
    )


@login_required
@transaction.atomic
def cadastrar_vaga(request):
    try:
        usuario = Usuario.objects.get(user=request.user)
    except Usuario.DoesNotExist:
        messages.error(
            request,
            "Erro: Perfil de usuário não encontrado."
        )
        return redirect("vagas:listar")

    if request.method == "POST":
        form = VagaForm(
            request.POST,
            usuario=usuario
        )

        if form.is_valid():
            vaga = form.save()

            messages.success(
                request,
                "Vaga cadastrada com sucesso!"
            )

            return redirect("vagas:listar")

    else:
        form = VagaForm(usuario=usuario)

    return render(
        request,
        "vagas/cadastrar_vaga.html",
        {"form": form}
    )


