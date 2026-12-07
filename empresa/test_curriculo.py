import json
from io import BytesIO
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from docx import Document
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from usuario.models import Usuario
from .curriculo import (
    ErroCurriculo,
    ErroOllama,
    extrair_dados_curriculo_ollama,
    extrair_texto_curriculo,
    melhorar_curriculo_ollama,
)
from .models import Empresa, Vaga


class ExtracaoCurriculoTests(TestCase):
    def setUp(self):
        self.curriculo_txt = SimpleUploadedFile("curriculo.txt", b"Experiencia com Python")

    def test_extrai_texto_de_txt_e_docx(self):
        self.assertEqual(extrair_texto_curriculo(self.curriculo_txt), "Experiencia com Python")

        documento = Document()
        documento.add_paragraph("Desenvolvedor Python")
        tabela = documento.add_table(rows=1, cols=1)
        tabela.cell(0, 0).text = "Django"
        arquivo = BytesIO()
        documento.save(arquivo)
        arquivo.seek(0)
        docx = SimpleUploadedFile("curriculo.docx", arquivo.read())
        texto = extrair_texto_curriculo(docx)
        self.assertIn("Desenvolvedor Python", texto)
        self.assertIn("Django", texto)

    def test_extrai_texto_de_pdf(self):
        pagina = SimpleNamespace(extract_text=lambda: "Analista de dados")
        with patch("empresa.curriculo.PdfReader", return_value=SimpleNamespace(
            is_encrypted=False, pages=[pagina],
        )):
            arquivo = SimpleUploadedFile("curriculo.pdf", b"conteudo")
            self.assertEqual(extrair_texto_curriculo(arquivo), "Analista de dados")

    def test_rejeita_formato_invalido_arquivo_vazio_e_pdf_protegido(self):
        with self.assertRaisesMessage(ErroCurriculo, "formato PDF, DOCX ou TXT"):
            extrair_texto_curriculo(SimpleUploadedFile("curriculo.rtf", b"texto"))
        with self.assertRaisesMessage(ErroCurriculo, "Não foi encontrado texto"):
            extrair_texto_curriculo(SimpleUploadedFile("vazio.txt", b" \n"))

        with patch("empresa.curriculo.PdfReader", return_value=SimpleNamespace(is_encrypted=True)):
            with self.assertRaisesMessage(ErroCurriculo, "protegido por senha"):
                extrair_texto_curriculo(SimpleUploadedFile("protegido.pdf", b"conteudo"))


class ExtracaoEstruturadaCurriculoTests(TestCase):
    @patch("empresa.curriculo.urlopen")
    def test_extrai_dados_json_validos_sem_inventar_datas(self, urlopen):
        extraido = {
            "idiomas": [{"nome": "Inglês", "nivel": "avancado"}],
            "experiencias": [{
                "empresa": "Acme",
                "cargo": "Desenvolvedora",
                "descricao": "Desenvolvimento web",
                "data_inicio": "2020",
                "data_fim": "Atual",
            }],
            "formacoes": [{
                "instituicao": "Universidade",
                "curso": "Computação",
                "descricao": "",
                "data_inicio": "15/01/2020",
                "data_fim": None,
            }],
            "habilidades": [{"nome": "Python", "nivel": "avancado"}],
        }
        urlopen.return_value = BytesIO(
            json.dumps({
                "response": json.dumps(extraido),
                "done": True,
                "done_reason": "stop",
            }).encode("utf-8") + b"\n"
        )

        resultado = extrair_dados_curriculo_ollama(
            "Experiência em desenvolvimento web.",
            base_url="http://127.0.0.1:11434",
            modelo="deepseek-r1",
            timeout=300,
        )

        requisicao = urlopen.call_args.args[0]
        payload = json.loads(requisicao.data)
        self.assertEqual(payload["format"], "json")
        self.assertIn("Experiência em desenvolvimento web.", payload["prompt"])
        self.assertEqual(resultado["experiencias"][0]["data_inicio"], None)
        self.assertEqual(resultado["experiencias"][0]["data_fim"], None)
        self.assertEqual(resultado["formacoes"][0]["data_inicio"].isoformat(), "2020-01-15")

    @patch("empresa.curriculo.urlopen")
    def test_rejeita_dados_estruturados_invalidos(self, urlopen):
        urlopen.return_value = BytesIO(
            json.dumps({
                "response": json.dumps({"idiomas": [{"nivel": "básico"}]}),
                "done": True,
                "done_reason": "stop",
            }).encode("utf-8") + b"\n"
        )

        with self.assertRaises(ErroOllama):
            extrair_dados_curriculo_ollama(
                "Currículo",
                base_url="http://127.0.0.1:11434",
                modelo="deepseek-r1",
                timeout=300,
            )

    @patch("empresa.curriculo.urlopen")
    def test_normaliza_niveis_conhecidos_e_ignora_os_nao_mapeados(self, urlopen):
        extraido = {
            "idiomas": [
                {"nome": "Inglês", "nivel": "Básico"},
                {"nome": "Francês", "nivel": "unclassified"},
            ],
            "experiencias": [],
            "formacoes": [],
            "habilidades": [{"nome": "Python", "nivel": "Intermediário"}],
        }
        urlopen.return_value = BytesIO(
            json.dumps({
                "response": json.dumps(extraido),
                "done": True,
                "done_reason": "stop",
            }).encode("utf-8") + b"\n"
        )

        resultado = extrair_dados_curriculo_ollama(
            "Currículo",
            base_url="http://127.0.0.1:11434",
            modelo="deepseek-r1",
            timeout=300,
        )

        self.assertEqual(resultado["idiomas"][0]["nivel"], "iniciante")
        self.assertEqual(resultado["idiomas"][1]["nivel"], "")
        self.assertEqual(resultado["habilidades"][0]["nivel"], "intermediario")


