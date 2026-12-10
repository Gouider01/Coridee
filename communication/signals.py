"""Module 5 - Sprint 2 · story 5.4 · push a real-time event on every chat change."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import ConversationMembership, ConversationTypingStatus, Message, MessageReaction
from .realtime import notify_conversation


@receiver([post_save, post_delete], sender=Message)
def message_changed(sender, instance, **kwargs):
    notify_conversation(instance.conversation_id, "message")


@receiver([post_save, post_delete], sender=MessageReaction)
def reaction_changed(sender, instance, **kwargs):
    conversation_id = (
        Message.objects.filter(pk=instance.message_id).values_list("conversation_id", flat=True).first()
    )
    notify_conversation(conversation_id, "reaction")


@receiver([post_save, post_delete], sender=ConversationTypingStatus)
def typing_changed(sender, instance, **kwargs):
    notify_conversation(instance.conversation_id, "typing")


@receiver(post_save, sender=ConversationMembership)
def member_joined(sender, instance, **kwargs):
    notify_conversation(instance.conversation_id, "member")
