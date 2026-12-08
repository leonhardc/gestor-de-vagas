from unittest.mock import patch
from datetime import date
from urllib.parse import quote

from django.test import Client, TestCase
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.urls import reverse

from .constants import modelo_de_trabalho_choices, tipo_de_emprego_choices
from .models import Candidatura, Empresa, Vaga, VagaExternaSalva
from usuario.models import Usuario


class ListaVagasFiltrosTests(TestCase):
    def test_filtros_usam_os_valores_e_rotulos_das_vagas(self):
        user = User.objects.create_user(username="candidato")
        usuario = Usuario.objects.create(user=user)
        empresa = Empresa.objects.create(
            usuario=usuario,
            nome="Empresa Árvore",
            cnpj="00.000.000/0001-00",
            endereco="Rua de teste, 100",
        )
        Vaga.objects.create(
            empresa=empresa,
            titulo="Desenvolvedor Python",
            modelo_de_trabalho="hibrido",
            tipo_de_emprego="freelance",
        )
        Vaga.objects.create(empresa=empresa, titulo="Vaga sem detalhes")
        self.client.force_login(user)

        response = self.client.get(reverse("vagas:listar"))
        self.assertContains(response, 'data-search="Desenvolvedor Python Empresa Árvore"')
        self.assertContains(response, 'data-modality="hibrido"')
        self.assertContains(response, 'data-type="freelance"')
        self.assertContains(response, 'data-modality=""')
        self.assertContains(response, 'data-type=""')
        for valor, nome in modelo_de_trabalho_choices + tipo_de_emprego_choices:
            self.assertContains(response, f'<option value="{valor}">{nome}</option>', html=True)
        self.assertContains(response, '<i class="bi bi-laptop"></i>Híbrido', html=True)
        self.assertContains(response, '<i class="bi bi-clock"></i>Freelance', html=True)


class ExplorarVagasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        usuario = Usuario.objects.create(user=cls.user)
        empresa = Empresa.objects.create(
            usuario=usuario, nome="Empresa própria",
            cnpj="00.000.000/0001-00", endereco="Rua de teste, 100",
        )
        cls.vaga = Vaga.objects.create(
            empresa=empresa, titulo="Vaga Python",
            modelo_de_trabalho="remoto", tipo_de_emprego="freelance",
        )
        outro_usuario = Usuario.objects.create(user=User.objects.create_user(username="outro"))
        outra_empresa = Empresa.objects.create(
            usuario=outro_usuario, nome="Empresa alheia",
            cnpj="00.000.000/0002-00", endereco="Rua de teste, 200",
        )
        Vaga.objects.create(empresa=outra_empresa, titulo="Vaga alheia")

    @patch("empresa.views.buscar_vagas_radar")
    def test_pagina_exibe_vagas_externas_links_e_filtros(self, buscar):
        buscar.return_value = {
            "vagas": [{
                "id": "123",
                "titulo": "Desenvolvedor remoto",
                "empresa": "Empresa externa",
                "localizacao": "Campinas",
                "uf": "SP",
                "salario_label": "R$ 8.000",
                "modalidade_label": "Remoto",
                "contrato_label": "CLT",
                "familia": "tecnologia",
                "senioridade": "pleno",
                "skills": ["Python"],
                "fonte": "example.com",
                "publicado_em": None,
                "url": "https://example.com/vaga",
            }],
            "tem_proxima_pagina": True,
            "total": 42,
            "paginas": 2,
        }
        self.client.force_login(self.user)
        url = reverse("vagas:explorar")
        inicial = self.client.get(reverse("vagas:listar"))
        self.assertContains(inicial, f'href="{url}"')
        response = self.client.get(url)
        self.assertContains(response, "<h1>Explorar vagas</h1>", html=True)
        self.assertContains(response, "Desenvolvedor remoto")
        self.assertContains(response, "Empresa externa")
        self.assertContains(response, "R$ 8.000")
        self.assertContains(response, "Ver vaga original")
        self.assertNotContains(response, "Vaga Python")
        self.assertNotContains(response, "Vaga alheia")
        self.assertContains(response, 'name="uf"')
        self.assertContains(response, 'name="regiao"')
        self.assertContains(response, 'name="modalidade"')
        self.assertContains(response, 'name="contrato"')
        self.assertContains(response, 'name="senioridade"')
        self.assertContains(response, "LinkedIn")
        self.assertContains(response, "Google Jobs")
        self.assertContains(response, "Indeed")
        self.assertContains(response, "Glassdoor")
        self.assertContains(response, "Radar de Empregos")
        self.assertContains(response, "42")
        self.assertContains(response, "Próxima")
        self.assertContains(response, "Salvar vaga")
        buscar.assert_called_once_with(
            pagina=1, termo="", uf="", regiao="", modalidade="", contrato="", senioridade="",
        )

    @patch("empresa.views.buscar_vagas_radar")
    def test_filtros_sao_enviados_para_a_api(self, buscar):
        buscar.return_value = {
            "vagas": [{
                "empresa": "Empresa",
                "titulo": "Analista de dados",
                "localizacao": "Campinas",
                "uf": "SP",
                "salario_label": "",
                "modalidade_label": "Remoto",
                "contrato_label": "CLT",
                "familia": "dados-bi",
                "senioridade": "pleno",
                "skills": [],
                "fonte": "example.com",
                "publicado_em": None,
                "url": "https://example.com/vaga",
            }],
            "tem_proxima_pagina": False,
            "total": 1,
            "paginas": 1,
        }
        self.client.force_login(self.user)

        response = self.client.get(reverse("vagas:explorar"), {
            "termo": "analista", "uf": "sp", "regiao": "Campinas",
            "modalidade": "remoto", "contrato": "clt", "senioridade": "pleno",
        })

        self.assertContains(response, "Analista de dados")
        buscar.assert_called_once_with(
            pagina=1, termo="analista", uf="SP", regiao="Campinas",
            modalidade="remoto", contrato="clt", senioridade="pleno",
        )

    @patch("empresa.views.buscar_vagas_radar")
    def test_uf_invalida_nao_consulta_a_api(self, buscar):
        self.client.force_login(self.user)

        response = self.client.get(reverse("vagas:explorar"), {"uf": "S"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("uf", response.context["form"].errors)
        buscar.assert_not_called()

    @patch("empresa.views.buscar_vagas_radar")
    def test_exige_login_e_consulta_api_sem_chave(self, buscar):
        buscar.return_value = {
            "vagas": [], "tem_proxima_pagina": False, "total": 0, "paginas": 0,
        }
        url = reverse("vagas:explorar")
        self.assertRedirects(
            self.client.get(url), f'{reverse("usuario:login")}?next={url}',
            fetch_redirect_response=False,
        )
        self.client.force_login(User.objects.create_user(username="sem_vagas"))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Vagas do Radar de Empregos")
        buscar.assert_called_once_with(
            pagina=1, termo="", uf="", regiao="", modalidade="", contrato="", senioridade="",
        )

    @patch("empresa.views.buscar_vagas_radar")
    def test_senioridade_e_mantida_na_paginacao_e_valida_opcoes(self, buscar):
        buscar.return_value = {
            "vagas": [], "tem_proxima_pagina": True, "total": 90, "paginas": 3,
        }
        self.client.force_login(self.user)
        url = reverse("vagas:explorar")

        for senioridade in ("júnior", "pleno", "sênior"):
            with self.subTest(senioridade=senioridade):
                resposta = self.client.get(url, {"senioridade": senioridade, "pagina": 2})
                self.assertEqual(resposta.context["form"].cleaned_data["senioridade"], senioridade)
                self.assertEqual(buscar.call_args.kwargs["senioridade"], senioridade)
                self.assertContains(resposta, f"senioridade={quote(senioridade)}", count=2)
                self.assertContains(resposta, "Anterior")
                self.assertContains(resposta, "Próxima")

        buscar.reset_mock()
        resposta = self.client.get(url, {"senioridade": "inválida"})
        self.assertIn("senioridade", resposta.context["form"].errors)
        buscar.assert_not_called()


class VagasSalvasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        cls.usuario = Usuario.objects.create(user=cls.user)
        empresa = Empresa.objects.create(
            usuario=cls.usuario, nome="Empresa teste",
            cnpj="00.000.000/0001-00", endereco="Rua de teste, 100",
        )
        cls.vaga = Vaga.objects.create(empresa=empresa, titulo="Vaga Python")
        cls.outra_vaga = Vaga.objects.create(empresa=empresa, titulo="Vaga Django")
        cls.outro_user = User.objects.create_user(username="outro")
        cls.outro_usuario = Usuario.objects.create(user=cls.outro_user)
        empresa_alheia = Empresa.objects.create(
            usuario=cls.outro_usuario, nome="Empresa alheia",
            cnpj="00.000.000/0002-00", endereco="Rua de teste, 200",
        )
        cls.vaga_alheia = Vaga.objects.create(empresa=empresa_alheia, titulo="Vaga alheia")

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("vagas:salvar", args=[self.vaga.pk])

    def test_salvar_persistir_listar_e_remover(self):
        pagina = self.client.get(reverse("vagas:listar"))
        self.assertEqual(pagina.context["total_favoritas"], 0)
        self.assertContains(pagina, 'value="salvar"')
        self.assertContains(pagina, f'action="{self.url}"')

        for _ in range(2):
            self.assertRedirects(
                self.client.post(self.url, {"acao": "salvar"}),
                reverse("vagas:listar"),
            )
        self.assertEqual(self.vaga.salva_por.count(), 1)

        pagina = self.client.get(reverse("vagas:listar"))
        self.assertEqual(pagina.context["total_favoritas"], 1)
        self.assertContains(pagina, 'aria-pressed="true"')
        self.assertContains(pagina, 'value="remover"')

        salvas_url = reverse("vagas:listar") + "?salvas=1"
        pagina_salvas = self.client.get(salvas_url)
        self.assertEqual(pagina_salvas.context["total_vagas"], 2)
        self.assertContains(pagina_salvas, "Vaga Python")
        self.assertNotContains(pagina_salvas, "Vaga Django")

        self.assertRedirects(
            self.client.post(self.url, {"acao": "remover", "origem": "salvas"}),
            salvas_url,
        )
        self.assertFalse(self.vaga.salva_por.filter(pk=self.usuario.pk).exists())
        self.assertContains(self.client.get(salvas_url), "Nenhuma vaga salva ainda")

    def test_nao_acessa_ou_salva_vagas_de_outro_usuario(self):
        self.vaga_alheia.salva_por.add(self.outro_usuario)
        pagina = self.client.get(reverse("vagas:listar") + "?salvas=1")
        self.assertEqual(pagina.context["total_favoritas"], 0)
        self.assertNotContains(pagina, "Vaga alheia")
        url_alheia = reverse("vagas:salvar", args=[self.vaga_alheia.pk])
        self.assertEqual(self.client.post(url_alheia, {"acao": "salvar"}).status_code, 404)
        self.assertEqual(self.client.post(url_alheia, {"acao": "remover"}).status_code, 404)
        self.assertTrue(self.vaga_alheia.salva_por.filter(pk=self.outro_usuario.pk).exists())

    def test_requer_post_autenticado_csrf_e_acao_valida(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.client.post(self.url, {"acao": "invalida"}).status_code, 400)
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(self.url, {"acao": "salvar"}).status_code, 403)
        self.assertFalse(self.vaga.salva_por.exists())
        self.client.logout()
        self.assertRedirects(
            self.client.post(self.url, {"acao": "salvar"}),
            f'{reverse("usuario:login")}?next={self.url}',
            fetch_redirect_response=False,
        )


class VagasExternasSalvasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        cls.outro_user = User.objects.create_user(username="outro")
        cls.vaga = {
            "id": "123",
            "titulo": "Vaga pública Python",
            "empresa": "Empresa externa",
            "localizacao": "São Paulo",
            "url": "https://example.com/vaga",
            "modalidade_label": "Remoto",
            "contrato_label": "CLT",
            "salario_label": "",
            "fonte": "example.com",
            "publicado_em": date(2026, 12, 1),
        }
        cls.resultado = {
            "vagas": [cls.vaga], "tem_proxima_pagina": False,
            "total": 1, "paginas": 1,
        }

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("vagas:salvar_externa", args=[123])
        self.salvas = reverse("vagas:listar") + "?salvas=1&aba=externas"

    @patch("empresa.views.buscar_vagas_radar")
    def test_salva_exibe_em_aba_separada_e_remove_sem_api(self, buscar):
        buscar.return_value = self.resultado
        busca_url = reverse("vagas:explorar") + "?termo=Python&pagina=2"
        pagina = self.client.get(busca_url)
        token = pagina.context["vagas_externas"][0]["token_salvar"]
        self.assertContains(pagina, "Salvar vaga")
        for _ in range(2):
            resposta = self.client.post(self.url, {
                "acao": "salvar", "vaga": token, "retorno": busca_url,
            })
            self.assertRedirects(resposta, busca_url, fetch_redirect_response=False)
        self.assertEqual(VagaExternaSalva.objects.filter(user=self.user).count(), 1)

        pagina = self.client.get(busca_url)
        self.assertContains(pagina, "Remover dos salvos")
        self.assertContains(pagina, 'aria-pressed="true"')
        pagina = self.client.get(self.salvas)
        self.assertContains(pagina, "Vaga pública Python")
        self.assertContains(pagina, "https://example.com/vaga")
        self.assertContains(pagina, "01/12/2026")
        self.assertContains(pagina, "Salário: Não informado")
        self.assertNotContains(self.client.get(reverse("vagas:listar") + "?salvas=1"), "Vaga pública Python")
        buscar.reset_mock()
        resposta = self.client.post(self.url, {"acao": "remover", "origem": "salvas"})
        self.assertRedirects(resposta, self.salvas)
        self.assertFalse(VagaExternaSalva.objects.filter(user=self.user).exists())
        self.assertContains(self.client.get(self.salvas), "Nenhuma vaga externa salva ainda")
        buscar.assert_not_called()

    @patch("empresa.views.buscar_vagas_radar")
    def test_isola_usuarios_e_rejeita_assinatura_alterada(self, buscar):
        buscar.return_value = self.resultado
        token = self.client.get(reverse("vagas:explorar")).context["vagas_externas"][0]["token_salvar"]
        self.assertEqual(self.client.post(self.url, {"acao": "salvar", "vaga": token + "x"}).status_code, 400)
        outra_url = reverse("vagas:salvar_externa", args=[124])
        self.assertEqual(self.client.post(outra_url, {"acao": "salvar", "vaga": token}).status_code, 400)
        self.client.post(self.url, {"acao": "salvar", "vaga": token})
        self.client.force_login(self.outro_user)
        self.assertNotContains(self.client.get(self.salvas), "Vaga pública Python")
        self.assertEqual(self.client.post(self.url, {"acao": "remover"}).status_code, 404)
        self.assertEqual(self.client.post(self.url, {"acao": "salvar", "vaga": token}).status_code, 400)
        self.assertTrue(VagaExternaSalva.objects.filter(user=self.user).exists())

    @patch("empresa.views.buscar_vagas_radar")
    def test_requer_post_csrf_e_retorno_local(self, buscar):
        buscar.return_value = self.resultado
        token = self.client.get(reverse("vagas:explorar")).context["vagas_externas"][0]["token_salvar"]
        self.assertEqual(self.client.get(self.url).status_code, 405)
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(self.url, {"acao": "salvar", "vaga": token}).status_code, 403)
        resposta = self.client.post(self.url, {
            "acao": "salvar", "vaga": token, "retorno": "https://example.com/",
        })
        self.assertRedirects(resposta, reverse("vagas:explorar"), fetch_redirect_response=False)
        self.client.logout()
        self.assertRedirects(
            self.client.post(self.url, {"acao": "remover"}),
            f'{reverse("usuario:login")}?next={self.url}', fetch_redirect_response=False,
        )


class CandidaturasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        cls.usuario = Usuario.objects.create(user=cls.user)
        empresa = Empresa.objects.create(
            usuario=cls.usuario, nome="Empresa própria",
            cnpj="00.000.000/0001-00", endereco="Rua de teste, 100",
        )
        cls.vaga = Vaga.objects.create(empresa=empresa, titulo="Vaga Python")
        cls.outra_vaga = Vaga.objects.create(empresa=empresa, titulo="Vaga Django")
        cls.outro_user = User.objects.create_user(username="outro")
        cls.outro_usuario = Usuario.objects.create(user=cls.outro_user)
        outra_empresa = Empresa.objects.create(
            usuario=cls.outro_usuario, nome="Empresa alheia",
            cnpj="00.000.000/0002-00", endereco="Rua de teste, 200",
        )
        cls.vaga_alheia = Vaga.objects.create(empresa=outra_empresa, titulo="Vaga alheia")
        cls.candidatura_alheia = Candidatura.objects.create(
            usuario=cls.outro_usuario, vaga=cls.vaga_alheia, status="pendente",
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.registrar_url = reverse("vagas:registrar_candidatura", args=[self.vaga.pk])
        self.lista_url = reverse("vagas:candidaturas")

    def test_registro_manual_e_idempotente_com_contagem(self):
        detalhes = self.client.get(reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.assertContains(detalhes, f'action="{self.registrar_url}"')
        self.assertContains(detalhes, "não envia uma candidatura à empresa")

        self.assertRedirects(self.client.post(self.registrar_url), self.lista_url)
        candidatura = Candidatura.objects.get(usuario=self.usuario, vaga=self.vaga)
        self.assertEqual(candidatura.status, "pendente")
        candidatura.status = "aprovado"
        candidatura.save()
        self.assertRedirects(self.client.post(self.registrar_url), self.lista_url)
        candidatura.refresh_from_db()
        self.assertEqual(candidatura.status, "aprovado")
        self.assertEqual(Candidatura.objects.filter(usuario=self.usuario, vaga=self.vaga).count(), 1)

        detalhes = self.client.get(reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.assertContains(detalhes, reverse("vagas:editar_candidatura", args=[candidatura.pk]))
        self.assertNotContains(detalhes, f'action="{self.registrar_url}"')
        self.assertEqual(self.client.get(reverse("vagas:listar")).context["total_candidaturas"], 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Candidatura.objects.create(usuario=self.usuario, vaga=self.vaga)

    def test_lista_exibe_status_e_candidaturas_sem_status(self):
        candidatura = Candidatura.objects.create(
            usuario=self.usuario, vaga=self.vaga, status="pendente", notas="Aguardando retorno",
        )
        sem_status = Candidatura.objects.create(usuario=self.usuario, vaga=self.outra_vaga)
        response = self.client.get(self.lista_url)
        self.assertContains(response, reverse("vagas:nova_candidatura"))
        self.assertNotContains(response, "Aguardando retorno")
        self.assertContains(
            self.client.get(reverse("vagas:editar_candidatura", args=[candidatura.pk])),
            "Aguardando retorno",
        )
        self.assertContains(response, "Status: Pendente")
        self.assertContains(response, "Status: Não informado")
        self.assertNotContains(response, "Vaga alheia")
        self.assertQuerySetEqual(
            response.context["candidaturas"], [sem_status, candidatura],
        )

    def test_editar_status_e_notas_e_validacao(self):
        candidatura = Candidatura.objects.create(
            usuario=self.usuario, vaga=self.vaga, status="pendente",
        )
        url = reverse("vagas:editar_candidatura", args=[candidatura.pk])
        self.assertContains(self.client.get(url), "Vaga Python")
        response = self.client.post(url, {"status": "invalido", "notas": "Não salvar"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("status", response.context["form"].errors)
        candidatura.refresh_from_db()
        self.assertEqual(candidatura.status, "pendente")
        self.assertRedirects(
            self.client.post(url, {"status": "rejeitado", "notas": "Feedback recebido"}),
            self.lista_url,
        )
        candidatura.refresh_from_db()
        self.assertEqual(candidatura.status, "rejeitado")
        self.assertEqual(candidatura.notas, "Feedback recebido")
        response = self.client.get(self.lista_url)
        self.assertContains(response, "Status: Rejeitado")

    def test_nova_candidatura_lista_vagas_proprias_e_registra(self):
        url = reverse("vagas:nova_candidatura")
        existente = Candidatura.objects.create(
            usuario=self.usuario, vaga=self.outra_vaga, status="aprovado",
        )
        response = self.client.get(url)
        self.assertContains(response, "Vaga Python — Empresa própria")
        self.assertNotContains(response, "Vaga Django")
        self.assertNotContains(response, "Vaga alheia")
        self.assertContains(response, "não envia uma candidatura à empresa")
        self.assertRedirects(self.client.post(url, {"vaga": self.vaga.pk}), self.lista_url)
        candidatura = Candidatura.objects.get(usuario=self.usuario, vaga=self.vaga)
        self.assertEqual(candidatura.status, "pendente")
        existente.refresh_from_db()
        self.assertEqual(existente.status, "aprovado")

    def test_nova_candidatura_rejeita_vaga_alheia_e_duplicada(self):
        url = reverse("vagas:nova_candidatura")
        Candidatura.objects.create(usuario=self.usuario, vaga=self.vaga, status="aprovado")
        for vaga in (self.vaga, self.vaga_alheia):
            response = self.client.post(url, {"vaga": vaga.pk})
            self.assertEqual(response.status_code, 200)
            self.assertIn("vaga", response.context["form"].errors)
        self.assertEqual(Candidatura.objects.filter(usuario=self.usuario).count(), 1)

    def test_nova_candidatura_vazia_exige_login_e_csrf(self):
        url = reverse("vagas:nova_candidatura")
        Candidatura.objects.create(usuario=self.usuario, vaga=self.vaga)
        Candidatura.objects.create(usuario=self.usuario, vaga=self.outra_vaga)
        response = self.client.get(url)
        self.assertContains(response, "Não há vagas disponíveis")
        self.assertContains(response, f'href="{reverse("vagas:cadastrar")}"')
        self.assertContains(response, "disabled")
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(url, {"vaga": self.vaga.pk}).status_code, 403)
        self.client.logout()
        self.assertRedirects(
            self.client.get(url), f'{reverse("usuario:login")}?next={url}',
            fetch_redirect_response=False,
        )

    def test_restricoes_de_acesso_metodo_e_csrf(self):
        self.assertEqual(self.client.get(self.registrar_url).status_code, 405)
        self.assertEqual(
            self.client.post(reverse("vagas:registrar_candidatura", args=[self.vaga_alheia.pk])).status_code,
            404,
        )
        url_alheia = reverse("vagas:editar_candidatura", args=[self.candidatura_alheia.pk])
        self.assertEqual(self.client.get(url_alheia).status_code, 404)
        self.assertEqual(self.client.post(url_alheia, {"status": "aprovado"}).status_code, 404)
        client_csrf = Client(enforce_csrf_checks=True)
        client_csrf.force_login(self.user)
        self.assertEqual(client_csrf.post(self.registrar_url).status_code, 403)
        self.assertFalse(Candidatura.objects.filter(usuario=self.usuario).exists())
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.lista_url),
            f'{reverse("usuario:login")}?next={self.lista_url}',
            fetch_redirect_response=False,
        )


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


class EditarVagaViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        usuario = Usuario.objects.create(user=cls.user)
        cls.empresa = Empresa.objects.create(
            usuario=usuario,
            nome="Empresa teste",
            cnpj="00.000.000/0001-00",
            endereco="Rua de teste, 100",
        )
        cls.outra_empresa = Empresa.objects.create(
            usuario=usuario,
            nome="Outra empresa",
            cnpj="00.000.000/0002-00",
            endereco="Rua de teste, 200",
        )
        cls.vaga = Vaga.objects.create(
            empresa=cls.empresa,
            titulo="Desenvolvedor Python",
            descricao="Descrição original",
        )
        outro_user = User.objects.create_user(username="outro")
        outro_usuario = Usuario.objects.create(user=outro_user)
        cls.empresa_alheia = Empresa.objects.create(
            usuario=outro_usuario,
            nome="Empresa alheia",
            cnpj="00.000.000/0003-00",
            endereco="Rua de teste, 300",
        )
        cls.outro_user = outro_user

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("vagas:editar", args=[self.vaga.pk])

    def test_links_e_formulario_preenchido(self):
        for pagina in ("vagas:listar", "vagas:detalhes"):
            args = [self.vaga.pk] if pagina == "vagas:detalhes" else []
            self.assertContains(self.client.get(reverse(pagina, args=args)), f'href="{self.url}"')

        response = self.client.get(self.url)
        self.assertContains(response, "Desenvolvedor Python")
        self.assertContains(response, "Descrição original")
        self.assertEqual(response.context["form"].instance.pk, self.vaga.pk)
        self.assertQuerySetEqual(
            response.context["form"].fields["empresa"].queryset,
            [self.empresa, self.outra_empresa],
            ordered=False,
        )

    def test_salva_alteracoes_na_vaga_existente(self):
        response = self.client.post(self.url, {
            "empresa": self.outra_empresa.pk,
            "titulo": "Desenvolvedor Django",
            "descricao": "Descrição atualizada",
        })
        self.assertRedirects(response, reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.vaga.refresh_from_db()
        self.assertEqual(self.vaga.titulo, "Desenvolvedor Django")
        self.assertEqual(self.vaga.descricao, "Descrição atualizada")
        self.assertEqual(self.vaga.empresa, self.outra_empresa)
        self.assertEqual(Vaga.objects.count(), 1)

    def test_dados_invalidos_nao_sao_salvos(self):
        response = self.client.post(self.url, {
            "empresa": self.empresa.pk,
            "titulo": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "titulo", "Este campo é obrigatório.")
        self.vaga.refresh_from_db()
        self.assertEqual(self.vaga.titulo, "Desenvolvedor Python")

    def test_nao_permite_selecionar_empresa_de_outro_usuario(self):
        response = self.client.post(self.url, {
            "empresa": self.empresa_alheia.pk,
            "titulo": "Tentativa de alteração",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("empresa", response.context["form"].errors)
        self.vaga.refresh_from_db()
        self.assertEqual(self.vaga.empresa, self.empresa)
        self.assertEqual(self.vaga.titulo, "Desenvolvedor Python")

    def test_outro_usuario_nao_pode_visualizar_ou_editar(self):
        self.client.force_login(self.outro_user)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {
            "empresa": self.empresa_alheia.pk,
            "titulo": "Tentativa de alteração",
        }).status_code, 404)
        self.vaga.refresh_from_db()
        self.assertEqual(self.vaga.titulo, "Desenvolvedor Python")

    def test_vaga_inexistente_e_usuario_nao_autenticado(self):
        self.assertEqual(
            self.client.get(reverse("vagas:editar", args=[self.vaga.pk + 100])).status_code,
            404,
        )
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.url),
            f'{reverse("usuario:login")}?next={self.url}',
            fetch_redirect_response=False,
        )
