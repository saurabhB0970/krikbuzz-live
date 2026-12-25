# Krikbuzz Live — Architecture & Scaling Design

## 1. High-Level System Architecture

```text
+-------------------------------------------------------------------+
|                   Mobile-First React + Vite PWA                   |
|  Scoreboard | Feed | Predict | Board | Chat | Ask AI | Admin      |
|  (Service Worker Shell + Web Speech API + Notification API)       |
+---------------+-----------------------------------+---------------+
                | HTTPS REST (Bearer Token)         | WSS (/ws?matchId=demo&since=N)
                v                                   v
+-------------------------------------------------------------------+
|                     Render / Docker Container                     |
|                     Daphne ASGI Server (Python)                   |
|  +-----------------------------+  +----------------------------+  |
|  |  Django + DRF API Views     |  | Django Channels Consumer   |  |
|  |  - /api/auth/* (PBKDF2)     |  | - Race-free replay buffer  |  |
|  |  - /api/matches/*           |  | - Ascending seq fan-out    |  |
|  |  - /api/matches/:id/ask     |  | - Keepalive ping/pong      |  |
|  |  - /api/matches/:id/chat    |  +-------------+--------------+  |
|  |  - /api/matches/:id/sim...  |                |                 |
|  +--------------+--------------+                |                 |
|                 |                               |                 |
|  +--------------+--------------+                |                 |
|  |  Background Ball Simulator  |----------------+                 |
|  |  - Atomic record_delivery() |     broadcast_to_match()         |
|  |  - Async AI commentary thd  |                                  |
|  +--------------+--------------+                                  |
+-----------------|-------------------------------|-----------------+
                  |                               |
        +---------+---------+           +---------+---------+
        |   PostgreSQL 16   |           |      Redis 7      |
        | (SQLite WAL dev)  |           | (InMemory fallback|
        | - Users & Tokens  |           |  when unset)      |
        | - Match / Players |           | - Channel layer   |
        | - Balls (uniq seq)|           | - Chat sliding-   |
        | - Predictions     |           |   window limiter  |
        | - Chat & Summaries|           +-------------------+
        +-------------------+
                  |
        +---------+---------+
        | Optional LLM API  |
        | (OpenAI / Gemini) |
        | + Deterministic   |
        |   Fallback Engine |
        +-------------------+
```

---

## 2. Data Model (ER Summary)

```text
auth_user 1---1 UserProfile (name, role: fan|admin)
auth_user 1---* AuthToken (token_hash SHA-256)
auth_user 1---* Prediction (unique: match, user, innings, over)
auth_user 1---* ChatMessage (match, user, text)

Match (id=slug PK, total_overs, current_innings, batting_team,
       bowling_team, target, last_seq, striker_id, non_striker_id,
       current_bowler_id, status, auto_simulate, loop_count)
   |
   +---* Player (unique: match, team, name)
   +---* Ball (unique: match, seq; index: match, innings, over_number)
   |          is_legal, extra_type, bat_runs, extra_runs, total_runs,
   |          is_wicket, wicket_type, commentary, commentary_source
   +---* Prediction (bucket: 0-5|6-10|11+, actual_runs, points, outcome)
   +---* ChatMessage
   +---* InningsSummary (summary_text, highlights[3], source, loop_number)
```

**Single Source of Truth:** Scorecard stats (runs, wickets, legal balls, overs, CRR, batter/bowler tallies, extras, dots, boundaries) are derived directly from persisted `Ball` rows rather than duplicated mutable counters. This eliminates state drift between the scoreboard and ball-by-ball feed.

---

## 3. Reconnect & Sequence Replay Design

Every delivery receives a strictly increasing integer `seq` inside `transaction.atomic()` with `Match.objects.select_for_update()`. A database `UniqueConstraint(fields=["match", "seq"])` prevents duplicates even under concurrent writers.

**Race-Free Consumer Connect Protocol (`matches/consumers.py`):**

1. Client connects to `/ws?matchId=demo&since=<last_seen_seq>`.
2. Server calls `group_add("match_demo")` **first**, while setting `self._replaying = True` and collecting any concurrent live events in `self._buffer`.
3. Server queries DB for `Ball.objects.filter(match=match, seq__gt=since).order_by("seq")` and streams them in ascending order, advancing `self._last_sent_seq`.
4. Server flushes `self._buffer`, dropping any `"ball"` frame where `frame.seq <= self._last_sent_seq`.
5. Subsequent live events stream directly with zero gaps and zero duplicates.

