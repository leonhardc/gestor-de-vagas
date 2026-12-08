import json
from datetime import date
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.core.cache import cache
from django.test import SimpleTestCase

from .radar_empregos import (
    ErroRadarEmpregos,
    buscar_vagas_radar,
    criar_links_busca,
)


class RadarEmpregosApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @patch("empresa.radar_empregos.urlopen")
    def test_consulta_endpoint_normaliza_resultado_e_respeita_cache(self, urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "items": [
                {
                    "id": 123,
                    "title": "Desenvolvedora Python",
                    "company": "Empresa",
                    "location": "Campinas",
                    "uf": "SP",
                    "salary": None,
                    "salary_label": None,
                    "work_model": "remoto",
                    "job_type": "clt",
                    "family": "tecnologia",
                    "seniority": "pleno",
                    "skills": ["Python", "Django"],
                    "origin_domain": "example.com",
                    "published_at": "2026-12-01T10:30:00-03:00",
                    "url": "https://example.com/vagas/123",
                },
                {
                    "id": 124,
                    "title": "Link inseguro",
                    "url": "javascript:alert(1)",
                },
            ],
            "total": 87,
            "pages": 3,
            "has_more": True,
            "cache_ttl_s": 60,
        }).encode()
        urlopen.return_value = response

        argumentos = {
            "termo": "analista",
            "uf": "SP",
            "regiao": "Campinas",
            "modalidade": "remoto",
            "contrato": "clt",
            "senioridade": "júnior",
            "pagina": 2,
        }
        resultado = buscar_vagas_radar(**argumentos)
        cacheado = buscar_vagas_radar(**argumentos)

        self.assertEqual(resultado, cacheado)
        self.assertEqual(resultado["total"], 87)
        self.assertEqual(resultado["paginas"], 3)
        self.assertTrue(resultado["tem_proxima_pagina"])
        self.assertEqual(len(resultado["vagas"]), 1)
        vaga = resultado["vagas"][0]
        self.assertEqual(vaga["publicado_em"], date(2026, 12, 1))
        self.assertEqual(vaga["salario_label"], "")
        self.assertEqual(vaga["contrato_label"], "CLT")
        self.assertEqual(vaga["modalidade_label"], "Remoto")

        request = urlopen.call_args.args[0]
        parametros = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(parametros["q"], ["analista Campinas"])
        self.assertEqual(parametros["uf"], ["SP"])
        self.assertEqual(parametros["modelo"], ["remoto"])
        self.assertEqual(parametros["contrato"], ["clt"])
        self.assertEqual(parametros["senioridade"], ["júnior"])
        self.assertEqual(parametros["familia"], ["tecnologia"])
        self.assertEqual(parametros["page"], ["2"])
        self.assertEqual(parametros["limit"], ["30"])
        urlopen.assert_called_once()

    @patch("empresa.radar_empregos.urlopen")
    def test_cache_distingue_senioridade_e_omissao_do_filtro(self, urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "items": [], "total": 0, "pages": 0, "has_more": False, "cache_ttl_s": 30,
        }).encode()
        urlopen.return_value = response
        filtros = {"termo": "", "uf": "", "regiao": "", "modalidade": "", "contrato": ""}

        for senioridade in ("", "júnior", "pleno", "sênior"):
            buscar_vagas_radar(**filtros, senioridade=senioridade)
        buscar_vagas_radar(**filtros, senioridade="pleno")

        self.assertEqual(urlopen.call_count, 4)
        consultas = [parse_qs(urlsplit(call.args[0].full_url).query) for call in urlopen.call_args_list]
        self.assertTrue(all(consulta.get("familia") == ["tecnologia"] for consulta in consultas))
        self.assertNotIn("senioridade", consultas[0])
        self.assertEqual([consulta["senioridade"][0] for consulta in consultas[1:]], [
            "júnior", "pleno", "sênior",
        ])

    def test_links_de_busca_escapam_consulta_e_usam_hosts_fixos(self):
        links = criar_links_busca("C# & Python", "São Paulo", "SP")

        self.assertEqual(
            [urlsplit(link["url"]).hostname for link in links],
            [
                "www.linkedin.com",
                "www.google.com",
                "www.indeed.com",
                "www.glassdoor.com",
            ],
        )
        self.assertEqual(
            parse_qs(urlsplit(links[0]["url"]).query)["keywords"],
            ["C# & Python"],
        )
        self.assertEqual(
            parse_qs(urlsplit(links[1]["url"]).query)["q"],
            ["C# & Python São Paulo, SP"],
        )

    def test_rejeita_numero_de_pagina_invalido(self):
        with self.assertRaises(ErroRadarEmpregos):
            buscar_vagas_radar(
                termo="", uf="", regiao="", modalidade="", contrato="", pagina=0,
            )
