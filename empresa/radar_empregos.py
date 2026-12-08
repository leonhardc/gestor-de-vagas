import hashlib
import json
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.core.cache import cache


API_URL = "https://radardeempregos.com/api/portal/jobs"
PAGE_SIZE = 30
DEFAULT_CACHE_SECONDS = 30
MODALIDADES_VAGA = (
    ("", "Todas as modalidades"),
    ("remoto", "Remoto"),
    ("hibrido", "Híbrido"),
    ("presencial", "Presencial"),
)
CONTRATOS_VAGA = (
    ("", "Todos os vínculos"),
    ("clt", "CLT"),
    ("pj", "PJ"),
)
_ROTULOS_MODALIDADE = dict(MODALIDADES_VAGA)
_ROTULOS_CONTRATO = {
    "clt": "CLT",
    "pj": "PJ",
    "estagio": "Estágio",
    "aprendiz": "Aprendiz",
    "temporario": "Temporário",
    "freelancer": "Freelancer",
}


class ErroRadarEmpregos(RuntimeError):
    pass


def _texto(valor):
    return valor.strip() if isinstance(valor, str) else ""


def _data_publicacao(valor):
    if not isinstance(valor, str) or not valor.strip():
        return None
    try:
        return datetime.fromisoformat(valor.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _url_segura(valor):
    if not isinstance(valor, str):
        return ""
    try:
        partes = urlsplit(valor)
    except ValueError:
        return ""
    if partes.scheme not in {"http", "https"} or not partes.netloc:
        return ""
    return valor


def _normalizar_vaga(vaga):
    if not isinstance(vaga, dict):
        return None
    titulo = _texto(vaga.get("title"))
    url = _url_segura(vaga.get("url"))
    if not titulo or not url:
        return None

    modelo = _texto(vaga.get("work_model")).casefold()
    contrato = _texto(vaga.get("job_type")).casefold()
    skills = vaga.get("skills")
    skills = [_texto(skill) for skill in skills if isinstance(skill, str)] \
        if isinstance(skills, list) else []
    skills = [skill for skill in skills if skill]
    publicado_em = _data_publicacao(vaga.get("published_at"))
    if publicado_em is None:
        publicado_em = _data_publicacao(vaga.get("date_posted"))

    return {
        "id": str(vaga.get("id", "")),
        "titulo": titulo,
        "empresa": _texto(vaga.get("company")) or "Empresa não informada",
        "localizacao": _texto(vaga.get("location")) or "Localização não informada",
        "uf": _texto(vaga.get("uf")),
        "salario_label": _texto(vaga.get("salary_label")),
        "modalidade_label": _ROTULOS_MODALIDADE.get(modelo, "Não informado"),
        "contrato_label": _ROTULOS_CONTRATO.get(contrato, _texto(vaga.get("job_type")))
        or "Não informado",
        "familia": _texto(vaga.get("family")),
        "senioridade": _texto(vaga.get("seniority")),
        "skills": skills,
        "fonte": _texto(vaga.get("origin_domain")) or _texto(vaga.get("source"))
        or "Origem não informada",
        "publicado_em": publicado_em,
        "url": url,
    }


def _mensagem_erro_api(dados):
    if not isinstance(dados, dict):
        return ""
    detalhe = dados.get("detail")
    if isinstance(detalhe, dict):
        erro = detalhe.get("error")
        if isinstance(erro, dict):
            return _texto(erro.get("message"))
    erro = dados.get("error")
    if isinstance(erro, dict):
        return _texto(erro.get("message"))
    return ""


def _decodificar_json(conteudo):
    try:
        return json.loads(conteudo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def buscar_vagas_radar(*, termo, uf, regiao, modalidade, contrato, senioridade="", pagina=1, timeout=10):
    if not isinstance(pagina, int) or isinstance(pagina, bool) or pagina < 1:
        raise ErroRadarEmpregos("A página solicitada é inválida.")

    consulta = " ".join(parte.strip() for parte in (termo, regiao) if parte.strip())
    parametros = {
        "page": pagina,
        "limit": PAGE_SIZE,
        "sort": "relevancia" if consulta else "recentes",
        "familia": "tecnologia",
    }
    if consulta:
        parametros["q"] = consulta
    if uf:
        parametros["uf"] = uf.upper()
    if modalidade:
        parametros["modelo"] = modalidade
    if contrato:
        parametros["contrato"] = contrato
    if senioridade:
        parametros["senioridade"] = senioridade

    query = urlencode(parametros)
    chave_cache = "radar_jobs_v1_" + hashlib.sha256(query.encode("utf-8")).hexdigest()
    resultado_cache = cache.get(chave_cache)
    if resultado_cache is not None:
        return resultado_cache

    requisicao = Request(
        f"{API_URL}?{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": "VagaFlow public job search",
        },
    )
    try:
        with urlopen(requisicao, timeout=timeout) as resposta:
            dados = _decodificar_json(resposta.read())
    except HTTPError as erro:
        conteudo = erro.read()
        erro.close()
        mensagem = _mensagem_erro_api(_decodificar_json(conteudo))
        if mensagem:
            raise ErroRadarEmpregos(mensagem) from erro
        if erro.code == 429:
            raise ErroRadarEmpregos(
                "O Radar de Empregos está limitando as consultas. Aguarde e tente novamente."
            ) from erro
        raise ErroRadarEmpregos(
            f"O Radar de Empregos respondeu com erro HTTP {erro.code}."
        ) from erro
    except TimeoutError as erro:
        raise ErroRadarEmpregos("A busca pública demorou demais para responder.") from erro
    except URLError as erro:
        if isinstance(erro.reason, TimeoutError):
            raise ErroRadarEmpregos("A busca pública demorou demais para responder.") from erro
        raise ErroRadarEmpregos("Não foi possível conectar ao Radar de Empregos.") from erro
    except OSError as erro:
        raise ErroRadarEmpregos("Não foi possível ler a resposta do Radar de Empregos.") from erro

    if not isinstance(dados, dict) or not isinstance(dados.get("items"), list):
        mensagem = _mensagem_erro_api(dados)
        if mensagem:
            raise ErroRadarEmpregos(mensagem)
        raise ErroRadarEmpregos("O Radar de Empregos retornou uma resposta inválida.")

    vagas = [
        normalizada
        for vaga in dados["items"]
        if (normalizada := _normalizar_vaga(vaga)) is not None
    ]
    total = dados.get("total")
    paginas = dados.get("pages")
    resultado = {
        "vagas": vagas,
        "tem_proxima_pagina": dados.get("has_more") is True,
        "total": total if isinstance(total, int) and not isinstance(total, bool) else 0,
        "paginas": paginas if isinstance(paginas, int) and not isinstance(paginas, bool) else 0,
    }
    ttl = dados.get("cache_ttl_s")
    ttl = ttl if isinstance(ttl, int) and not isinstance(ttl, bool) and ttl > 0 else DEFAULT_CACHE_SECONDS
    cache.set(chave_cache, resultado, ttl)
    return resultado


def criar_links_busca(termo, regiao, uf):
    localizacao = ", ".join(valor.strip() for valor in (regiao, uf) if valor.strip())
    consulta_google = " ".join(valor for valor in (termo.strip(), localizacao) if valor)
    return [
        {
            "nome": "LinkedIn",
            "url": "https://www.linkedin.com/jobs/search/?"
            + urlencode({"keywords": termo, "location": localizacao}),
        },
        {
            "nome": "Google Jobs",
            "url": "https://www.google.com/search?"
            + urlencode({"q": consulta_google, "ibp": "htl;jobs"}),
        },
        {
            "nome": "Indeed",
            "url": "https://www.indeed.com/jobs?"
            + urlencode({"q": termo, "l": localizacao}),
        },
        {
            "nome": "Glassdoor",
            "url": "https://www.glassdoor.com/Job/jobs.htm?"
            + urlencode({"sc.keyword": termo, "locKeyword": localizacao}),
        },
    ]
