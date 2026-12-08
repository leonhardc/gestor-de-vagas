
from django import forms

from crispy_forms.helper import FormHelper
from crispy_forms.layout import (
    Layout,
    Fieldset,
    Row,
    Column,
    HTML,
)

from .constants import status_choices
from .models import Vaga, Empresa, Candidatura
from .radar_empregos import CONTRATOS_VAGA, MODALIDADES_VAGA


class BuscaVagasExternasForm(forms.Form):
    termo = forms.CharField(
        required=False,
        max_length=120,
        label="Cargo ou palavra-chave",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: analista de dados"}),
    )
    uf = forms.RegexField(
        regex=r"^[A-Za-z]{2}$",
        required=False,
        label="UF",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: SP"}),
    )
    regiao = forms.CharField(
        required=False,
        max_length=100,
        label="Cidade ou região",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: São Paulo"}),
    )
    modalidade = forms.ChoiceField(
        required=False,
        choices=MODALIDADES_VAGA,
        label="Modalidade",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    contrato = forms.ChoiceField(
        required=False,
        choices=CONTRATOS_VAGA,
        label="Vínculo",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    senioridade = forms.ChoiceField(
        required=False,
        choices=(
            ("", "Todas as senioridades"),
            ("júnior", "Júnior"),
            ("pleno", "Pleno"),
            ("sênior", "Sênior"),
        ),
        label="Senioridade",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def clean_uf(self):
        return self.cleaned_data["uf"].upper()


class VagaCandidaturaChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, vaga):
        return f"{vaga.titulo} — {vaga.empresa.nome}"


class NovaCandidaturaForm(forms.Form):
    vaga = VagaCandidaturaChoiceField(
        queryset=Vaga.objects.none(),
        label="Vaga",
        empty_label="Selecione uma vaga",
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vaga"].queryset = (
            Vaga.objects.filter(empresa__usuario__user=user)
            .exclude(candidatura__usuario__user=user)
            .select_related("empresa")
            .order_by("empresa__nome", "titulo")
        )


class CandidaturaForm(forms.ModelForm):
    status = forms.ChoiceField(choices=status_choices, label="Status")

    class Meta:
        model = Candidatura
        fields = ["status", "notas"]
        widgets = {
            "notas": forms.Textarea(attrs={"rows": 4}),
        }


class EmpresaForm(forms.ModelForm):

    class Meta:
        model = Empresa

        fields = [
            "nome",
            "cnpj",
            "endereco",
            "telefone",
            "email",
            "linkedin_url",
            "website_url",
            "descricao",
        ]

        widgets = {
            "nome": forms.TextInput(attrs={
                "placeholder": "Ex.: Google Brasil"
            }),

            "cnpj": forms.TextInput(attrs={
                "placeholder": "Ex.: 00.000.000/0000-00"
            }),

            "endereco": forms.TextInput(attrs={
                "placeholder": "Ex.: Av. Paulista, 1000"
            }),

            "telefone": forms.TextInput(attrs={
                "placeholder": "Ex.: (11) 9999-9999"
            }),

            "email": forms.EmailInput(attrs={
                "placeholder": "Ex.: contato@empresa.com"
            }),

            "linkedin_url": forms.URLInput(attrs={
                "placeholder": "https://linkedin.com/company/..."
            }),

            "website_url": forms.URLInput(attrs={
                "placeholder": "https://www.empresa.com"
            }),

            "descricao": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Descrição sobre a empresa..."
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Configuração Crispy Forms
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.form_show_labels = True

        self.helper.layout = Layout(

            Fieldset(
                "Informações da Empresa",

                Row(
                    Column(
                        "nome",
                        css_class="col-md-6"
                    ),
                    Column(
                        "cnpj",
                        css_class="col-md-6"
                    ),
                ),

                "endereco",

                "descricao",
            ),

            HTML('<hr class="my-4">'),

            Fieldset(
                "Contato",

                Row(
                    Column(
                        "telefone",
                        css_class="col-md-6"
                    ),
                    Column(
                        "email",
                        css_class="col-md-6"
                    ),
                ),
            ),

            HTML('<hr class="my-4">'),

            Fieldset(
                "Links",

                Row(
                    Column(
                        "linkedin_url",
                        css_class="col-md-6"
                    ),
                    Column(
                        "website_url",
                        css_class="col-md-6"
                    ),
                ),
            ),
        )


class VagaForm(forms.ModelForm):

    class Meta:
        model = Vaga

        fields = [
            "empresa",
            "titulo",
            "descricao",
            "url_vaga",
            "modelo_de_trabalho",
            "tipo_de_emprego",
            "encontrado_em",
            "requisitos",
            "salario",
            "localizacao",
        ]

        widgets = {
            "empresa": forms.Select(),

            "titulo": forms.TextInput(attrs={
                "placeholder": "Ex.: Desenvolvedor Python Júnior"
            }),

            "descricao": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Descrição da oportunidade..."
            }),

            "url_vaga": forms.URLInput(attrs={
                "placeholder": "https://..."
            }),

            "requisitos": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Conhecimentos, habilidades e requisitos..."
            }),

            "salario": forms.NumberInput(attrs={
                "placeholder": "Ex.: 3500.00",
                "step": "0.01",
                "min": "0"
            }),

            "localizacao": forms.TextInput(attrs={
                "placeholder": "Ex.: Fortaleza - CE"
            }),
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)

        # Filtra as empresas pertencentes ao usuário
        self.fields["empresa"].queryset = Empresa.objects.none()

        if usuario is not None:
            self.fields["empresa"].queryset = Empresa.objects.filter(
                usuario=usuario
            ).order_by("nome")

        self.fields["empresa"].empty_label = "Selecione uma empresa"

        # Configuração Crispy Forms
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.form_show_labels = True

        self.helper.layout = Layout(

            Fieldset(
                "Informações da oportunidade",

                "empresa",

                "titulo",

                "descricao",

                "requisitos",
            ),

            HTML('<hr class="my-4">'),

            Fieldset(
                "Detalhes da vaga",

                Row(
                    Column(
                        "modelo_de_trabalho",
                        css_class="col-md-6"
                    ),
                    Column(
                        "tipo_de_emprego",
                        css_class="col-md-6"
                    ),
                ),

                Row(
                    Column(
                        "salario",
                        css_class="col-md-6"
                    ),
                    Column(
                        "localizacao",
                        css_class="col-md-6"
                    ),
                ),
            ),

            HTML('<hr class="my-4">'),

            Fieldset(
                "Origem da oportunidade",

                Row(
                    Column(
                        "encontrado_em",
                        css_class="col-md-6"
                    ),
                    Column(
                        "url_vaga",
                        css_class="col-md-6"
                    ),
                ),
            ),
        )

