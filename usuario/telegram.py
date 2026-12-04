import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings


class TelegramError(Exception):
    pass


def requisicao_telegram(metodo, dados, timeout=10):
    token = settings.TELEGRAM_BOT_TOKEN
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise TelegramError("Token do bot ausente ou inválido.")
    requisicao = Request(
        f"https://api.telegram.org/bot{token}/{metodo}",
        data=urlencode(dados).encode("utf-8"),
        method="POST",
    )
    try:
        with urlopen(requisicao, timeout=timeout) as resposta:
            resultado = json.loads(resposta.read())
    except HTTPError as erro:
        raise TelegramError(f"Telegram retornou HTTP {erro.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise TelegramError("Não foi possível conectar ao Telegram.") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise TelegramError("Resposta inválida do Telegram.") from None
    if not isinstance(resultado, dict) or resultado.get("ok") is not True:
        raise TelegramError("O Telegram não confirmou a operação.")
    return resultado.get("result")


def enviar_telegram(chat_id, mensagem):
    requisicao_telegram("sendMessage", {"chat_id": chat_id, "text": mensagem})
