import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .engine import build_scorecard, serialize_ball
from .models import Ball, Match


class MatchConsumer(AsyncJsonWebsocketConsumer):
    """
    WebSocket at /ws?matchId=<id>&since=<seq>
    Replays all missed balls where seq > since in ascending order BEFORE
    streaming live updates, using a connect-time buffer to avoid race conditions
    or duplicate seq frames.
    """

    async def connect(self):
        qs = parse_qs(self.scope.get("query_string", b"").decode("utf-8"))
        match_id = (qs.get("matchId") or qs.get("match_id") or ["demo"])[0].strip()
        raw_since = (qs.get("since") or ["0"])[0]
        try:
            since = max(0, int(raw_since))
        except (TypeError, ValueError):
            since = 0

        exists = await self._match_exists(match_id)
        if not exists:
            await self.close(code=4004)
            return

        self.match_id = match_id
        self.group_name = f"match_{match_id}"
        self._replaying = True
        self._buffer: list[dict] = []
        self._last_sent_seq = since

        # 1. Join group BEFORE querying DB so no ball emitted mid-query is lost
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # 2. Replay missed balls in ascending seq order
        missed_balls, scorecard = await self._load_replay_data(match_id, since)
        for ball_data in missed_balls:
            seq = ball_data["seq"]
            await self.send_json(
                {
                    "type": "ball",
                    "seq": seq,
                    "replay": True,
                    "ball": ball_data,
                    "scorecard": scorecard,
                }
            )
            if seq > self._last_sent_seq:
                self._last_sent_seq = seq

        # Send a sync snapshot if no missed balls were sent (helps fresh UI load fast)
        if not missed_balls:
            await self.send_json(
                {
                    "type": "snapshot",
                    "seq": scorecard["last_seq"],
                    "scorecard": scorecard,
                }
            )

        # 3. Flush buffered live events, deduping balls already sent during replay
        buffered = self._buffer
        self._buffer = []
        self._replaying = False
        for payload in buffered:
            if payload.get("type") == "ball" and payload.get("seq", 0) <= self._last_sent_seq:
                continue
            if payload.get("type") == "ball":
                self._last_sent_seq = payload["seq"]
            await self.send_json(payload)

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        msg_type = content.get("type")
        if msg_type == "ping":
            await self.send_json({"type": "pong"})

    async def broadcast_event(self, event):
        payload = event.get("payload", {})
        if self._replaying:
            self._buffer.append(payload)
            return
        if payload.get("type") == "ball":
            seq = payload.get("seq", 0)
            if seq <= self._last_sent_seq:
                return
            self._last_sent_seq = seq
        await self.send_json(payload)

    @database_sync_to_async
    def _match_exists(self, match_id: str) -> bool:
        return Match.objects.filter(id=match_id).exists()

    @database_sync_to_async
    def _load_replay_data(self, match_id: str, since: int) -> tuple[list[dict], dict]:
        match = Match.objects.select_related("striker", "non_striker", "current_bowler").get(id=match_id)
        balls = list(
            Ball.objects.filter(match=match, seq__gt=since)
            .select_related("striker", "non_striker", "bowler", "dismissed_batter")
            .order_by("seq")
        )
        return [serialize_ball(b) for b in balls], build_scorecard(match)
