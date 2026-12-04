import hashlib
import json
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from usuario.models import LembretePeriodico, Notificacao, TelegramEstado, TelegramPedido
from usuario.telegram import TelegramError, enviar_telegram, requisicao_telegram


def coletar_pedidos():
    token_hash = hashlib.sha256(settings.TELEGRAM_BOT_TOKEN.encode()).hexdigest()
    TelegramEstado.objects.get_or_create(pk=1, defaults={"token_hash": token_hash})
    with transaction.atomic():
        estado = TelegramEstado.objects.select_for_update().get(pk=1)
        if estado.token_hash != token_hash:
            TelegramPedido.objects.all().delete()
            estado.token_hash = token_hash
            estado.proximo_update = 0
        updates = requisicao_telegram(
            "getUpdates",
            {"offset": estado.proximo_update, "timeout": 20, "limit": 50, "allowed_updates": json.dumps(["message"])},
            timeout=30,
        )
        if not isinstance(updates, list):
            raise TelegramError("Resposta inválida do Telegram.")
        if any(
            not isinstance(update, dict)
            or type(update.get("update_id")) is not int
            or not 0 <= update["update_id"] < 2**63 - 1
            for update in updates
        ):
            raise TelegramError("Atualização inválida do Telegram.")
        for update in sorted(updates, key=lambda item: item["update_id"]):
            update_id = update["update_id"]
            if update_id < estado.proximo_update:
                continue
            mensagem = update.get("message")
            if isinstance(mensagem, dict):
                chat = mensagem.get("chat")
                remetente = mensagem.get("from")
                texto = mensagem.get("text")
                if isinstance(chat, dict) and isinstance(remetente, dict) and isinstance(texto, str):
                    chat_id = chat.get("id")
                    comando = texto.split(maxsplit=1)[0] if texto.split() else ""
                    if (
                        chat.get("type") == "private"
                        and type(chat_id) is int
                        and 0 < chat_id < 10**16
                        and remetente.get("id") == chat_id
                        and comando in ("/start", "/notificacoes")
                    ):
                        TelegramPedido.objects.get_or_create(
                            update_id=update_id,
                            defaults={"chat_id": str(chat_id), "comando": comando},
                        )
            estado.proximo_update = update_id + 1
        estado.save(update_fields=["token_hash", "proximo_update"])


def texto_notificacoes(usuario):
    itens = Notificacao.objects.filter(usuario=usuario, lida=False)
    total = itens.count()
    if not total:
        return "Você não possui notificações não lidas."
    linhas = [f"Notificações não lidas: {total}"]
    for item in itens[:10]:
        mensagem = " ".join(item.mensagem.split())
        if len(mensagem) > 200:
            mensagem = mensagem[:199] + "…"
        data = timezone.localtime(item.criada_em).strftime("%d/%m/%Y %H:%M")
        linhas.append(f"• {data} — {mensagem}")
    if total > 10:
        linhas.append("Exibindo as 10 mais recentes. Consulte as demais na aplicação.")
    return "\n".join(linhas)


def processar_pedidos(stderr):
    token_hash = hashlib.sha256(settings.TELEGRAM_BOT_TOKEN.encode()).hexdigest()
    if not TelegramEstado.objects.filter(pk=1, token_hash=token_hash).exists():
        return
    for pedido_id in TelegramPedido.objects.order_by("update_id").values_list("pk", flat=True).iterator():
        try:
            with transaction.atomic():
                pedido = TelegramPedido.objects.select_for_update().filter(pk=pedido_id).first()
                if not pedido:
                    continue
                if pedido.comando == "/start":
                    resposta = (
                        f"Seu ID de chat é {pedido.chat_id}. Informe-o em Configurações > Telegram "
                        "no VagaFlow e use /notificacoes para consultar suas notificações não lidas."
                    )
                else:
                    lembrete = LembretePeriodico.objects.select_for_update().filter(
                        telegram_chat_id=pedido.chat_id, usuario__is_active=True,
                    ).first()
                    resposta = (
                        texto_notificacoes(lembrete.usuario) if lembrete
                        else "Este chat não está associado a uma conta ativa no VagaFlow."
                    )
                enviar_telegram(pedido.chat_id, resposta)
                pedido.delete()
        except TelegramError as erro:
            stderr.write(f"Falha ao responder pedido do Telegram: {erro}")


class Command(BaseCommand):
    help = "Atende pedidos de notificações pelo Telegram em um processo contínuo."

    def handle(self, *args, **options):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("Configure TELEGRAM_BOT_TOKEN antes de iniciar o bot.")
        self.stdout.write("Bot do Telegram iniciado.")
        conectado = False
        while True:
            try:
                coletar_pedidos()
                if not conectado:
                    self.stdout.write("Bot conectado ao Telegram.")
                    conectado = True
            except TelegramError as erro:
                self.stderr.write(f"Falha ao receber pedidos do Telegram: {erro}")
                time.sleep(5)
            processar_pedidos(self.stderr)
