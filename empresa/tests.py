from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse

from .models import Empresa, Vaga
from usuario.models import Usuario


class CadastrarVagaViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="candidato",
            password="senha-segura-123",
        )
        self.usuario = Usuario.objects.create(user=self.user)
        self.empresa = Empresa.objects.create(
            usuario=self.usuario,
            nome="Empresa teste",
            cnpj="00.000.000/0001-00",
            endereco="Rua de teste, 100",
        )
        self.client.force_login(self.user)

    def test_post_cadastra_vaga_da_empresa_do_usuario(self):
        response = self.client.post(
            reverse("vagas:cadastrar"),
            {
                "empresa": self.empresa.pk,
                "titulo": "Desenvolvedor Python",
                "modelo_de_trabalho": "remoto",
                "tipo_de_emprego": "clt",
                "encontrado_em": "linkedin",
            },
        )

        self.assertRedirects(response, reverse("vagas:listar"))
        self.assertTrue(
            Vaga.objects.filter(
                empresa=self.empresa,
                titulo="Desenvolvedor Python",
            ).exists()
        )


class DetalhesVagaViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        usuario = Usuario.objects.create(user=cls.user)
        empresa = Empresa.objects.create(
            usuario=usuario,
            nome="Empresa teste",
            cnpj="00.000.000/0001-00",
            endereco="Rua de teste, 100",
        )
        cls.vaga = Vaga.objects.create(
            empresa=empresa,
            titulo="Desenvolvedor Python",
            descricao="Descrição completa da vaga.",
            requisitos="Conhecimento de Python.",
            modelo_de_trabalho="hibrido",
            tipo_de_emprego="clt",
            encontrado_em="linkedin",
            salario=0,
            localizacao="Fortaleza",
            url_vaga="https://example.com/vaga",
        )

    def test_listagem_e_detalhes_da_propria_vaga(self):
        self.client.force_login(self.user)
        url = reverse("vagas:detalhes", args=[self.vaga.pk])
        self.assertContains(self.client.get(reverse("vagas:listar")), f'href="{url}"')
        response = self.client.get(url)
        for texto in (
            "Desenvolvedor Python", "Empresa teste", "Descrição completa da vaga.",
            "Conhecimento de Python.", "Híbrido", "CLT", "LinkedIn", "Fortaleza",
            "R$ 0,00", 'href="https://example.com/vaga"',
        ):
            self.assertContains(response, texto)

    def test_campos_opcionais_vazios(self):
        self.client.force_login(self.user)
        self.vaga.descricao = None
        self.vaga.requisitos = None
        self.vaga.salario = None
        self.vaga.url_vaga = None
        self.vaga.save()
        response = self.client.get(reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.assertContains(response, "Descrição não informada.")
        self.assertContains(response, "Requisitos não informados.")
        self.assertContains(response, "Não informado")
        self.assertNotContains(response, "Ver oportunidade original")

    def test_outra_pessoa_nao_acessa_a_vaga(self):
        outro_user = User.objects.create_user(username="outro")
        Usuario.objects.create(user=outro_user)
        self.client.force_login(outro_user)
        response = self.client.get(reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.assertEqual(response.status_code, 404)

    def test_vaga_inexistente_retorna_404(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("vagas:detalhes", args=[self.vaga.pk + 100]))
        self.assertEqual(response.status_code, 404)

    def test_pagina_exige_autenticacao(self):
        url = reverse("vagas:detalhes", args=[self.vaga.pk])
        self.assertRedirects(
            self.client.get(url),
            f'{reverse("usuario:login")}?next={url}',
            fetch_redirect_response=False,
        )
