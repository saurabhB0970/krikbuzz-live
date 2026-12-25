from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .ai_service import answer_match_question, moderate_chat_message
from .auth import IsAdminRole, serialize_user
from .engine import (
    build_grounded_stats_context,
    build_leaderboard,
    build_scorecard,
    is_over_locked,
    reset_match_state,
    serialize_ball,
)
from .models import AuthToken, Ball, ChatMessage, Match, Prediction, UserProfile
from .rate_limit import check_chat_rate_limit
from .simulator import broadcast_match_reset, broadcast_to_match, simulate_step


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        if "detail" in response.data and "error" not in response.data:
            response.data["error"] = str(response.data["detail"])
    return response


def _serialize_chat(msg: ChatMessage) -> dict:
    profile = getattr(msg.user, "profile", None)
    return {
        "id": msg.id,
        "match_id": msg.match_id,
        "user_id": msg.user_id,
        "user_name": profile.name if profile else msg.user.email.split("@")[0],
        "user_role": profile.role if profile else UserProfile.ROLE_FAN,
        "text": msg.text,
        "created_at": msg.created_at.isoformat(),
    }


def _serialize_prediction(pred: Prediction) -> dict:
    return {
        "id": pred.id,
        "match_id": pred.match_id,
        "user_id": pred.user_id,
        "innings": pred.innings,
        "over": pred.over,
        "bucket": pred.bucket,
        "actual_runs": pred.actual_runs,
        "actual_bucket": pred.actual_bucket,
        "points": pred.points,
        "outcome": pred.outcome,
        "created_at": pred.created_at.isoformat(),
        "settled_at": pred.settled_at.isoformat() if pred.settled_at else None,
    }


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def health_view(request):
    return Response({"status": "ok"})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def signup_view(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = str(request.data.get("password", ""))
    name = str(request.data.get("name", "")).strip()

    if not email or "@" not in email:
        return Response({"error": "A valid email address is required."}, status=status.HTTP_400_BAD_REQUEST)
    if len(password) < 6:
        return Response({"error": "Password must be at least 6 characters."}, status=status.HTTP_400_BAD_REQUEST)
    if not name:
        name = email.split("@")[0]

    if User.objects.filter(username=email).exists() or User.objects.filter(email=email).exists():
        return Response({"error": "An account with this email already exists."}, status=status.HTTP_409_CONFLICT)

    user = User.objects.create_user(username=email, email=email, password=password)
    # Server enforces default role "fan" on public signup regardless of payload
    UserProfile.objects.create(user=user, name=name[:120], role=UserProfile.ROLE_FAN)
    token = AuthToken.issue_for(user)
    return Response({"token": token, "user": serialize_user(user)}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def login_view(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = str(request.data.get("password", ""))

    if not email or not password:
        return Response({"error": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.select_related("profile").filter(email=email).first()
    if user is None:
        user = User.objects.select_related("profile").filter(username=email).first()

    if user is None or not user.check_password(password) or not user.is_active:
        return Response({"error": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

    token = AuthToken.issue_for(user)
    return Response({"token": token, "user": serialize_user(user)})


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def me_view(request):
    return Response({"user": serialize_user(request.user)})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def logout_view(request):
    raw_token = request.auth
    if raw_token:
        AuthToken.objects.filter(token_hash=AuthToken.hash_token(raw_token)).delete()
    return Response({"status": "ok"})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def matches_list_view(request):
    matches = Match.objects.select_related("striker", "non_striker", "current_bowler").all()
    payload = []
    for match in matches:
        sc = build_scorecard(match)
        payload.append(
            {
                "id": match.id,
                "slug": match.id,
                "title": match.title,
                "format_label": match.format_label,
                "venue": match.venue,
                "team_a": match.team_a,
                "team_a_short": match.team_a_short,
                "team_b": match.team_b,
                "team_b_short": match.team_b_short,
                "status": match.status,
                "current_innings": match.current_innings,
                "batting_team": match.batting_team,
                "bowling_team": match.bowling_team,
                "total_overs": match.total_overs,
                "last_seq": match.last_seq,
                "score": sc["score"],
                "wickets": sc["wickets"],
                "overs_display": sc["overs_display"],
                "run_rate": sc["run_rate"],
                "scorecard": sc,
            }
        )
    return Response(payload)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def match_detail_view(request, match_id: str):
    match = get_object_or_404(
        Match.objects.select_related("striker", "non_striker", "current_bowler"),
        id=match_id,
    )
    return Response(
        {
            "id": match.id,
            "slug": match.id,
            "scorecard": build_scorecard(match),
        }
    )


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def match_balls_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)
    raw_since = request.query_params.get("since", "0")
    try:
        since = max(0, int(raw_since))
    except (TypeError, ValueError):
        return Response({"error": "'since' must be a non-negative integer."}, status=status.HTTP_400_BAD_REQUEST)

    balls = (
        Ball.objects.filter(match=match, seq__gt=since)
        .select_related("striker", "non_striker", "bowler", "dismissed_batter")
        .order_by("seq")
    )
    return Response({"balls": [serialize_ball(b) for b in balls]})


@api_view(["GET", "POST"])
@permission_classes([permissions.AllowAny])
def match_predictions_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)

    if request.method == "GET":
        sc = build_scorecard(match)
        next_over = sc["next_open_over"]
        distribution = {"0-5": 0, "6-10": 0, "11+": 0}
        if next_over:
            counts = (
                Prediction.objects.filter(match=match, innings=match.current_innings, over=next_over)
                .values("bucket")
                .annotate(total=Count("id"))
            )
            for row in counts:
                if row["bucket"] in distribution:
                    distribution[row["bucket"]] = row["total"]

        my_predictions = []
        if request.user and request.user.is_authenticated:
            preds = Prediction.objects.filter(match=match, user=request.user).order_by("-innings", "-over")[:20]
            my_predictions = [_serialize_prediction(p) for p in preds]

        return Response(
            {
                "match_id": match.id,
                "current_innings": match.current_innings,
                "next_open_over": next_over,
                "distribution": distribution,
                "predictions": my_predictions,
            }
        )

    # POST requires authentication
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required to submit predictions."}, status=status.HTTP_401_UNAUTHORIZED)

    bucket = str(request.data.get("bucket", "")).strip()
    if bucket not in (Prediction.BUCKET_LOW, Prediction.BUCKET_MID, Prediction.BUCKET_HIGH):
        return Response(
            {"error": "bucket must be one of '0-5', '6-10', or '11+'."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        innings = int(request.data.get("innings", match.current_innings))
        over = int(request.data.get("over", 0))
    except (TypeError, ValueError):
        return Response({"error": "'innings' and 'over' must be integers."}, status=status.HTTP_400_BAD_REQUEST)

    if innings not in (1, 2):
        return Response({"error": "'innings' must be 1 or 2."}, status=status.HTTP_400_BAD_REQUEST)
    if over < 1 or over > match.total_overs:
        return Response(
            {"error": f"'over' must be between 1 and {match.total_overs}."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    locked, reason = is_over_locked(match, innings, over)
    if locked:
        return Response({"error": reason, "locked": True}, status=status.HTTP_409_CONFLICT)

    try:
        with transaction.atomic():
            pred = Prediction.objects.create(
                match=match,
                user=request.user,
                innings=innings,
                over=over,
                bucket=bucket,
            )
    except IntegrityError:
        return Response(
            {"error": "You have already submitted a prediction for this over."},
            status=status.HTTP_409_CONFLICT,
        )

    counts = (
        Prediction.objects.filter(match=match, innings=innings, over=over)
        .values("bucket")
        .annotate(total=Count("id"))
    )
    distribution = {"0-5": 0, "6-10": 0, "11+": 0}
    for row in counts:
        if row["bucket"] in distribution:
            distribution[row["bucket"]] = row["total"]

    broadcast_to_match(
        match.id,
        {
            "type": "prediction_update",
            "innings": innings,
            "over": over,
            "distribution": distribution,
        },
    )

    return Response(
        {
            "prediction": _serialize_prediction(pred),
            "distribution": distribution,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def match_leaderboard_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)
    leaderboard = build_leaderboard(match)
    return Response({"match_id": match.id, "leaderboard": leaderboard})


@api_view(["GET", "POST"])
@permission_classes([permissions.AllowAny])
def match_chat_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)

    if request.method == "GET":
        msgs = list(
            ChatMessage.objects.filter(match=match)
            .select_related("user", "user__profile")
            .order_by("-created_at")[:50]
        )
        msgs.reverse()
        return Response({"messages": [_serialize_chat(m) for m in msgs]})

    # POST requires auth
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required to send chat messages."}, status=status.HTTP_401_UNAUTHORIZED)

    # 1. Rate limit first (5 messages / 10s sliding window per user/match)
    allowed, retry_after = check_chat_rate_limit(match.id, request.user.id, limit=5, window_seconds=10.0)
    if not allowed:
        resp = Response(
            {
                "error": f"Rate limit exceeded: max 5 messages per 10 seconds. Try again in {retry_after}s.",
                "retry_after": retry_after,
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        resp["Retry-After"] = str(retry_after)
        return resp

    text = str(request.data.get("text", "")).strip()
    if not text:
        return Response({"error": "Message text cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
    if len(text) > 300:
        return Response({"error": "Message must be 300 characters or fewer."}, status=status.HTTP_400_BAD_REQUEST)

    # 2. AI Moderation (LLM + deterministic fallback)
    ok, mod_reason = moderate_chat_message(text)
    if not ok:
        return Response(
            {
                "error": mod_reason,
                "moderated": True,
            },
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    msg = ChatMessage.objects.create(match=match, user=request.user, text=text)
    serialized = _serialize_chat(msg)
    broadcast_to_match(
        match.id,
        {
            "type": "chat",
            "message": serialized,
        },
    )
    return Response({"message": serialized}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def match_ask_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)
    question = str(request.data.get("question", "")).strip()
    stats_context = build_grounded_stats_context(match)
    result = answer_match_question(question, stats_context)
    return Response(
        {
            "answer": result["answer"],
            "grounded": result["grounded"],
        }
    )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated, IsAdminRole])
def match_simulate_view(request, match_id: str):
    match = get_object_or_404(Match, id=match_id)
    action = str(request.data.get("action", "step")).strip().lower()
    outcome = request.data.get("outcome")

    if action == "reset":
        clear_preds = bool(request.data.get("clear_predictions", True))
        clear_chat = bool(request.data.get("clear_chat", False))
        reset_match_state(match.id, clear_predictions=clear_preds, clear_chat=clear_chat, increment_loop=False)
        scorecard = broadcast_match_reset(match.id)
        return Response({"status": "reset", "scorecard": scorecard})

    if action == "auto_toggle":
        enabled = request.data.get("enabled")
        if enabled is None:
            match.auto_simulate = not match.auto_simulate
        else:
            match.auto_simulate = bool(enabled)
        match.save(update_fields=["auto_simulate", "updated_at"])
        scorecard = build_scorecard(match)
        broadcast_to_match(
            match.id,
            {"type": "match_state", "auto_simulate": match.auto_simulate, "scorecard": scorecard},
        )
        return Response({"status": "ok", "auto_simulate": match.auto_simulate, "scorecard": scorecard})

    if action == "over":
        emitted = []
        for _ in range(6):
            match.refresh_from_db()
            if match.status == Match.STATUS_COMPLETED:
                break
            res = simulate_step(match_id=match.id, outcome=outcome)
            emitted.append(res["ball"])
        return Response({"status": "simulated_over", "balls": emitted, "scorecard": res["scorecard"] if emitted else build_scorecard(match)})

    # Default: emit 1 ball step
    if match.status == Match.STATUS_COMPLETED:
        reset_match_state(match.id, clear_predictions=True, clear_chat=False, increment_loop=True)
        broadcast_match_reset(match.id)

    res = simulate_step(match_id=match.id, outcome=outcome)
    return Response(
        {
            "status": "simulated",
            "ball": res["ball"],
            "scorecard": res["scorecard"],
            "settled_predictions": res["settled_predictions"],
        }
    )
