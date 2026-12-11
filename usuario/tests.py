from datetime import timedelta
import hashlib
from io import BytesIO, StringIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from tempfile import TemporaryDirectory
from django.utils import timezone

from empresa.models import Candidatura, Empresa, Vaga
from .models import (
    Usuario, Habilidade, Idioma, ExperienciaProfissional, FormacaoAcademica,
    Notificacao, LembretePeriodico, TelegramEstado, TelegramPedido,
)
from .management.commands.enviar_lembretes import MENSAGEM, TelegramError, enviar_telegram
from .management.commands.iniciar_bot_telegram import coletar_pedidos, processar_pedidos, texto_notificacoes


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
        self.assertContains(conta, "Você ainda não cadastrou um currículo no seu perfil.")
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

    def test_perfil_exibe_campos_e_erro_de_foto(self):
        response = self.client.post(self.conta_url, {
            "perfil-bio": "Minha biografia",
            "perfil-foto_perfil": SimpleUploadedFile("foto.txt", b"arquivo"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="perfil-foto_perfil"', count=1)
        self.assertContains(response, 'name="perfil-bio"', count=1)
        self.assertContains(response, 'name="perfil-escolaridade"', count=1)
        self.assertContains(response, "Minha biografia")
        self.assertContains(response, "Envie uma imagem válida")

    def test_upload_de_curriculo_no_perfil(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(self.conta_url, {
                "perfil-bio": "Desenvolvedora",
                "perfil-curriculum": SimpleUploadedFile("curriculo.txt", b"Experiencia com Python"),
            })
            self.assertRedirects(response, self.conta_url + "#perfil")
            self.perfil.refresh_from_db()
            self.assertEqual(self.perfil.curriculum.name, "curriculos/curriculo.txt")
            with self.perfil.curriculum.open("rb") as arquivo:
                self.assertEqual(arquivo.read(), b"Experiencia com Python")
            conta = self.client.get(self.conta_url)
            self.assertContains(conta, "Você já tem um currículo cadastrado no seu perfil.")
            self.assertContains(conta, reverse("usuario:baixar_curriculo"))

            download = self.client.get(reverse("usuario:baixar_curriculo"))
            self.assertEqual(download.status_code, 200)
            self.assertIn("attachment", download["Content-Disposition"])
            self.assertIn("curriculo.txt", download["Content-Disposition"])
            self.assertEqual(b"".join(download.streaming_content), b"Experiencia com Python")

    def test_upload_importa_dados_sem_apagar_ou_duplicar_registros(self):
        Idioma.objects.create(usuario=self.perfil, nome="Inglês", nivel="intermediario")
        Habilidade.objects.create(usuario=self.perfil, nome="Python", nivel="avancado")
        ExperienciaProfissional.objects.create(
            usuario=self.perfil, empresa="Acme", cargo="Desenvolvedora",
        )
        FormacaoAcademica.objects.create(
            usuario=self.perfil, instituicao="Universidade", curso="Computação",
        )
        dados_extraidos = {
            "idiomas": [
                {"nome": " inglês ", "nivel": "fluente"},
                {"nome": "Espanhol", "nivel": "iniciante"},
            ],
            "habilidades": [
                {"nome": "python", "nivel": "iniciante"},
                {"nome": "Django", "nivel": "avancado"},
            ],
            "experiencias": [
                {
                    "empresa": " ACME ", "cargo": "desenvolvedora",
                    "descricao": "Experiência existente", "data_inicio": None, "data_fim": None,
                },
                {
                    "empresa": "Outra empresa", "cargo": "Analista",
                    "descricao": "Análise de dados", "data_inicio": None, "data_fim": None,
                },
            ],
            "formacoes": [
                {
                    "instituicao": "universidade", "curso": "computação",
                    "descricao": "", "data_inicio": None, "data_fim": None,
                },
                {
                    "instituicao": "Instituto", "curso": "Estatística",
                    "descricao": "", "data_inicio": None, "data_fim": None,
                },
            ],
        }
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            with patch(
                "usuario.views.extrair_dados_curriculo_ollama",
                return_value=dados_extraidos,
            ) as extrair:
                resposta = self.client.post(self.conta_url, {
                    "perfil-curriculum": SimpleUploadedFile(
                        "curriculo.txt", b"Experiencia, formacao, idioma e habilidade",
                    ),
                })

        self.assertRedirects(resposta, self.conta_url + "#perfil")
        extrair.assert_called_once()
        self.assertEqual(Idioma.objects.filter(usuario=self.perfil).count(), 2)
        self.assertEqual(Habilidade.objects.filter(usuario=self.perfil).count(), 2)
        self.assertEqual(ExperienciaProfissional.objects.filter(usuario=self.perfil).count(), 2)
        self.assertEqual(FormacaoAcademica.objects.filter(usuario=self.perfil).count(), 2)
        self.assertEqual(
            Idioma.objects.get(usuario=self.perfil, nome="Inglês").nivel,
            "intermediario",
        )

    def test_baixar_curriculo_exige_login_e_arquivo_do_proprio_perfil(self):
        url = reverse("usuario:baixar_curriculo")
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

        outro_usuario = User.objects.create_user(username="outro", password="Senha-teste-123!")
        self.client.force_login(outro_usuario)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_upload_de_curriculo_rejeita_extensao_e_tamanho_invalidos(self):
        response = self.client.post(self.conta_url, {
            "perfil-curriculum": SimpleUploadedFile("curriculo.exe", b"arquivo"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("curriculum", response.context["form"].errors)
        self.perfil.refresh_from_db()
        self.assertFalse(self.perfil.curriculum)

        response = self.client.post(self.conta_url, {
            "perfil-curriculum": SimpleUploadedFile("curriculo.txt", b"x" * (5 * 1024 * 1024 + 1)),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("curriculum", response.context["form"].errors)
        self.perfil.refresh_from_db()
        self.assertFalse(self.perfil.curriculum)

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


class NotificacoesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="candidato")
        self.perfil = Usuario.objects.create(user=self.user)
        self.empresa = Empresa.objects.create(
            usuario=self.perfil, nome="Empresa", cnpj="123", endereco="Rua",
        )
        self.vaga = Vaga.objects.create(empresa=self.empresa, titulo="Vaga Python")
        self.outro = User.objects.create_user(username="outro")
        Notificacao.objects.all().delete()
        self.client.force_login(self.user)
        self.url = reverse("usuario:notificacoes")
        self.marcar_url = reverse("usuario:marcar_notificacoes_lidas")

    def test_notificacoes_de_criacao_e_atualizacao_dos_registros(self):
        registros = [
            (self.empresa, "Empresa", "nome"),
            (self.vaga, "Vaga", "titulo"),
            (Candidatura.objects.create(usuario=self.perfil, vaga=self.vaga, status="pendente"), "Candidatura", "status"),
            (Habilidade.objects.create(usuario=self.perfil, nome="Python"), "Habilidade", "nome"),
            (Idioma.objects.create(usuario=self.perfil, nome="Inglês"), "Idioma", "nome"),
            (ExperienciaProfissional.objects.create(usuario=self.perfil, empresa="Empresa", cargo="Dev"), "Experiência", "cargo"),
            (FormacaoAcademica.objects.create(usuario=self.perfil, instituicao="Faculdade", curso="Computação"), "Formação", "curso"),
        ]
        self.assertEqual(Notificacao.objects.filter(usuario=self.user).count(), 5)
        for registro, tipo, campo in registros:
            with self.subTest(tipo=tipo):
                setattr(registro, campo, "aprovado" if tipo == "Candidatura" else "Alterado")
                registro.save()
                self.assertTrue(Notificacao.objects.filter(
                    usuario=self.user, mensagem__startswith=f"{tipo} atualizada"
                ).exists())
        self.assertEqual(Notificacao.objects.filter(usuario=self.user, lida=False).count(), 12)

    def test_perfil_notifica_alteracao_mas_nao_aparencia(self):
        self.perfil.tema = "escuro"
        self.perfil.save()
        self.assertFalse(Notificacao.objects.exists())
        self.perfil.bio = "Perfil atualizado"
        self.perfil.save()
        self.assertEqual(Notificacao.objects.get().mensagem, "Perfil profissional atualizado.")
        self.perfil.bio = "Não salvo"
        self.perfil.tema = "claro"
        self.perfil.save(update_fields=["tema"])
        self.assertEqual(Notificacao.objects.count(), 1)

    def test_cadastro_de_perfil_empresa_e_vaga(self):
        outra_conta = User.objects.create_user(username="nova-conta")
        perfil = Usuario.objects.create(user=outra_conta)
        empresa = Empresa.objects.create(usuario=perfil, nome="Nova empresa", cnpj="456", endereco="Rua")
        Vaga.objects.create(empresa=empresa, titulo="Nova vaga")
        mensagens = list(Notificacao.objects.filter(usuario=outra_conta).values_list("mensagem", flat=True))
        self.assertIn("Perfil profissional cadastrado.", mensagens)
        self.assertIn("Empresa cadastrada: Nova empresa.", mensagens)
        self.assertIn("Vaga cadastrada: Nova vaga.", mensagens)
        self.assertFalse(Notificacao.objects.filter(usuario=self.user).exists())

    def test_fluxo_candidatura_e_vaga_salva_sem_duplicatas(self):
        registrar = reverse("vagas:registrar_candidatura", args=[self.vaga.pk])
        self.client.post(registrar)
        self.client.post(registrar)
        candidatura = Candidatura.objects.get(usuario=self.perfil, vaga=self.vaga)
        self.assertEqual(Notificacao.objects.filter(mensagem__startswith="Candidatura registrada").count(), 1)
        self.client.post(reverse("vagas:editar_candidatura", args=[candidatura.pk]), {
            "status": "aprovado", "notas": "Entrevista",
        })
        self.assertTrue(Notificacao.objects.filter(mensagem__startswith="Candidatura atualizada").exists())
        salvar = reverse("vagas:salvar", args=[self.vaga.pk])
        self.client.post(salvar, {"acao": "salvar"})
        self.client.post(salvar, {"acao": "salvar"})
        self.assertEqual(Notificacao.objects.filter(mensagem__startswith="Vaga salva").count(), 1)
        self.assertContains(self.client.get(reverse("vagas:listar")), "3 não lidas")

    def test_leitura_manual_e_isolamento(self):
        propria = Notificacao.objects.create(usuario=self.user, mensagem="Mensagem própria")
        alheia = Notificacao.objects.create(usuario=self.outro, mensagem="Mensagem alheia")
        pagina = self.client.get(self.url)
        self.assertContains(pagina, "Mensagem própria")
        self.assertNotContains(pagina, "Mensagem alheia")
        self.assertContains(pagina, "1 não lidas")
        propria.refresh_from_db()
        self.assertFalse(propria.lida)
        self.assertEqual(self.client.get(self.marcar_url).status_code, 405)
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(self.marcar_url).status_code, 403)
        self.assertRedirects(self.client.post(self.marcar_url), self.url)
        propria.refresh_from_db()
        alheia.refresh_from_db()
        self.assertTrue(propria.lida)
        self.assertFalse(alheia.lida)
        pagina = self.client.get(self.url)
        self.assertNotContains(pagina, 'class="notification-dot"')
        self.assertContains(pagina, "Mensagem própria")
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.url), f'{reverse("usuario:login")}?next={self.url}',
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.post(self.marcar_url), f'{reverse("usuario:login")}?next={self.marcar_url}',
            fetch_redirect_response=False,
        )

    def test_estado_vazio_e_mensagem_escapada(self):
        self.assertContains(self.client.get(self.url), "Nenhuma notificação ainda")
        Notificacao.objects.create(usuario=self.user, mensagem="<script>teste</script>")
        pagina = self.client.get(self.url)
        self.assertContains(pagina, "&lt;script&gt;teste&lt;/script&gt;")
        self.assertNotContains(pagina, "<script>teste</script>")

    def test_paginacao_e_rollback_dos_eventos(self):
        for indice in range(21):
            Notificacao.objects.create(usuario=self.user, mensagem=f"Evento {indice}")
        pagina = self.client.get(self.url)
        self.assertEqual(len(pagina.context["pagina"]), 20)
        self.assertContains(pagina, "Evento 20")
        self.assertNotContains(pagina, "Evento 0")
        self.assertContains(self.client.get(self.url + "?page=2"), "Evento 0")
        with self.assertRaisesMessage(ValueError, "rollback"):
            with transaction.atomic():
                Vaga.objects.create(empresa=self.empresa, titulo="Vaga revertida")
                raise ValueError("rollback")
        self.assertFalse(Notificacao.objects.filter(mensagem__contains="Vaga revertida").exists())


@override_settings(TELEGRAM_BOT_TOKEN="123:token_teste")
class LembretesPeriodicosTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="candidato")
        self.outro = User.objects.create_user(username="outro")
        self.inativo = User.objects.create_user(username="inativo", is_active=False)
        self.client.force_login(self.user)
        self.inicio = timezone.now()

    def executar(self, momento):
        with patch("usuario.management.commands.enviar_lembretes.timezone.now", return_value=momento):
            call_command("enviar_lembretes", stdout=StringIO(), stderr=StringIO())

    @patch("usuario.management.commands.enviar_lembretes.enviar_telegram")
    def test_lembretes_a_cada_48_horas_e_envio_por_usuario(self, enviar):
        self.executar(self.inicio)
        self.assertEqual(LembretePeriodico.objects.count(), 2)
        LembretePeriodico.objects.filter(usuario=self.user).update(telegram_chat_id="123456")
        self.executar(self.inicio + timedelta(hours=47, minutes=59))
        self.assertFalse(Notificacao.objects.exists())
        self.executar(self.inicio + timedelta(days=2))
        self.assertEqual(Notificacao.objects.filter(usuario=self.user, mensagem=MENSAGEM).count(), 1)
        self.assertEqual(Notificacao.objects.filter(usuario=self.outro, mensagem=MENSAGEM).count(), 1)
        self.assertFalse(Notificacao.objects.filter(usuario=self.inativo).exists())
        enviar.assert_called_once_with("123456", MENSAGEM)
        self.assertFalse(Notificacao.objects.filter(telegram_pendente=True).exists())
        self.assertContains(self.client.get(reverse("vagas:listar")), "1 não lidas")
        self.executar(self.inicio + timedelta(days=2, minutes=1))
        self.assertEqual(Notificacao.objects.count(), 2)
        self.executar(self.inicio + timedelta(days=4))
        self.assertEqual(Notificacao.objects.count(), 4)
        self.assertEqual(enviar.call_count, 2)

    @patch("usuario.management.commands.enviar_lembretes.enviar_telegram")
    def test_falha_preserva_notificacao_e_reenvia_sem_duplicar(self, enviar):
        LembretePeriodico.objects.create(
            usuario=self.user, telegram_chat_id="123456", proximo_em=self.inicio,
        )
        LembretePeriodico.objects.create(
            usuario=self.outro, telegram_chat_id="789012", proximo_em=self.inicio,
        )
        enviar.side_effect = [TelegramError("Falha de teste."), None]
        with self.assertRaises(CommandError):
            self.executar(self.inicio)
        self.assertEqual(Notificacao.objects.count(), 2)
        self.assertTrue(Notificacao.objects.get(usuario=self.user).telegram_pendente)
        self.assertFalse(Notificacao.objects.get(usuario=self.outro).telegram_pendente)
        enviar.side_effect = None
        self.executar(self.inicio + timedelta(hours=1))
        self.assertEqual(Notificacao.objects.count(), 2)
        self.assertFalse(Notificacao.objects.filter(telegram_pendente=True).exists())
        self.assertEqual(enviar.call_count, 3)

    def test_configuracao_individual_validacao_e_cancelamento_pendente(self):
        url = reverse("usuario:configuracoes")
        self.assertContains(self.client.get(url), "ID do chat do Telegram")
        self.assertFalse(LembretePeriodico.objects.exists())
        resposta = self.client.post(url, {"secao": "telegram", "telegram-telegram_chat_id": "usuario"})
        self.assertIn("telegram_chat_id", resposta.context["formularios"]["telegram"].errors)
        self.assertRedirects(
            self.client.post(url, {"secao": "telegram", "telegram-telegram_chat_id": "123456"}),
            url + "#telegram",
        )
        self.assertEqual(LembretePeriodico.objects.get(usuario=self.user).telegram_chat_id, "123456")
        pendente = Notificacao.objects.create(usuario=self.user, mensagem=MENSAGEM, telegram_pendente=True)
        outra = Notificacao.objects.create(usuario=self.outro, mensagem=MENSAGEM, telegram_pendente=True)
        self.assertRedirects(
            self.client.post(url, {"secao": "telegram", "telegram-telegram_chat_id": ""}),
            url + "#telegram",
        )
        pendente.refresh_from_db()
        outra.refresh_from_db()
        self.assertFalse(pendente.telegram_pendente)
        self.assertTrue(outra.telegram_pendente)
        self.assertEqual(LembretePeriodico.objects.get(usuario=self.user).telegram_chat_id, "")

    @patch("usuario.telegram.urlopen")
    def test_requisicao_telegram_e_erros_sem_expor_token(self, abrir):
        abrir.return_value.__enter__.return_value.read.return_value = b'{"ok": true}'
        enviar_telegram("123456", MENSAGEM)
        requisicao = abrir.call_args.args[0]
        self.assertEqual(requisicao.get_method(), "POST")
        self.assertIn(b"chat_id=123456", requisicao.data)
        self.assertEqual(abrir.call_args.kwargs["timeout"], 10)
        abrir.side_effect = URLError("erro com 123:token_teste")
        with self.assertRaises(TelegramError) as erro:
            enviar_telegram("123456", MENSAGEM)
        self.assertNotIn("token_teste", str(erro.exception))
        abrir.side_effect = HTTPError("https://example.test/123:token_teste", 403, "erro", {}, BytesIO())
        with self.assertRaisesMessage(TelegramError, "HTTP 403"):
            enviar_telegram("123456", MENSAGEM)
        abrir.side_effect = None
        abrir.return_value.__enter__.return_value.read.return_value = b'{"ok": false}'
        with self.assertRaises(TelegramError):
            enviar_telegram("123456", MENSAGEM)

    @override_settings(TELEGRAM_BOT_TOKEN="")
    def test_token_ausente_preserva_pendente_e_reporta_erro(self):
        LembretePeriodico.objects.create(
            usuario=self.user, telegram_chat_id="123456", proximo_em=self.inicio,
        )
        self.assertContains(self.client.get(reverse("usuario:configuracoes")), "configurar o bot")
        with self.assertRaises(CommandError):
            self.executar(self.inicio)
        self.assertTrue(Notificacao.objects.get(usuario=self.user).telegram_pendente)


@override_settings(TELEGRAM_BOT_TOKEN="123:token_teste")
class BotTelegramTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="candidato")
        self.outro = User.objects.create_user(username="outro")
        LembretePeriodico.objects.create(usuario=self.user, telegram_chat_id="123456")
        LembretePeriodico.objects.create(usuario=self.outro, telegram_chat_id="789012")
        self.client.force_login(self.user)

    @staticmethod
    def update(update_id, chat_id, texto, tipo="private", remetente=None):
        return {
            "update_id": update_id,
            "message": {
                "chat": {"id": chat_id, "type": tipo},
                "from": {"id": chat_id if remetente is None else remetente},
                "text": texto,
            },
        }

    @patch("usuario.management.commands.iniciar_bot_telegram.enviar_telegram")
    @patch("usuario.management.commands.iniciar_bot_telegram.requisicao_telegram")
    def test_pedido_retorna_apenas_nao_lidas_da_conta_e_nao_altera_leitura(self, receber, enviar):
        propria = Notificacao.objects.create(usuario=self.user, mensagem="Vaga própria")
        Notificacao.objects.create(usuario=self.user, mensagem="Lida", lida=True)
        Notificacao.objects.create(usuario=self.outro, mensagem="Vaga de outra conta")
        receber.return_value = [
            self.update(1, 123456, "/notificacoes"),
            self.update(2, 123456, "/notificacoes", tipo="group"),
            self.update(3, 123456, "/notificacoes", remetente=789012),
            self.update(4, 123456, "texto qualquer"),
        ]
        coletar_pedidos()
        self.assertEqual(TelegramEstado.objects.get(pk=1).proximo_update, 5)
        self.assertEqual(TelegramPedido.objects.count(), 1)
        processar_pedidos(StringIO())
        chat_id, resposta = enviar.call_args.args
        self.assertEqual(chat_id, "123456")
        self.assertIn("Vaga própria", resposta)
        self.assertNotIn("Vaga de outra conta", resposta)
        self.assertNotIn("Lida", resposta)
        propria.refresh_from_db()
        self.assertFalse(propria.lida)
        self.assertFalse(TelegramPedido.objects.exists())

    @patch("usuario.management.commands.iniciar_bot_telegram.enviar_telegram")
    @patch("usuario.management.commands.iniciar_bot_telegram.requisicao_telegram")
    def test_start_chat_desconhecido_e_conta_inativa(self, receber, enviar):
        self.user.is_active = False
        self.user.save()
        receber.return_value = [
            self.update(1, 555, "/start"),
            self.update(2, 555, "/notificacoes"),
            self.update(3, 123456, "/notificacoes"),
        ]
        coletar_pedidos()
        processar_pedidos(StringIO())
        respostas = [chamada.args for chamada in enviar.call_args_list]
        self.assertIn("555", respostas[0][1])
        self.assertIn("não está associado a uma conta ativa", respostas[1][1])
        self.assertIn("não está associado a uma conta ativa", respostas[2][1])

    @patch("usuario.management.commands.iniciar_bot_telegram.enviar_telegram")
    @patch("usuario.management.commands.iniciar_bot_telegram.requisicao_telegram")
    def test_falha_de_envio_e_tentativa_posterior_sem_bloquear_outros(self, receber, enviar):
        receber.return_value = [self.update(1, 123456, "/notificacoes"), self.update(2, 789012, "/notificacoes")]
        coletar_pedidos()
        enviar.side_effect = [TelegramError("Falha de teste"), None]
        saida = StringIO()
        processar_pedidos(saida)
        self.assertIn("Falha", saida.getvalue())
        self.assertEqual(list(TelegramPedido.objects.values_list("update_id", flat=True)), [1])
        enviar.side_effect = None
        processar_pedidos(saida)
        self.assertFalse(TelegramPedido.objects.exists())

    @patch("usuario.management.commands.iniciar_bot_telegram.requisicao_telegram")
    def test_offset_persistente_e_resposta_invalida(self, receber):
        receber.return_value = [self.update(5, 123456, "/notificacoes")]
        coletar_pedidos()
        receber.return_value = [self.update(5, 123456, "/notificacoes")]
        coletar_pedidos()
        self.assertEqual(receber.call_args.args[1]["offset"], 6)
        self.assertEqual(TelegramPedido.objects.count(), 1)
        receber.return_value = [{"update_id": "inválido"}]
        with self.assertRaises(TelegramError):
            coletar_pedidos()
        self.assertEqual(TelegramEstado.objects.get(pk=1).proximo_update, 6)

    def test_limite_de_notificacoes_e_chat_nao_pode_ser_compartilhado(self):
        for indice in range(12):
            Notificacao.objects.create(usuario=self.user, mensagem=f"Evento {indice} " + "x" * 300)
        resposta = texto_notificacoes(self.user)
        self.assertIn("Notificações não lidas: 12", resposta)
        self.assertIn("Evento 11", resposta)
        self.assertNotIn("Evento 0 ", resposta)
        self.assertIn("10 mais recentes", resposta)
        self.assertLess(len(resposta), 4096)
        self.client.force_login(self.outro)
        pagina = self.client.post(reverse("usuario:configuracoes"), {
            "secao": "telegram", "telegram-telegram_chat_id": "123456",
        })
        self.assertContains(pagina, "Este chat já está associado a outra conta.")
        self.assertEqual(LembretePeriodico.objects.get(usuario=self.outro).telegram_chat_id, "789012")

    def test_chat_desvinculado_nao_acessa_notificacoes_pendentes(self):
        Notificacao.objects.create(usuario=self.user, mensagem="Dado privado")
        TelegramPedido.objects.create(update_id=1, chat_id="123456", comando="/notificacoes")
        TelegramEstado.objects.create(
            pk=1,
            token_hash=hashlib.sha256(b"123:token_teste").hexdigest(),
        )
        LembretePeriodico.objects.filter(usuario=self.user).update(telegram_chat_id="")
        with patch("usuario.management.commands.iniciar_bot_telegram.enviar_telegram") as enviar:
            processar_pedidos(StringIO())
        self.assertNotIn("Dado privado", enviar.call_args.args[1])
        self.assertIn("não está associado", enviar.call_args.args[1])
