from django.shortcuts import render
from django.contrib.auth.models import User
from .forms import FormLogin

def authenticate(user, password):
    pass

def login(request):
    if request.method == 'GET':
        # renderizar template de login 
        formulario_login = FormLogin()
        return render(request, template_name='usuario/login.html', context={'form':formulario_login})
        pass
    if request.method == 'POST':
        # autenticar solicitacao de login e redirecionar para pagina inicial da aplicacao
        pass

def logout(request):
    pass
