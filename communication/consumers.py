"""Module 5 - Sprint 2 · story 5.4 · WebSocket of one conversation.

Only a logged-in, active member of the conversation can connect. The socket
carries no message content: it only says "something changed", and the page
reloads the change through the normal, permission-checked JSON view.
"""
import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from .identity import participant_for_user
from .models import Conversation
from .realtime import group_name


class ChatConsumer(AsyncWebsocketConsumer):
    group = None

    async def connect(self):
        conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        if not await self._is_member(self.scope.get("user"), conversation_id):
            await self.close(code=4403)
            return
        self.group = group_name(conversation_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        """The browser only listens; it sends through the normal POST views."""

    async def chat_update(self, event):
        await self.send(text_data=json.dumps({"event": event.get("kind", "update")}))

    @database_sync_to_async
    def _is_member(self, user, conversation_id):
        if user is None or not user.is_authenticated or not user.is_active:
            return False
        conversation = Conversation.objects.filter(pk=conversation_id).first()
        return conversation is not None and conversation.includes(participant_for_user(user))
