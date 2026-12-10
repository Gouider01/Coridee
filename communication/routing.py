"""Module 5 - Sprint 2 · story 5.4 · WebSocket URLs (served by Daphne through config/asgi.py)."""
from django.urls import path

from .consumers import ChatConsumer

websocket_urlpatterns = [
    path("ws/chat/<int:conversation_id>/", ChatConsumer.as_asgi()),
]
