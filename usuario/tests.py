from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from .models import Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica


class ConfiguracoesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="candidato", password="Senha-antiga-123!")
        self.perfil = Usuario.objects.create(user=self.user, cpf="123")
        self.client.force_login(self.user)
        self.url = reverse("usuario:configuracoes")
        self.conta_url = reverse("usuario:minha_conta")

    def test_conta_e_perfil_sao_atualizados_independentemente(self):
        response = self.client.post(self.url, {
            "secao": "conta", "conta-first_name": "Ana",
            "conta-last_name": "Silva", "conta-email": "ana@example.com",
        })
        self.assertRedirects(response, self.url + "#conta")
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.last_name, self.user.email),
                         ("Ana", "Silva", "ana@example.com"))
        response = self.client.post(self.conta_url, {
            "perfil-bio": "Desenvolvedora",
            "perfil-escolaridade": "superior", "perfil-linkedin": "https://example.com/perfil",
            "perfil-github": "", "perfil-portfolio": "",
        })
        self.assertRedirects(response, self.conta_url + "#perfil")
        self.perfil.refresh_from_db()
        self.assertEqual(self.perfil.bio, "Desenvolvedora")
        self.assertEqual(self.perfil.escolaridade, "superior")
        self.assertEqual(self.perfil.cpf, "123")

    def test_paginas_separam_configuracoes_e_perfil(self):
        configuracoes = self.client.get(self.url)
        conta = self.client.get(self.conta_url)
        for titulo in ("Dados da conta", "Alterar senha", "Aparência"):
            self.assertContains(configuracoes, titulo)
            self.assertNotContains(conta, titulo)
        for titulo in ("Perfil profissional", "Experiência e qualificações", "Habilidades", "Idiomas"):
            self.assertContains(conta, titulo)
            self.assertNotContains(configuracoes, titulo)
        self.assertContains(configuracoes, f'href="{self.conta_url}" aria-label="Minha conta"')
        self.assertEqual(self.client.post(self.url, {"secao": "perfil"}).status_code, 400)

    def test_perfil_invalido_permanece_na_pagina_sem_salvar(self):
        response = self.client.post(self.conta_url, {"perfil-linkedin": "invalido"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("linkedin", response.context["form"].errors)
        self.perfil.refresh_from_db()
        self.assertFalse(self.perfil.linkedin)

    def test_perfil_criado_ao_salvar_minha_conta(self):
        self.perfil.delete()
        self.assertEqual(self.client.get(self.conta_url).status_code, 200)
        self.assertFalse(Usuario.objects.filter(user=self.user).exists())
        self.assertRedirects(
            self.client.post(self.conta_url, {"perfil-bio": "Meu perfil"}),
            self.conta_url + "#perfil",
        )
        self.assertEqual(Usuario.objects.get(user=self.user).bio, "Meu perfil")

    def test_erros_de_validacao_nao_salvam_e_aparecem(self):
        response = self.client.post(self.url, {
            "secao": "conta", "conta-first_name": "Alterado", "conta-email": "invalido",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["formularios"]["conta"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "")
        self.assertEqual(self.client.post(self.url, {"secao": "invalida"}).status_code, 400)
        response = self.client.post(self.url, {"secao": "aparencia", "aparencia-tema": "invalido"})
        self.assertIn("tema", response.context["formularios"]["aparencia"].errors)
        self.perfil.refresh_from_db()
        self.assertEqual(self.perfil.tema, "sistema")

    def test_senha_exige_senha_atual_e_mantem_sessao(self):
        dados = {
            "secao": "senha", "senha-old_password": "incorreta",
            "senha-new_password1": "Senha-nova-456!", "senha-new_password2": "Senha-nova-456!",
        }
        response = self.client.post(self.url, dados)
        self.assertIn("old_password", response.context["formularios"]["senha"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Senha-antiga-123!"))
        dados["senha-old_password"] = "Senha-antiga-123!"
        self.assertRedirects(self.client.post(self.url, dados), self.url + "#senha")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Senha-nova-456!"))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_tema_persiste_e_e_usado_em_outras_paginas(self):
        self.assertRedirects(
            self.client.post(self.url, {"secao": "aparencia", "aparencia-tema": "escuro"}),
            self.url + "#aparencia",
        )
        self.perfil.refresh_from_db()
        self.assertEqual(self.perfil.tema, "escuro")
        self.assertContains(self.client.get(reverse("vagas:listar")), 'data-theme="escuro"')
        self.client.post(self.url, {"secao": "aparencia", "aparencia-tema": "sistema"})
        self.assertContains(self.client.get(self.url), 'data-theme="sistema"')

    def test_usuario_sem_perfil_pode_criar_perfil_ao_salvar(self):
        self.perfil.delete()
        self.assertContains(self.client.get(self.url), 'data-theme="sistema"')
        self.assertFalse(Usuario.objects.filter(user=self.user).exists())
        self.assertRedirects(
            self.client.post(self.url, {"secao": "aparencia", "aparencia-tema": "claro"}),
            self.url + "#aparencia",
        )
        self.assertEqual(Usuario.objects.get(user=self.user).tema, "claro")

    def test_autenticacao_e_csrf(self):
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(self.url, {"secao": "aparencia"}).status_code, 403)
        self.assertEqual(client_csrf.post(self.conta_url, {"perfil-bio": "Teste"}).status_code, 403)
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.url), f'{reverse("usuario:login")}?next={self.url}',
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(self.conta_url), f'{reverse("usuario:login")}?next={self.conta_url}',
            fetch_redirect_response=False,
        )


class ItensPerfilTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="candidato")
        self.outro = User.objects.create_user(username="outro")
        self.outro_perfil = Usuario.objects.create(user=self.outro)
        self.client.force_login(self.user)
        self.conta_url = reverse("usuario:minha_conta")
        self.tipos = [
            ("habilidade", Habilidade, {"nome": "Python", "nivel": "avancado"}),
            ("idioma", Idioma, {"nome": "Inglês", "nivel": "intermediario"}),
            ("experiencia", ExperienciaProfissional, {
                "empresa": "Empresa", "cargo": "Desenvolvedor",
                "data_inicio": "2022-01-02", "data_fim": "2023-02-03",
            }),
            ("formacao", FormacaoAcademica, {
                "instituicao": "Instituição", "curso": "Computação",
                "data_inicio": "2018-01-02", "data_fim": "2022-02-03",
            }),
        ]

    def test_criar_editar_e_excluir_cada_tipo(self):
        for tipo, modelo, dados in self.tipos:
            with self.subTest(tipo=tipo):
                adicionar = reverse("usuario:adicionar_item_perfil", args=[tipo])
                self.assertEqual(self.client.get(adicionar).status_code, 200)
                self.assertRedirects(self.client.post(adicionar, dados), self.conta_url + f"#{tipo}")
                item = modelo.objects.get(usuario__user=self.user)
                self.assertContains(self.client.get(self.conta_url), next(iter(dados.values())))
                editar = reverse("usuario:editar_item_perfil", args=[tipo, item.pk])
                self.assertContains(self.client.get(editar), self.conta_url + f"#{tipo}")
                if "data_inicio" in dados:
                    self.assertContains(self.client.get(editar), 'value="2022-01-02"' if tipo == "experiencia" else 'value="2018-01-02"')
                atualizados = {**dados, next(iter(dados)): "Alterado"}
                self.assertRedirects(self.client.post(editar, atualizados), self.conta_url + f"#{tipo}")
                item.refresh_from_db()
                self.assertEqual(getattr(item, next(iter(dados))), "Alterado")
                excluir = reverse("usuario:excluir_item_perfil", args=[tipo, item.pk])
                self.assertEqual(self.client.get(excluir).status_code, 200)
                self.assertContains(self.client.get(excluir), self.conta_url + f"#{tipo}")
                self.assertTrue(modelo.objects.filter(pk=item.pk).exists())
                self.assertRedirects(self.client.post(excluir), self.conta_url + f"#{tipo}")
                self.assertFalse(modelo.objects.filter(pk=item.pk).exists())

    def test_nao_permite_editar_ou_excluir_itens_de_outro_usuario(self):
        for tipo, modelo, dados in self.tipos:
            with self.subTest(tipo=tipo):
                item = modelo.objects.create(usuario=self.outro_perfil, **dados)
                for nome in ("editar_item_perfil", "excluir_item_perfil"):
                    url = reverse(f"usuario:{nome}", args=[tipo, item.pk])
                    self.assertEqual(self.client.get(url).status_code, 404)
                    self.assertEqual(self.client.post(url, dados).status_code, 404)
                self.assertTrue(modelo.objects.filter(pk=item.pk).exists())
                self.assertNotContains(self.client.get(self.conta_url), next(iter(dados.values())))
        self.assertEqual(self.client.get(reverse("usuario:adicionar_item_perfil", args=["invalido"])).status_code, 404)

    def test_dados_invalidos_nao_criam_item(self):
        response = self.client.post(reverse("usuario:adicionar_item_perfil", args=["habilidade"]), {
            "nome": "", "nivel": "avancado",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("nome", response.context["form"].errors)
        self.assertFalse(Habilidade.objects.filter(usuario__user=self.user).exists())

    def test_sugestoes_de_habilidades_e_nome_personalizado(self):
        adicionar = reverse("usuario:adicionar_item_perfil", args=["habilidade"])
        response = self.client.get(adicionar)
        self.assertContains(response, 'list="sugestoes-habilidades"')
        self.assertContains(response, '<datalist id="sugestoes-habilidades">')
        self.assertContains(response, '<option value="Python">')
        self.assertContains(response, '<option value="JavaScript">')
        self.assertNotContains(
            self.client.get(reverse("usuario:adicionar_item_perfil", args=["idioma"])),
            'sugestoes-habilidades',
        )
        self.assertRedirects(
            self.client.post(adicionar, {"nome": "Habilidade personalizada", "nivel": "avancado"}),
            self.conta_url + "#habilidade",
        )
        item = Habilidade.objects.get(usuario__user=self.user)
        self.assertEqual(item.nome, "Habilidade personalizada")
        editar = reverse("usuario:editar_item_perfil", args=["habilidade", item.pk])
        self.assertContains(self.client.get(editar), '<datalist id="sugestoes-habilidades">')

    def test_sugestoes_e_niveis_de_fluencia_do_idioma(self):
        adicionar = reverse("usuario:adicionar_item_perfil", args=["idioma"])
        response = self.client.get(adicionar)
        self.assertContains(response, 'list="sugestoes-idiomas"')
        self.assertContains(response, '<datalist id="sugestoes-idiomas">')
        self.assertContains(response, '<option value="Inglês">')
        self.assertContains(response, '<option value="Português">')
        self.assertContains(response, "Nível de fluência")
        for nivel in ("iniciante", "intermediario", "avancado", "fluente", "nativo"):
            self.assertContains(response, f'value="{nivel}"')
        self.assertNotContains(
            self.client.get(reverse("usuario:adicionar_item_perfil", args=["habilidade"])),
            'value="fluente"',
        )
        self.assertRedirects(
            self.client.post(adicionar, {"nome": "Idioma personalizado", "nivel": "nativo"}),
            self.conta_url + "#idioma",
        )
        item = Idioma.objects.get(usuario__user=self.user)
        self.assertEqual((item.nome, item.nivel), ("Idioma personalizado", "nativo"))
        self.assertContains(self.client.get(self.conta_url), "<span>Nativo</span>", html=True)
        editar = reverse("usuario:editar_item_perfil", args=["idioma", item.pk])
        self.assertContains(self.client.get(editar), '<option value="nativo" selected>Nativo</option>', html=True)
        self.assertRedirects(
            self.client.post(editar, {"nome": item.nome, "nivel": "fluente"}),
            self.conta_url + "#idioma",
        )
        item.refresh_from_db()
        self.assertEqual(item.nivel, "fluente")
        self.assertContains(self.client.get(self.conta_url), "<span>Fluente</span>", html=True)
        response = self.client.post(editar, {"nome": item.nome, "nivel": "invalido"})
        self.assertIn("nivel", response.context["form"].errors)
        item.refresh_from_db()
        self.assertEqual(item.nivel, "fluente")

    def test_niveis_antigos_de_idioma_continuam_editaveis(self):
        perfil = Usuario.objects.create(user=self.user)
        for nivel in ("iniciante", "intermediario", "avancado"):
            with self.subTest(nivel=nivel):
                item = Idioma.objects.create(usuario=perfil, nome="Inglês", nivel=nivel)
                editar = reverse("usuario:editar_item_perfil", args=["idioma", item.pk])
                self.assertEqual(self.client.get(editar).context["form"]["nivel"].value(), nivel)
                self.assertRedirects(
                    self.client.post(editar, {"nome": item.nome, "nivel": nivel}),
                    self.conta_url + "#idioma",
                )
                item.refresh_from_db()
                self.assertEqual(item.nivel, nivel)
