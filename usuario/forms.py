from django import forms
from django.contrib.auth.models import User

from .constants import CURRICULO_MAX_BYTES
from .models import Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica, LembretePeriodico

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
        fields = ["foto_perfil", "bio", "escolaridade", "linkedin", "github", "portfolio", "curriculum"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
            "curriculum": forms.FileInput(attrs={"accept": ".pdf,.docx,.txt"}),
            "foto_perfil": forms.FileInput(attrs={"accept": "image/*"}),
        }
        labels = {"curriculum": "Currículo", "foto_perfil": "Foto de Perfil"}
        help_texts = {
            "curriculum": "PDF, DOCX ou TXT; máximo de 5 MB. O arquivo fica salvo no seu perfil.",
            "foto_perfil": "Imagem em formato JPG, PNG ou GIF. Aparecerá no seu perfil.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["escolaridade"]
        campo.choices = [("", "Não informada")] + [
            (valor, nome) for valor, nome in campo.choices if valor
        ]

    def clean_curriculum(self):
        arquivo = self.cleaned_data.get("curriculum")
        if not arquivo:
            return arquivo
        if arquivo.size > CURRICULO_MAX_BYTES:
            raise forms.ValidationError("O currículo deve ter no máximo 5 MB.")
        if arquivo.name.rsplit(".", 1)[-1].lower() not in {"pdf", "docx", "txt"}:
            raise forms.ValidationError("Envie o currículo em formato PDF, DOCX ou TXT.")
        return arquivo

    def clean_foto_perfil(self):
        foto = self.cleaned_data.get("foto_perfil")
        if not foto:
            return foto
        # Máximo de 2 MB para imagem
        if foto.size > 2 * 1024 * 1024:
            raise forms.ValidationError("A foto de perfil deve ter no máximo 2 MB.")
        # Aceitar apenas formatos de imagem comuns
        if foto.name.rsplit(".", 1)[-1].lower() not in {"jpg", "jpeg", "png", "gif", "webp"}:
            raise forms.ValidationError("Envie a foto de perfil em formato JPG, PNG, GIF ou WEBP.")
        return foto


class AparenciaForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["tema"]


class TelegramForm(forms.ModelForm):
    telegram_chat_id = forms.RegexField(
        regex=r"^[1-9][0-9]{0,15}$",
        required=False,
        label="ID do chat do Telegram",
        help_text="Informe o ID numérico do seu chat privado. Deixe vazio para desativar o envio.",
        error_messages={"invalid": "Informe um ID numérico de chat privado válido."},
    )

    class Meta:
        model = LembretePeriodico
        fields = ["telegram_chat_id"]

    def clean_telegram_chat_id(self):
        chat_id = self.cleaned_data["telegram_chat_id"]
        if chat_id and LembretePeriodico.objects.filter(telegram_chat_id=chat_id).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Este chat já está associado a outra conta.")
        return chat_id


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