from django.shortcuts import redirect, render
from django.contrib.auth.models import User
from .forms import FormLogin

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
