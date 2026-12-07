"""Module 5 - Sprint 2 · story 5.4 · real-time messages over WebSockets."""
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .identity import participant_for_user
from .realtime import group_name
from .routing import websocket_urlpatterns
from .services import create_message, open_conversation

User = get_user_model()


def make_user(email, first, **kw):
    return User.objects.create_user(email=email, password="pw-12345-xyz", first_name=first, last_name="Test", **kw)


def make_chat():
    passenger = make_user("p@example.com", "Sara")
    driver = make_user("d@example.com", "Leila", user_type=User.UserType.DRIVER)
    conversation = open_conversation(
        reservation_reference="R1", trip_reference="1",
        passenger=passenger, driver=driver,
        departure_at=timezone.now() + timedelta(days=1),
    )
    return passenger, driver, conversation


class RealtimeEventTests(TestCase):
    """A change in a conversation sends one event to the group of that conversation."""

    def setUp(self):
        self.passenger, self.driver, self.conv = make_chat()
        self.layer = get_channel_layer()
        self.channel = async_to_sync(self.layer.new_channel)()
        async_to_sync(self.layer.group_add)(group_name(self.conv.pk), self.channel)

    def tearDown(self):
        async_to_sync(self.layer.flush)()

    def receive(self):
        return async_to_sync(self.layer.receive)(self.channel)

    def test_new_message_sends_an_event_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            create_message(conversation=self.conv, sender=participant_for_user(self.passenger), content="Hi")
        self.assertTrue(callbacks)
        event = self.receive()
        self.assertEqual(event["type"], "chat.update")
        self.assertEqual(event["kind"], "message")

    def test_event_carries_no_message_content(self):
        with self.captureOnCommitCallbacks(execute=True):
            create_message(conversation=self.conv, sender=participant_for_user(self.passenger), content="secret")
        self.assertNotIn("secret", str(self.receive()))

    def test_send_view_and_typing_view_send_events(self):
        self.client.force_login(self.passenger)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("communication:send_message", args=[self.conv.pk]), {"content": "Hello"})
        self.assertEqual(self.receive()["kind"], "message")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("communication:typing_status", args=[self.conv.pk]), {"is_typing": "true"})
        self.assertEqual(self.receive()["kind"], "typing")

    def test_read_receipt_sends_an_event(self):
        create_message(conversation=self.conv, sender=participant_for_user(self.passenger), content="Hi")
        self.client.force_login(self.driver)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.get(reverse("communication:poll_messages", args=[self.conv.pk]))
        self.assertEqual(self.receive()["kind"], "read")

    def test_chat_page_knows_its_socket_and_daphne_serves_it(self):
        from django.conf import settings
        self.assertEqual(settings.INSTALLED_APPS[0], "daphne")
        self.client.force_login(self.passenger)
        page = self.client.get(reverse("communication:conversation_detail", args=[self.conv.pk]))
        self.assertContains(page, f'data-ws-path="/ws/chat/{self.conv.pk}/"')


class ChatSocketTests(TransactionTestCase):
    """Only members of the conversation can open its WebSocket."""

    def setUp(self):
        self.passenger, self.driver, self.conv = make_chat()
        self.outsider = make_user("o@example.com", "Omar")

    def connect(self, user):
        communicator = WebsocketCommunicator(URLRouter(websocket_urlpatterns), f"/ws/chat/{self.conv.pk}/")
        communicator.scope["user"] = user
        return communicator

    def test_member_connects_and_receives_the_update(self):
        async def scenario():
            communicator = self.connect(self.driver)
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            await get_channel_layer().group_send(group_name(self.conv.pk), {"type": "chat.update", "kind": "message"})
            self.assertEqual(await communicator.receive_json_from(), {"event": "message"})
            await communicator.disconnect()
        async_to_sync(scenario)()

    def test_outsider_and_visitor_are_refused(self):
        from django.contrib.auth.models import AnonymousUser

        async def scenario(user):
            communicator = self.connect(user)
            connected, _ = await communicator.connect()
            self.assertFalse(connected)
        async_to_sync(scenario)(self.outsider)
        async_to_sync(scenario)(AnonymousUser())

    def test_suspended_member_is_refused(self):
        self.driver.is_active = False
        self.driver.save(update_fields=["is_active"])

        async def scenario():
            connected, _ = await self.connect(self.driver).connect()
            self.assertFalse(connected)
        async_to_sync(scenario)()
