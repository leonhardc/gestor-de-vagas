from django import forms
from django.contrib.auth.models import User

from .models import Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica

class FormLogin(forms.Form):
    usuario = forms.CharField(max_length=100)
    senha = forms.CharField(max_length=20, widget=forms.PasswordInput())


class ContaForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome", "email": "E-mail"}


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["bio", "escolaridade", "linkedin", "github", "portfolio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["escolaridade"]
        campo.choices = [("", "Não informada")] + [
            (valor, nome) for valor, nome in campo.choices if valor
        ]


class AparenciaForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["tema"]


class NivelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["nivel"]
        campo.choices = [("", "Não informado")] + [
            (valor, nome) for valor, nome in campo.choices if valor
        ]


class HabilidadeForm(NivelForm):
    class Meta:
        model = Habilidade
        fields = ["nome", "nivel"]
        widgets = {"nome": forms.TextInput(attrs={"list": "sugestoes-habilidades"})}
        help_texts = {"nome": "Digite para ver sugestões ou informe outra habilidade."}


class IdiomaForm(NivelForm):
    class Meta:
        model = Idioma
        fields = ["nome", "nivel"]
        widgets = {"nome": forms.TextInput(attrs={"list": "sugestoes-idiomas"})}
        help_texts = {"nome": "Digite para ver sugestões ou informe outro idioma."}
        labels = {"nivel": "Nível de fluência"}


class ExperienciaForm(forms.ModelForm):
    class Meta:
        model = ExperienciaProfissional
        fields = ["empresa", "cargo", "descricao", "data_inicio", "data_fim"]
        widgets = {
            "descricao": forms.Textarea(attrs={"rows": 4}),
            "data_inicio": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "data_fim": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class FormacaoForm(forms.ModelForm):
    class Meta:
        model = FormacaoAcademica
        fields = ["instituicao", "curso", "descricao", "data_inicio", "data_fim"]
        widgets = {
            "descricao": forms.Textarea(attrs={"rows": 4}),
            "data_inicio": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "data_fim": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }