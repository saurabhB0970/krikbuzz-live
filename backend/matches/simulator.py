import logging
import random
import threading
import time

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import close_old_connections

from .ai_service import generate_ball_commentary, generate_innings_summary
from .engine import build_scorecard, ensure_demo_match, record_delivery, reset_match_state
from .models import Ball, InningsSummary, Match

logger = logging.getLogger(__name__)

# Realistic T20/T5 weighted ball outcomes
_OUTCOME_WEIGHTS = [
    ("0", 24),
    ("1", 29),
    ("2", 11),
    ("3", 2),
    ("4", 14),
    ("6", 8),
    ("W", 5),
    ("Wd", 4),
    ("Nb", 3),
]
_WICKET_TYPES = ["caught", "bowled", "lbw", "caught", "stumped", "run_out"]


def broadcast_to_match(match_id: str, payload: dict) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            f"match_{match_id}",
            {
                "type": "broadcast_event",
                "payload": payload,
            },
        )
    except Exception as exc:
        logger.warning("Channel layer broadcast failed for match %s: %s", match_id, exc)


def _parse_outcome(outcome: str | None) -> dict:
    if not outcome:
        labels = [x[0] for x in _OUTCOME_WEIGHTS]
        weights = [x[1] for x in _OUTCOME_WEIGHTS]
        outcome = random.choices(labels, weights=weights, k=1)[0]

    o = str(outcome).strip()
    if o == "0":
        return {"bat_runs": 0, "extra_type": Ball.EXTRA_NONE, "extra_runs": 0, "is_wicket": False, "wicket_type": ""}
    if o in ("1", "2", "3", "4", "6"):
        return {"bat_runs": int(o), "extra_type": Ball.EXTRA_NONE, "extra_runs": 0, "is_wicket": False, "wicket_type": ""}
    if o.upper() == "W":
        return {
            "bat_runs": 0,
            "extra_type": Ball.EXTRA_NONE,
            "extra_runs": 0,
            "is_wicket": True,
            "wicket_type": random.choice(_WICKET_TYPES),
        }
    if o.lower() in ("wd", "wide"):
        return {"bat_runs": 0, "extra_type": Ball.EXTRA_WIDE, "extra_runs": 1, "is_wicket": False, "wicket_type": ""}
    if o.lower() in ("nb", "noball"):
        bat = random.choices([0, 1, 4], weights=[55, 25, 20], k=1)[0]
        return {"bat_runs": bat, "extra_type": Ball.EXTRA_NOBALL, "extra_runs": 1, "is_wicket": False, "wicket_type": ""}
    # Fallback dot ball
    return {"bat_runs": 0, "extra_type": Ball.EXTRA_NONE, "extra_runs": 0, "is_wicket": False, "wicket_type": ""}


def _dispatch_ball_commentary_async(
    match_id: str, ball_id: int, ball_data: dict, force_sync: bool = False
) -> None:
    def _worker():
        close_old_connections()
        try:
            text, source = generate_ball_commentary(ball_data)
            Ball.objects.filter(id=ball_id).update(commentary=text, commentary_source=source)
            broadcast_to_match(
                match_id,
                {
                    "type": "commentary",
                    "seq": ball_data["seq"],
                    "commentary": text,
                    "source": source,
                },
            )
        except Exception as exc:
            logger.warning("Async commentary failed for ball %s: %s", ball_id, exc)
        finally:
            close_old_connections()

    if not force_sync and getattr(settings, "ASYNC_COMMENTARY", True):
        thread = threading.Thread(target=_worker, daemon=True, name=f"commentary-{ball_id}")
        thread.start()
    else:
        _worker()


def _dispatch_innings_summary(
    match_id: str, facts: dict, loop_number: int, force_sync: bool = False
) -> None:
    def _worker():
        close_old_connections()
        try:
            summary_text, highlights, source = generate_innings_summary(facts)
            summary = InningsSummary.objects.create(
                match_id=match_id,
                innings=facts["innings"],
                loop_number=loop_number,
                batting_team=facts["batting_team"],
                runs=facts["runs"],
                wickets=facts["wickets"],
                overs_display=facts["overs_display"],
                summary_text=summary_text,
                highlights=highlights,
                source=source,
            )
            broadcast_to_match(
                match_id,
                {
                    "type": "innings_summary",
                    "summary": {
                        "id": summary.id,
                        "innings": summary.innings,
                        "loop_number": summary.loop_number,
                        "batting_team": summary.batting_team,
                        "runs": summary.runs,
                        "wickets": summary.wickets,
                        "overs_display": summary.overs_display,
                        "summary_text": summary.summary_text,
                        "highlights": summary.highlights,
                        "source": summary.source,
                        "created_at": summary.created_at.isoformat(),
                    },
                },
            )
        except Exception as exc:
            logger.warning("Innings summary generation failed for match %s: %s", match_id, exc)
        finally:
            close_old_connections()

    if not force_sync and getattr(settings, "ASYNC_COMMENTARY", True):
        threading.Thread(target=_worker, daemon=True, name=f"innings-summary-{match_id}").start()
    else:
        _worker()


def simulate_step(match_id: str = "demo", outcome: str | None = None, sync_ai: bool = False) -> dict:
    """
    Emits one delivery, broadcasts the ball frame IMMEDIATELY (sub-second fanout),
    then dispatches AI commentary & innings summary asynchronously so live updates
    are never blocked.
    """
    spec = _parse_outcome(outcome)
    result = record_delivery(match_id=match_id, **spec)
    ball_data = result["ball"]
    scorecard = result["scorecard"]

    # 1. Immediate non-blocking live ball broadcast
    broadcast_to_match(
        match_id,
        {
            "type": "ball",
            "seq": ball_data["seq"],
            "replay": False,
            "ball": ball_data,
            "scorecard": scorecard,
        },
    )

    # 2. Live prediction settlement & leaderboard broadcast
    if result["settled_predictions"]:
        broadcast_to_match(
            match_id,
            {
                "type": "prediction_update",
                "settled": result["settled_predictions"],
            },
        )
        broadcast_to_match(
            match_id,
            {
                "type": "leaderboard_update",
                "leaderboard": result["leaderboard"],
            },
        )

    # 3. Non-blocking AI commentary dispatch
    _dispatch_ball_commentary_async(match_id, result["ball_id"], ball_data, force_sync=sync_ai)

    # 4. G2: AI innings summary when innings ends
    if result["innings_ended"] and result["innings_summary_facts"]:
        _dispatch_innings_summary(
            match_id, result["innings_summary_facts"], result["loop_number"], force_sync=sync_ai
        )

    return result


def broadcast_match_reset(match_id: str) -> dict:
    match = Match.objects.select_related("striker", "non_striker", "current_bowler").get(id=match_id)
    scorecard = build_scorecard(match)
    broadcast_to_match(
        match_id,
        {
            "type": "match_reset",
            "seq": scorecard["last_seq"],
            "scorecard": scorecard,
        },
    )
    return scorecard


def run_simulator_loop(
    match_id: str = "demo",
    interval_seconds: float = 2.5,
    loop_delay_seconds: float = 4.0,
    stop_event: threading.Event | None = None,
) -> None:
    """Runs forever, emitting >= 1 ball every `interval_seconds` and looping completed matches."""
    ensure_demo_match()
    logger.info("Krikbuzz simulator started for match '%s' (interval=%.1fs)", match_id, interval_seconds)
    while True:
        if stop_event and stop_event.is_set():
            break
        try:
            close_old_connections()
            match = Match.objects.filter(id=match_id).first()
            if not match:
                match = ensure_demo_match()

            if not match.auto_simulate:
                time.sleep(1.0)
                continue

            if match.status == Match.STATUS_COMPLETED:
                time.sleep(loop_delay_seconds)
                reset_match_state(
                    match_id,
                    clear_predictions=True,
                    clear_chat=False,
                    increment_loop=True,
                )
                broadcast_match_reset(match_id)
                continue

            simulate_step(match_id=match_id)
        except Exception as exc:
            logger.exception("Simulator error on match '%s': %s", match_id, exc)
        finally:
            close_old_connections()
        time.sleep(interval_seconds)
