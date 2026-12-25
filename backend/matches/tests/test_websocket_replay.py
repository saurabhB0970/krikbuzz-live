from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase

from matches.engine import ensure_demo_match, record_delivery
from matches.routing import websocket_urlpatterns


class WebSocketReplayTests(TransactionTestCase):
    reset_sequences = True

    async def test_ws_replays_missed_balls_in_ascending_order_and_receives_live(self):
        await sync_to_async(ensure_demo_match)()
        await sync_to_async(record_delivery)("demo", bat_runs=1)
        await sync_to_async(record_delivery)("demo", bat_runs=4)
        await sync_to_async(record_delivery)("demo", bat_runs=6)
        await sync_to_async(record_delivery)("demo", bat_runs=0)

        application = URLRouter(websocket_urlpatterns)
        communicator = WebsocketCommunicator(application, "/ws?matchId=demo&since=1")
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        # Should replay seq 2, 3, 4 in ascending order
        replayed_seqs = []
        for _ in range(3):
            frame = await communicator.receive_json_from()
            self.assertEqual(frame["type"], "ball")
            self.assertIn("scorecard", frame)
            replayed_seqs.append(frame["seq"])

        self.assertEqual(replayed_seqs, [2, 3, 4])

        # Broadcast a live ball (seq=5) and chat message with distinct type
        channel_layer = get_channel_layer()
        await channel_layer.group_send(
            "match_demo",
            {
                "type": "broadcast_event",
                "payload": {"type": "ball", "seq": 5, "replay": False, "ball": {"seq": 5}, "scorecard": {}},
            },
        )
        await channel_layer.group_send(
            "match_demo",
            {
                "type": "broadcast_event",
                "payload": {"type": "chat", "message": {"text": "What a match!"}},
            },
        )
        # Duplicate seq=4 must be ignored by consumer dedup
        await channel_layer.group_send(
            "match_demo",
            {
                "type": "broadcast_event",
                "payload": {"type": "ball", "seq": 4, "replay": False, "ball": {"seq": 4}, "scorecard": {}},
            },
        )

        live_ball = await communicator.receive_json_from()
        self.assertEqual(live_ball["type"], "ball")
        self.assertEqual(live_ball["seq"], 5)

        chat_frame = await communicator.receive_json_from()
        self.assertEqual(chat_frame["type"], "chat")
        self.assertEqual(chat_frame["message"]["text"], "What a match!")

        await communicator.disconnect()
