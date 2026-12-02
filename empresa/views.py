from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render, redirect
from empresa.models import Vaga
from django.contrib import messages
from .forms import VagaForm, EmpresaForm
from .models import Empresa
from usuario.models import Usuario
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from .constants import modelo_de_trabalho_choices, tipo_de_emprego_choices

@login_required
def lista_vagas(request):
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
    else:
        # Se não tiver um objeto Usuario, retorna lista vazia
        vagas = Vaga.objects.none()

    return render(
        request,
        "vagas/lista_vagas.html",
        {
            "vagas": vagas,
            "modelos_de_trabalho": modelo_de_trabalho_choices,
            "tipos_de_emprego": tipo_de_emprego_choices,
        }
    )


@login_required
def detalhes_vaga(request, pk):
    vaga = get_object_or_404(
        Vaga.objects.select_related("empresa"),
        pk=pk,
        empresa__usuario__user=request.user,
    )
    return render(request, "vagas/detalhes_vaga.html", {"vaga": vaga})


@login_required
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


