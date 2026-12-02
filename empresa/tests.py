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
