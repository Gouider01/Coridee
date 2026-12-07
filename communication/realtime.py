"""Module 5 - Sprint 2 · story 5.4 · real-time messages (WebSockets, Django Channels).

Every change in a conversation (new / edited / deleted / pinned message, reaction,
read receipt, typing, new member) sends one small "update" event to the group of
that conversation. The browser of each member listens on /ws/chat/<id>/ and, on
the event, fetches the change at once through the existing poll_messages JSON view.
So the screen updates instantly, and the HTML / permissions logic stays in ONE place.
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)


def group_name(conversation_id):
    return f"chat_{conversation_id}"


def notify_conversation(conversation_id, kind="update"):
    """Tell every open chat page of this conversation that something changed.

    Sent after the database commit, so the browser never fetches data that is
    not saved yet. A failure never breaks the request: the page still syncs
    through its slow fallback poll.
    """
    if not conversation_id:
        return

    def send():
        layer = get_channel_layer()
        if layer is None:
            return
        try:
            async_to_sync(layer.group_send)(
                group_name(conversation_id),
                {"type": "chat.update", "kind": kind},
            )
        except Exception:  # real time is a bonus, never an error for the user
            logger.warning("Real-time notify failed for conversation %s", conversation_id, exc_info=True)

    transaction.on_commit(send)
