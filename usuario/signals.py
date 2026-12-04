from django.db.models.signals import m2m_changed, post_save, pre_save
from django.dispatch import receiver

from empresa.models import Candidatura, Empresa, Vaga
from .models import (
    ExperienciaProfissional, FormacaoAcademica, Habilidade, Idioma, Notificacao, Usuario,
)


@receiver(pre_save, sender=Usuario)
def verificar_alteracao_perfil(sender, instance, raw, using, update_fields, **kwargs):
    if raw or not instance.pk:
        return
    campos = [
        "data_nascimento", "cpf", "rg", "sexo", "nacionalidade", "estado_civil",
        "escolaridade", "linkedin", "github", "portfolio", "foto_perfil", "curriculum", "bio",
    ]
    if update_fields is not None:
        campos = [campo for campo in campos if campo in update_fields]
    if not campos:
        instance._perfil_alterado = False
        return
    anterior = sender.objects.using(using).filter(pk=instance.pk).values(*campos).first()
    instance._perfil_alterado = anterior is not None and any(
        (anterior[campo] or "") != (getattr(instance, campo) or "") for campo in campos
    )


@receiver(post_save, sender=Usuario)
def notificar_perfil(sender, instance, created, raw, using, **kwargs):
    if not raw and (created or getattr(instance, "_perfil_alterado", False)):
        Notificacao.objects.using(using).create(
            usuario_id=instance.user_id,
            mensagem="Perfil profissional cadastrado." if created else "Perfil profissional atualizado.",
        )


@receiver(post_save, sender=Empresa)
@receiver(post_save, sender=Vaga)
@receiver(post_save, sender=Candidatura)
@receiver(post_save, sender=Habilidade)
@receiver(post_save, sender=Idioma)
@receiver(post_save, sender=ExperienciaProfissional)
@receiver(post_save, sender=FormacaoAcademica)
def notificar_registro(sender, instance, created, raw, using, **kwargs):
    if raw:
        return
    if sender is Empresa:
        usuario = instance.usuario
        mensagem = f"Empresa {'cadastrada' if created else 'atualizada'}: {instance.nome}."
    elif sender is Vaga:
        usuario = instance.empresa.usuario
        mensagem = f"Vaga {'cadastrada' if created else 'atualizada'}: {instance.titulo}."
    elif sender is Candidatura:
        usuario = instance.usuario
        mensagem = f"Candidatura {'registrada' if created else 'atualizada'}: {instance.vaga.titulo}."
    else:
        usuario = instance.usuario
        nomes = {
            Habilidade: ("Habilidade", "nome"),
            Idioma: ("Idioma", "nome"),
            ExperienciaProfissional: ("Experiência", "cargo"),
            FormacaoAcademica: ("Formação", "curso"),
        }
        tipo, campo = nomes[sender]
        mensagem = f"{tipo} {'cadastrada' if created else 'atualizada'}: {getattr(instance, campo)}."
    Notificacao.objects.using(using).create(usuario_id=usuario.user_id, mensagem=mensagem)


@receiver(m2m_changed, sender=Vaga.salva_por.through)
def notificar_vaga_salva(sender, instance, action, reverse, pk_set, using, **kwargs):
    if action != "post_add" or not pk_set:
        return
    if reverse:
        for vaga in Vaga.objects.using(using).filter(pk__in=pk_set):
            Notificacao.objects.using(using).create(
                usuario_id=instance.user_id, mensagem=f"Vaga salva: {vaga.titulo}."
            )
    else:
        for usuario in Usuario.objects.using(using).filter(pk__in=pk_set):
            Notificacao.objects.using(using).create(
                usuario_id=usuario.user_id, mensagem=f"Vaga salva: {instance.titulo}."
            )
