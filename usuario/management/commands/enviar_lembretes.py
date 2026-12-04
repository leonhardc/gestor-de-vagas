from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from usuario.models import LembretePeriodico, Notificacao
from usuario.telegram import TelegramError, enviar_telegram


MENSAGEM = "Lembrete: revise suas vagas e candidaturas no VagaFlow."


class Command(BaseCommand):
    help = "Gera lembretes a cada dois dias e envia ao Telegram quando configurado."

    def handle(self, *args, **options):
        agora = timezone.now()
        criados = 0
        for user_id in User.objects.filter(is_active=True).values_list("pk", flat=True).iterator():
            lembrete, _ = LembretePeriodico.objects.get_or_create(usuario_id=user_id)
            with transaction.atomic():
                lembrete = LembretePeriodico.objects.select_for_update().get(pk=lembrete.pk)
                if lembrete.proximo_em <= agora:
                    Notificacao.objects.create(
                        usuario_id=user_id,
                        mensagem=MENSAGEM,
                        telegram_pendente=bool(lembrete.telegram_chat_id),
                    )
                    lembrete.proximo_em = agora + timedelta(days=2)
                    lembrete.save(update_fields=["proximo_em"])
                    criados += 1

        falhas = 0
        pendentes = Notificacao.objects.filter(
            telegram_pendente=True, usuario__is_active=True
        ).values_list("pk", "usuario_id").iterator()
        for notificacao_id, user_id in pendentes:
            try:
                with transaction.atomic():
                    lembrete = LembretePeriodico.objects.select_for_update().get(usuario_id=user_id)
                    notificacao = Notificacao.objects.select_for_update().get(pk=notificacao_id)
                    if not notificacao.telegram_pendente:
                        continue
                    if lembrete.telegram_chat_id:
                        enviar_telegram(lembrete.telegram_chat_id, notificacao.mensagem)
                    notificacao.telegram_pendente = False
                    notificacao.save(update_fields=["telegram_pendente"])
            except TelegramError as erro:
                falhas += 1
                self.stderr.write(f"Falha ao enviar lembrete para o usuário {user_id}: {erro}")

        self.stdout.write(f"Lembretes criados: {criados}.")
        if falhas:
            raise CommandError(f"{falhas} envio(s) pendente(s); tente novamente na próxima execução.")