class OllamaCurriculoTests(TestCase):
    def setUp(self):
        self.vaga = SimpleNamespace(
            titulo="Pessoa desenvolvedora Python",
            empresa=SimpleNamespace(nome="Empresa"),
            descricao="Criar serviços web.",
            requisitos="Python e Django.",
        )

    @patch("empresa.curriculo.urlopen")
    def test_envia_vaga_e_curriculo_e_remove_raciocinio_do_resultado(self, urlopen):
        urlopen.return_value = BytesIO(b"\n".join(
            json.dumps(parte).encode("utf-8")
            for parte in (
                {"response": "<think>raciocinio ", "done": False},
                {"response": "interno</think>Experiência em ", "done": False},
                {"response": "Python e Django", "done": True, "done_reason": "stop"},
            )
        ))

        resultado = melhorar_curriculo_ollama(
            "Experiência com Python",
            self.vaga,
            base_url="http://127.0.0.1:11434/",
            modelo="deepseek-r1",
            timeout=300,
        )

        requisicao = urlopen.call_args.args[0]
        payload = json.loads(requisicao.data)
        self.assertEqual(requisicao.full_url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(payload["model"], "deepseek-r1")
        self.assertTrue(payload["stream"])
        self.assertIn("Python e Django", payload["prompt"])
        self.assertIn("Experiência com Python", payload["prompt"])
        self.assertEqual(resultado, "Experiência em Python e Django")

    @patch("empresa.curriculo.urlopen", side_effect=URLError("offline"))
    def test_falha_de_conexao_gera_erro_explicito(self, _urlopen):
        with self.assertRaisesMessage(ErroOllama, "Não foi possível conectar"):
            melhorar_curriculo_ollama(
                "Currículo",
                self.vaga,
                base_url="http://127.0.0.1:11434",
                modelo="deepseek-r1",
                timeout=300,
            )

    @patch("empresa.curriculo.urlopen", side_effect=TimeoutError("tempo esgotado"))
    def test_tempo_esgotado_nao_e_reportado_como_falha_de_conexao(self, _urlopen):
        with self.assertRaisesMessage(ErroOllama, "demorou demais"):
            melhorar_curriculo_ollama(
                "Currículo", self.vaga, base_url="http://127.0.0.1:11434",
                modelo="deepseek-r1", timeout=300,
            )

    @patch("empresa.curriculo.urlopen")
    def test_fluxo_interrompido_ou_limitado_nao_retorna_curriculo_incompleto(self, urlopen):
        for partes in (
            [{"response": "Incompleto", "done": False}],
            [{"response": "Incompleto", "done": True, "done_reason": "length"}],
        ):
            with self.subTest(partes=partes):
                urlopen.return_value = BytesIO(b"\n".join(
                    json.dumps(parte).encode("utf-8") for parte in partes
                ))
                with self.assertRaises(ErroOllama):
                    melhorar_curriculo_ollama(
                        "Currículo", self.vaga, base_url="http://127.0.0.1:11434",
                        modelo="deepseek-r1", timeout=300,
                    )


class AdaptarCurriculoViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="candidato")
        cls.perfil = Usuario.objects.create(user=cls.user)
        empresa = Empresa.objects.create(
            usuario=cls.perfil,
            nome="Empresa teste",
            cnpj="00.000.000/0001-00",
            endereco="Rua de teste, 100",
        )
        cls.vaga = Vaga.objects.create(
            empresa=empresa,
            titulo="Desenvolvedor Python",
            requisitos="Python e Django",
        )
        outro_usuario = Usuario.objects.create(
            user=User.objects.create_user(username="outro"),
        )
        empresa_alheia = Empresa.objects.create(
            usuario=outro_usuario,
            nome="Empresa alheia",
            cnpj="00.000.000/0002-00",
            endereco="Rua de teste, 200",
        )
        cls.vaga_alheia = Vaga.objects.create(empresa=empresa_alheia, titulo="Vaga alheia")

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("vagas:melhorar_curriculo", args=[self.vaga.pk])

    def test_usa_curriculo_do_perfil_e_mostra_resultado_sem_salva_lo(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.perfil.curriculum.save(
                "curriculo.txt",
                ContentFile(b"Experiencia com Python"),
                save=True,
            )
            with patch("empresa.views.melhorar_curriculo_ollama", return_value="Currículo revisado") as gerar:
                resposta = self.client.post(self.url)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Currículo revisado")
        gerar.assert_called_once()
        self.perfil.refresh_from_db()
        self.assertEqual(self.perfil.curriculum.name, "curriculos/curriculo.txt")

    def test_nao_gera_sem_curriculo_e_restringe_vaga_de_outra_pessoa(self):
        sem_curriculo = self.client.post(self.url)
        self.assertRedirects(sem_curriculo, reverse("vagas:detalhes", args=[self.vaga.pk]))
        self.assertEqual(
            self.client.post(reverse("vagas:melhorar_curriculo", args=[self.vaga_alheia.pk])).status_code,
            404,
        )