On the client (`frontend/src/ws.ts`), reconnects use capped exponential backoff and always pass the latest `lastSeqRef.current` as `since=`.

---

## 4. Redis Pub/Sub Scaling (G1)

- When `REDIS_URL` is configured, Channels uses `channels_redis.core.RedisChannelLayer`.
- Multiple Daphne containers can sit behind a load balancer while a **single** simulator worker (`RUN_SIMULATOR=true`) publishes each ball frame once to Redis, fanning out to every connected WebSocket node.
- Chat rate limiting (`matches/rate_limit.py`) also switches automatically to Redis sorted sets (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD`), keeping the `5 msg / 10s` sliding window consistent across replicas.
- When `REDIS_URL` is absent (local dev / free single-container fallback), the app degrades cleanly to `InMemoryChannelLayer` + a thread-safe in-memory `deque` limiter.

---

## 5. Grounded AI Guardrails & Non-Blocking Design

- **Non-blocking commentary:** `simulate_step()` emits the `ball` WebSocket frame immediately, then dispatches `generate_ball_commentary()` on a daemon thread so LLM latency (200ms–3s) never delays live score delivery. Once ready, a separate `{"type": "commentary", "seq": ..., "commentary": ...}` patch updates the feed item in place.
- **Strict grounding (`Ask the Match`):** Exact stats (top scorer, economy, dots, fours, sixes, extras, run rate, target) are computed from Postgres first. Unanswerable questions (weather, pitch, salary, future outcomes, outside trivia) are rejected with `grounded: false` before or inside the prompt guardrail — no hallucinated numbers.
- **Deterministic moderation fallback:** Chat moderation runs fast regex + deobfuscation checks before optionally consulting the LLM, guaranteeing consistent HTTP `422 {"moderated": true}` enforcement even with zero external API keys.

---

## 6. Key Trade-Offs

| Choice | Upside | Trade-off |
| --- | --- | --- |
| Derived scorecard from `Ball` rows | Zero drift between feed & scoreboard; trivial match reset | Higher CPU at very long innings (e.g., 5-day Test); ideal for T5/T20 (30–120 balls/innings) |
| Daemon-thread async commentary | Zero extra Celery/broker infra on free tier | In-flight threads are lost if container restarts mid-request (DB ball row still intact) |
| SHA-256 hashed DB `AuthToken` | Revocable, simple Bearer auth with zero JWT secret rotation headaches | 1 DB lookup per authenticated request (mitigated easily with Redis caching at scale) |
| Deterministic fallback for all AI | 100% reliable tests & offline/keyless live demos | Fallback phrasing is concise/templated rather than conversational LLM prose |

---

## 7. What Breaks First at 100k Concurrent Fans?

1. **WebSocket connection fan-out & Daphne memory**: A single Python Daphne process handles a few thousand idle WebSockets comfortably before memory/event-loop pressure hits. **Fix**: Run a fleet of stateless WS gateways (or Go/Rust WS edge / managed Pub/Sub like Ably/Pusher) fed from Redis Streams / Kafka.
2. **Database read amplification on `GET /api/matches/:id` and `build_scorecard()`**: Every new fan loading the page or connecting triggers a `Ball` aggregation query. **Fix**: Cache the serialized scorecard JSON per `(match_id, last_seq)` in Redis with a short TTL or write-through invalidation on each delivery.
3. **Auth token DB lookups & chat write bursts**: 100k fans firing chat messages or refreshing `POST /api/matches/:id/predictions` on the last second before an over starts would saturate Postgres connections. **Fix**: Put PgBouncer in front of Postgres, move hot Bearer tokens + rate limits into Redis Cluster, and decouple prediction settlement & chat persistence onto an async queue (Celery/RQ/Kafka).
4. **LLM API rate limits & cost**: Unbounded `Ask the Match` calls from 100k fans will instantly trip provider RPM quotas. **Fix**: Cache common Q&A intents per `(match_id, last_seq)` and enforce per-IP/user quotas with deterministic grounded answers served at the edge.
