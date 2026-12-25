from collections import defaultdict

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Ball, InningsSummary, Match, Player, Prediction

TEAM_A_SQUAD = [
    ("Rohit Sharma", "batter", False),
    ("Virat Kohli", "batter", False),
    ("Suryakumar Yadav", "batter", False),
    ("Hardik Pandya", "all-rounder", True),
    ("Rishabh Pant", "wk-batter", False),
    ("Ravindra Jadeja", "all-rounder", True),
    ("Axar Patel", "all-rounder", True),
    ("Jasprit Bumrah", "bowler", True),
    ("Arshdeep Singh", "bowler", True),
    ("Kuldeep Yadav", "bowler", True),
    ("Mohammed Siraj", "bowler", True),
]

TEAM_B_SQUAD = [
    ("Travis Head", "batter", False),
    ("David Warner", "batter", False),
    ("Mitchell Marsh", "all-rounder", True),
    ("Glenn Maxwell", "all-rounder", True),
    ("Marcus Stoinis", "all-rounder", True),
    ("Tim David", "batter", False),
    ("Josh Inglis", "wk-batter", False),
    ("Pat Cummins", "bowler", True),
    ("Mitchell Starc", "bowler", True),
    ("Adam Zampa", "bowler", True),
    ("Josh Hazlewood", "bowler", True),
]


def format_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def bucket_for_runs(runs: int) -> str:
    if runs <= 5:
        return Prediction.BUCKET_LOW
    if runs <= 10:
        return Prediction.BUCKET_MID
    return Prediction.BUCKET_HIGH


def score_prediction(predicted_bucket: str, actual_bucket: str) -> tuple[int, str]:
    """
    Exact match: +10 points
    Adjacent match (0-5<->6-10, 6-10<->11+): +3 points
    Opposite (0-5 vs 11+): 0 points
    """
    if predicted_bucket == actual_bucket:
        return 10, Prediction.OUTCOME_EXACT
    adjacent = {
        (Prediction.BUCKET_LOW, Prediction.BUCKET_MID),
        (Prediction.BUCKET_MID, Prediction.BUCKET_LOW),
        (Prediction.BUCKET_MID, Prediction.BUCKET_HIGH),
        (Prediction.BUCKET_HIGH, Prediction.BUCKET_MID),
    }
    if (predicted_bucket, actual_bucket) in adjacent:
        return 3, Prediction.OUTCOME_NEAR
    return 0, Prediction.OUTCOME_MISS


def ensure_demo_match() -> Match:
    """Idempotently creates the always-live demo match and its squads."""
    with transaction.atomic():
        match, created = Match.objects.get_or_create(
            id="demo",
            defaults={
                "title": "India vs Australia — Live T5 Clash",
                "format_label": "T5 Exhibition",
                "venue": "M. Chinnaswamy Stadium, Bengaluru",
                "team_a": "India",
                "team_a_short": "IND",
                "team_b": "Australia",
                "team_b_short": "AUS",
                "total_overs": 5,
                "status": Match.STATUS_LIVE,
                "current_innings": 1,
                "batting_team": "India",
                "bowling_team": "Australia",
                "target": None,
                "last_seq": 0,
                "auto_simulate": True,
            },
        )
        if not match.players.exists():
            for idx, (name, role, is_bowler) in enumerate(TEAM_A_SQUAD):
                Player.objects.get_or_create(
                    match=match,
                    team=match.team_a,
                    name=name,
                    defaults={"role": role, "order_index": idx, "is_bowler": is_bowler},
                )
            for idx, (name, role, is_bowler) in enumerate(TEAM_B_SQUAD):
                Player.objects.get_or_create(
                    match=match,
                    team=match.team_b,
                    name=name,
                    defaults={"role": role, "order_index": idx, "is_bowler": is_bowler},
                )

        if created or not match.striker_id or not match.non_striker_id or not match.current_bowler_id:
            assign_opening_players(match)
            match.save(update_fields=["striker", "non_striker", "current_bowler", "updated_at"])
    return match


def assign_opening_players(match: Match) -> None:
    batters = list(match.players.filter(team=match.batting_team).order_by("order_index"))
    bowlers = list(match.players.filter(team=match.bowling_team, is_bowler=True).order_by("-order_index"))
    if not bowlers:
        bowlers = list(match.players.filter(team=match.bowling_team).order_by("-order_index"))
    if len(batters) >= 2:
        match.striker = batters[0]
        match.non_striker = batters[1]
    if bowlers:
        match.current_bowler = bowlers[0]


def get_next_batter(match: Match, innings: int, current_ids: set[int]) -> Player | None:
    dismissed_ids = set(
        Ball.objects.filter(match=match, innings=innings, is_wicket=True, dismissed_batter__isnull=False)
        .values_list("dismissed_batter_id", flat=True)
    )
    excluded = current_ids | dismissed_ids
    return (
        match.players.filter(team=match.batting_team)
        .exclude(id__in=excluded)
        .order_by("order_index")
        .first()
    )


def get_next_bowler(match: Match, last_bowler_id: int | None) -> Player | None:
    bowlers = list(match.players.filter(team=match.bowling_team, is_bowler=True).order_by("-order_index"))
    if not bowlers:
        bowlers = list(match.players.filter(team=match.bowling_team).order_by("-order_index"))
    if not bowlers:
        return None
    if len(bowlers) == 1:
        return bowlers[0]
    if last_bowler_id is None:
        return bowlers[0]
    for i, b in enumerate(bowlers):
        if b.id == last_bowler_id:
            return bowlers[(i + 1) % len(bowlers)]
    return bowlers[0]


def get_innings_progress(match: Match, innings: int) -> dict:
    """Computes legal balls, current over progress, and which overs are locked."""
    balls = list(Ball.objects.filter(match=match, innings=innings).order_by("seq"))
    legal_balls = sum(1 for b in balls if b.is_legal)
    completed_overs = legal_balls // 6
    balls_in_current_over = legal_balls % 6
    started_overs = {b.over_number for b in balls}
    return {
        "total_deliveries": len(balls),
        "legal_balls": legal_balls,
        "completed_overs": completed_overs,
        "balls_in_current_over": balls_in_current_over,
        "started_overs": started_overs,
        "next_open_over": (completed_overs + 1) if (completed_overs + 1) not in started_overs else (completed_overs + 2),
    }


def is_over_locked(match: Match, innings: int, over: int) -> tuple[bool, str]:
    """
    Returns (locked, reason). An over is locked if:
    - match is completed
    - innings is already past (current_innings > innings)
    - over <= completed_overs
    - any delivery (legal or extra) has already been bowled in (innings, over)
    """
    if match.status == Match.STATUS_COMPLETED:
        return True, "Match has completed; predictions are closed."
    if innings < match.current_innings:
        return True, f"Innings {innings} has already ended."
    if innings == match.current_innings:
        prog = get_innings_progress(match, innings)
        if over <= prog["completed_overs"]:
            return True, f"Over {over} has already completed."
        if over in prog["started_overs"]:
            return True, f"Over {over} has already started and is locked."
    return False, ""


def serialize_ball(ball: Ball) -> dict:
    return {
        "id": ball.id,
        "seq": ball.seq,
        "match_id": ball.match_id,
        "innings": ball.innings,
        "over_number": ball.over_number,
        "legal_ball_in_over": ball.legal_ball_in_over,
        "over_display": ball.over_display,
        "is_legal": ball.is_legal,
        "extra_type": ball.extra_type,
        "bat_runs": ball.bat_runs,
        "extra_runs": ball.extra_runs,
        "total_runs": ball.total_runs,
        "is_wicket": ball.is_wicket,
        "wicket_type": ball.wicket_type,
        "striker": ball.striker.name,
        "non_striker": ball.non_striker.name,
        "bowler": ball.bowler.name,
        "dismissed_batter": ball.dismissed_batter.name if ball.dismissed_batter else None,
        "display_outcome": ball.display_outcome,
        "commentary": ball.commentary,
        "commentary_source": ball.commentary_source,
        "created_at": ball.created_at.isoformat(),
    }


def _compute_innings_stats(match: Match, innings: int, batting_team: str, bowling_team: str) -> dict:
    balls = list(
        Ball.objects.filter(match=match, innings=innings)
        .select_related("striker", "non_striker", "bowler", "dismissed_batter")
        .order_by("seq")
    )

    runs = 0
    wickets = 0
    legal_balls = 0
    wides = 0
    noballs = 0
    fours = 0
    sixes = 0
    dots = 0

    batter_map: dict[int, dict] = {}
    bowler_map: dict[int, dict] = {}
    fall_of_wickets: list[dict] = []

    def _ensure_batter(player: Player) -> dict:
        if player.id not in batter_map:
            batter_map[player.id] = {
                "id": player.id,
                "name": player.name,
                "order_index": player.order_index,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "is_out": False,
                "dismissal": "not out",
            }
        return batter_map[player.id]

    def _ensure_bowler(player: Player) -> dict:
        if player.id not in bowler_map:
            bowler_map[player.id] = {
                "id": player.id,
                "name": player.name,
                "legal_balls": 0,
                "runs": 0,
                "wickets": 0,
                "dots": 0,
                "extras": 0,
            }
        return bowler_map[player.id]

    for b in balls:
        runs += b.total_runs
        if b.is_legal:
            legal_balls += 1
        if b.extra_type == Ball.EXTRA_WIDE:
            wides += b.extra_runs
        elif b.extra_type == Ball.EXTRA_NOBALL:
            noballs += b.extra_runs

        bat = _ensure_batter(b.striker)
        _ensure_batter(b.non_striker)
        bat["runs"] += b.bat_runs
        # Wides don't count as balls faced by the batter
        if b.extra_type != Ball.EXTRA_WIDE:
            bat["balls"] += 1
        if b.bat_runs == 4:
            bat["fours"] += 1
            fours += 1
        elif b.bat_runs == 6:
            bat["sixes"] += 1
            sixes += 1

        if b.is_legal and b.total_runs == 0 and not b.is_wicket:
            dots += 1

        bw = _ensure_bowler(b.bowler)
        bw["runs"] += b.total_runs
        if b.is_legal:
            bw["legal_balls"] += 1
        if b.extra_runs > 0:
            bw["extras"] += b.extra_runs
        if b.is_legal and b.total_runs == 0:
            bw["dots"] += 1

        if b.is_wicket:
            wickets += 1
            if b.wicket_type != "run_out":
                bw["wickets"] += 1
            victim = b.dismissed_batter or b.striker
            v_entry = _ensure_batter(victim)
            v_entry["is_out"] = True
            v_entry["dismissal"] = f"{b.wicket_type.replace('_', ' ')} b {b.bowler.name}"
            fall_of_wickets.append(
                {
                    "wicket": wickets,
                    "score": runs,
                    "over": b.over_display,
                    "player": victim.name,
                }
            )

    # Ensure active crease players appear on live innings
    if innings == match.current_innings:
        if match.striker:
            _ensure_batter(match.striker)
        if match.non_striker:
            _ensure_batter(match.non_striker)
        if match.current_bowler:
            _ensure_bowler(match.current_bowler)

    batters = sorted(batter_map.values(), key=lambda x: x["order_index"])
    for bt in batters:
        bt["strike_rate"] = round((bt["runs"] * 100.0) / bt["balls"], 1) if bt["balls"] > 0 else 0.0
        bt["on_strike"] = bool(innings == match.current_innings and match.striker_id == bt["id"] and not bt["is_out"])
        bt["at_crease"] = bool(
            innings == match.current_innings
            and bt["id"] in (match.striker_id, match.non_striker_id)
            and not bt["is_out"]
        )

    bowlers = list(bowler_map.values())
    for bw in bowlers:
        bw["overs"] = format_overs(bw["legal_balls"])
        bw["economy"] = round((bw["runs"] * 6.0) / bw["legal_balls"], 2) if bw["legal_balls"] > 0 else 0.0
        bw["is_current"] = bool(innings == match.current_innings and match.current_bowler_id == bw["id"])

    run_rate = round((runs * 6.0) / legal_balls, 2) if legal_balls > 0 else 0.0
    overs_display = format_overs(legal_balls)
    recent_balls = [b.display_outcome for b in balls[-6:]]

    top_scorer = max(batters, key=lambda x: (x["runs"], -x["balls"]), default=None)
    if top_scorer and top_scorer["runs"] == 0 and top_scorer["balls"] == 0:
        top_scorer = None

    active_bowlers = [bw for bw in bowlers if bw["legal_balls"] > 0]
    best_bowler = (
        max(active_bowlers, key=lambda x: (x["wickets"], -x["economy"], -x["runs"]), default=None)
        if active_bowlers
        else None
    )
    most_economic_bowler = (
        min(active_bowlers, key=lambda x: (x["economy"], -x["legal_balls"]), default=None)
        if active_bowlers
        else None
    )

    return {
        "innings": innings,
        "batting_team": batting_team,
        "bowling_team": bowling_team,
        "score": runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs_display": overs_display,
        "run_rate": run_rate,
        "extras": wides + noballs,
        "wides": wides,
        "noballs": noballs,
        "fours": fours,
        "sixes": sixes,
        "dots": dots,
        "total_balls_recorded": len(balls),
        "batters": batters,
        "bowlers": bowlers,
        "fall_of_wickets": fall_of_wickets,
        "recent_balls": recent_balls,
        "top_scorer": top_scorer,
        "best_bowler": best_bowler,
        "most_economic_bowler": most_economic_bowler,
    }


def build_scorecard(match: Match) -> dict:
    cur_stats = _compute_innings_stats(
        match,
        match.current_innings,
        match.batting_team,
        match.bowling_team,
    )
    first_innings_summary = None
    if match.current_innings == 2:
        first_innings_summary = _compute_innings_stats(
            match,
            1,
            match.bowling_team,
            match.batting_team,
        )

    total_legal_balls = match.total_overs * 6
    balls_remaining = max(0, total_legal_balls - cur_stats["legal_balls"])
    required_runs = None
    required_run_rate = None
    if match.target is not None:
        required_runs = max(0, match.target - cur_stats["score"])
        required_run_rate = (
            round((required_runs * 6.0) / balls_remaining, 2)
            if balls_remaining > 0 and required_runs > 0
            else 0.0
        )

    prog = get_innings_progress(match, match.current_innings)
    next_open_over = prog["next_open_over"]
    if next_open_over > match.total_overs or match.status == Match.STATUS_COMPLETED:
        next_open_over = None

    team_short = match.team_a_short if match.batting_team == match.team_a else match.team_b_short
    opp_short = match.team_b_short if match.batting_team == match.team_a else match.team_a_short

    summaries = [
        {
            "id": s.id,
            "innings": s.innings,
            "loop_number": s.loop_number,
            "batting_team": s.batting_team,
            "runs": s.runs,
            "wickets": s.wickets,
            "overs_display": s.overs_display,
            "summary_text": s.summary_text,
            "highlights": s.highlights,
            "source": s.source,
            "created_at": s.created_at.isoformat(),
        }
        for s in InningsSummary.objects.filter(match=match).order_by("-created_at")[:4]
    ]

    return {
        "match_id": match.id,
        "title": match.title,
        "format_label": match.format_label,
        "venue": match.venue,
        "team_a": match.team_a,
        "team_a_short": match.team_a_short,
        "team_b": match.team_b,
        "team_b_short": match.team_b_short,
        "batting_team": match.batting_team,
        "batting_team_short": team_short,
        "bowling_team": match.bowling_team,
        "bowling_team_short": opp_short,
        "total_overs": match.total_overs,
        "status": match.status,
        "current_innings": match.current_innings,
        "target": match.target,
        "required_runs": required_runs,
        "required_run_rate": required_run_rate,
        "balls_remaining": balls_remaining,
        "last_seq": match.last_seq,
        "loop_count": match.loop_count,
        "auto_simulate": match.auto_simulate,
        "result_text": match.result_text,
        "next_open_over": next_open_over,
        "completed_overs": prog["completed_overs"],
        "started_overs": sorted(prog["started_overs"]),
        "score": cur_stats["score"],
        "wickets": cur_stats["wickets"],
        "legal_balls": cur_stats["legal_balls"],
        "overs_display": cur_stats["overs_display"],
        "run_rate": cur_stats["run_rate"],
        "extras": cur_stats["extras"],
        "wides": cur_stats["wides"],
        "noballs": cur_stats["noballs"],
        "fours": cur_stats["fours"],
        "sixes": cur_stats["sixes"],
        "dots": cur_stats["dots"],
        "recent_balls": cur_stats["recent_balls"],
        "batters": cur_stats["batters"],
        "bowlers": cur_stats["bowlers"],
        "fall_of_wickets": cur_stats["fall_of_wickets"],
        "top_scorer": cur_stats["top_scorer"],
        "best_bowler": cur_stats["best_bowler"],
        "most_economic_bowler": cur_stats["most_economic_bowler"],
        "first_innings": (
            {
                "batting_team": first_innings_summary["batting_team"],
                "score": first_innings_summary["score"],
                "wickets": first_innings_summary["wickets"],
                "overs_display": first_innings_summary["overs_display"],
                "run_rate": first_innings_summary["run_rate"],
                "batters": first_innings_summary["batters"],
                "bowlers": first_innings_summary["bowlers"],
                "extras": first_innings_summary["extras"],
            }
            if first_innings_summary
            else None
        ),
        "innings_summaries": summaries,
    }


def build_grounded_stats_context(match: Match) -> dict:
    sc = build_scorecard(match)
    return {
        "match_title": sc["title"],
        "venue": sc["venue"],
        "status": sc["status"],
        "innings": sc["current_innings"],
        "batting_team": sc["batting_team"],
        "bowling_team": sc["bowling_team"],
        "score": sc["score"],
        "wickets": sc["wickets"],
        "overs_display": sc["overs_display"],
        "total_overs": sc["total_overs"],
        "run_rate": sc["run_rate"],
        "target": sc["target"],
        "required_run_rate": sc["required_run_rate"],
        "extras": sc["extras"],
        "wides": sc["wides"],
        "noballs": sc["noballs"],
        "fours": sc["fours"],
        "sixes": sc["sixes"],
        "dots": sc["dots"],
        "total_balls_recorded": Ball.objects.filter(match=match, innings=match.current_innings).count(),
        "recent_balls": sc["recent_balls"],
        "top_scorer": sc["top_scorer"],
        "best_bowler": sc["best_bowler"],
        "most_economic_bowler": sc["most_economic_bowler"],
        "batters": sc["batters"],
        "bowlers": sc["bowlers"],
    }


def settle_predictions_for_over(match: Match, innings: int, over_number: int) -> list[dict]:
    """Scores all unsettled predictions for (match, innings, over_number)."""
    actual_runs = (
        Ball.objects.filter(match=match, innings=innings, over_number=over_number)
        .aggregate(total=Sum("total_runs"))
        .get("total")
        or 0
    )
    actual_bucket = bucket_for_runs(actual_runs)
    pending = list(
        Prediction.objects.select_related("user", "user__profile").filter(
            match=match,
            innings=innings,
            over=over_number,
            outcome=Prediction.OUTCOME_PENDING,
        )
    )
    if not pending:
        return []

    now = timezone.now()
    settled_payload = []
    for pred in pending:
        pts, outcome = score_prediction(pred.bucket, actual_bucket)
        pred.actual_runs = actual_runs
        pred.actual_bucket = actual_bucket
        pred.points = pts
        pred.outcome = outcome
        pred.settled_at = now
        pred.save(update_fields=["actual_runs", "actual_bucket", "points", "outcome", "settled_at"])
        settled_payload.append(
            {
                "id": pred.id,
                "user_id": pred.user_id,
                "innings": pred.innings,
                "over": pred.over,
                "bucket": pred.bucket,
                "actual_runs": actual_runs,
                "actual_bucket": actual_bucket,
                "points": pts,
                "outcome": outcome,
            }
        )
    return settled_payload


def build_leaderboard(match: Match) -> list[dict]:
    rows = (
        Prediction.objects.filter(match=match, outcome__in=[Prediction.OUTCOME_EXACT, Prediction.OUTCOME_NEAR, Prediction.OUTCOME_MISS])
        .values("user_id", "user__email", "user__profile__name")
        .annotate(
            points=Sum("points"),
            exact_hits=Count("id", filter=Q(outcome=Prediction.OUTCOME_EXACT)),
            near_hits=Count("id", filter=Q(outcome=Prediction.OUTCOME_NEAR)),
            total_predictions=Count("id"),
        )
        .order_by("-points", "-exact_hits", "-near_hits", "user_id")
    )
    leaderboard = []
    for idx, r in enumerate(rows, start=1):
        leaderboard.append(
            {
                "rank": idx,
                "user_id": r["user_id"],
                "name": r["user__profile__name"] or r["user__email"].split("@")[0],
                "points": r["points"] or 0,
                "exact_hits": r["exact_hits"] or 0,
                "near_hits": r["near_hits"] or 0,
                "total_predictions": r["total_predictions"] or 0,
            }
        )
    return leaderboard


def record_delivery(
    match_id: str,
    bat_runs: int = 0,
    extra_type: str = Ball.EXTRA_NONE,
    extra_runs: int = 0,
    is_wicket: bool = False,
    wicket_type: str = "",
) -> dict:
    """
    Atomically applies a single cricket delivery to the match, updates players,
    settles completed over predictions, transitions innings/match state, and
    returns a dict containing the serialized ball, scorecard, and events to broadcast.
    """
    with transaction.atomic():
        match = Match.objects.select_for_update().get(id=match_id)

        if not match.striker or not match.non_striker or not match.current_bowler:
            assign_opening_players(match)

        # Calculate innings progress prior to this delivery
        innings = match.current_innings
        prev_legal_balls = Ball.objects.filter(match=match, innings=innings, is_legal=True).count()
        over_number = (prev_legal_balls // 6) + 1
        balls_in_over_before = prev_legal_balls % 6

        is_legal = extra_type not in (Ball.EXTRA_WIDE, Ball.EXTRA_NOBALL)
        if extra_type == Ball.EXTRA_WIDE:
            bat_runs = 0
            extra_runs = max(1, extra_runs or 1)
            is_wicket = False
            wicket_type = ""
        elif extra_type == Ball.EXTRA_NOBALL:
            extra_runs = max(1, extra_runs or 1)
            if wicket_type and wicket_type != "run_out":
                is_wicket = False
                wicket_type = ""
        else:
            extra_type = Ball.EXTRA_NONE
            extra_runs = 0

        total_runs = bat_runs + extra_runs
        new_legal_in_over = balls_in_over_before + (1 if is_legal else 0)
        new_total_legal = prev_legal_balls + (1 if is_legal else 0)
        over_display = format_overs(new_total_legal)

        if is_wicket:
            display_outcome = "W"
            if not wicket_type:
                wicket_type = "caught"
        elif extra_type == Ball.EXTRA_WIDE:
            display_outcome = f"Wd+{extra_runs - 1}" if extra_runs > 1 else "Wd"
        elif extra_type == Ball.EXTRA_NOBALL:
            display_outcome = f"Nb+{bat_runs}" if bat_runs > 0 else "Nb"
        else:
            display_outcome = str(bat_runs)

        next_seq = match.last_seq + 1
        striker = match.striker
        non_striker = match.non_striker
        bowler = match.current_bowler
        dismissed_batter = striker if is_wicket else None

        ball = Ball.objects.create(
            match=match,
            seq=next_seq,
            innings=innings,
            over_number=over_number,
            legal_ball_in_over=new_legal_in_over,
            over_display=over_display,
            is_legal=is_legal,
            extra_type=extra_type,
            bat_runs=bat_runs,
            extra_runs=extra_runs,
            total_runs=total_runs,
            is_wicket=is_wicket,
            wicket_type=wicket_type,
            dismissed_batter=dismissed_batter,
            striker=striker,
            non_striker=non_striker,
            bowler=bowler,
            display_outcome=display_outcome,
            commentary="",
            commentary_source="pending",
        )

        match.last_seq = next_seq

        # Rotate strike on odd bat runs (1, 3)
        if bat_runs % 2 == 1:
            match.striker, match.non_striker = match.non_striker, match.striker

        # Bring in new batter on wicket
        innings_wickets = Ball.objects.filter(match=match, innings=innings, is_wicket=True).count()
        if is_wicket and innings_wickets < 10:
            next_batter = get_next_batter(match, innings, {match.striker_id, match.non_striker_id})
            if next_batter:
                match.striker = next_batter

        over_completed = is_legal and new_legal_in_over == 6
        settled_predictions = []
        if over_completed:
            settled_predictions = settle_predictions_for_over(match, innings, over_number)
            # End of over: rotate strike and switch bowler
            match.striker, match.non_striker = match.non_striker, match.striker
            next_bowler = get_next_bowler(match, bowler.id)
            if next_bowler:
                match.current_bowler = next_bowler

        # Check innings / match completion
        innings_runs = (
            Ball.objects.filter(match=match, innings=innings).aggregate(total=Sum("total_runs")).get("total") or 0
        )
        max_legal = match.total_overs * 6
        innings_ended = False
        match_completed = False
        innings_summary_facts = None

        if innings == 1 and (new_total_legal >= max_legal or innings_wickets >= 10):
            innings_ended = True
            # If innings ended mid-over due to all-out, settle that over's predictions too
            if not over_completed:
                settled_predictions = settle_predictions_for_over(match, innings, over_number)
            stats_done = _compute_innings_stats(match, 1, match.batting_team, match.bowling_team)
            innings_summary_facts = {
                "innings": 1,
                "batting_team": stats_done["batting_team"],
                "runs": stats_done["score"],
                "wickets": stats_done["wickets"],
                "overs_display": stats_done["overs_display"],
                "run_rate": stats_done["run_rate"],
                "top_batter": stats_done["top_scorer"],
                "best_bowler": stats_done["best_bowler"],
                "fours": stats_done["fours"],
                "sixes": stats_done["sixes"],
                "dots": stats_done["dots"],
                "extras": stats_done["extras"],
            }
            # Transition to innings 2
            match.target = innings_runs + 1
            match.current_innings = 2
            match.batting_team, match.bowling_team = match.bowling_team, match.batting_team
            match.status = Match.STATUS_LIVE
            assign_opening_players(match)

        elif innings == 2 and (
            (match.target is not None and innings_runs >= match.target)
            or new_total_legal >= max_legal
            or innings_wickets >= 10
        ):
            innings_ended = True
            match_completed = True
            if not over_completed:
                settled_predictions = settle_predictions_for_over(match, innings, over_number)
            stats_done = _compute_innings_stats(match, 2, match.batting_team, match.bowling_team)
            innings_summary_facts = {
                "innings": 2,
                "batting_team": stats_done["batting_team"],
                "runs": stats_done["score"],
                "wickets": stats_done["wickets"],
                "overs_display": stats_done["overs_display"],
                "run_rate": stats_done["run_rate"],
                "top_batter": stats_done["top_scorer"],
                "best_bowler": stats_done["best_bowler"],
                "fours": stats_done["fours"],
                "sixes": stats_done["sixes"],
                "dots": stats_done["dots"],
                "extras": stats_done["extras"],
            }
            match.status = Match.STATUS_COMPLETED
            if match.target is not None and innings_runs >= match.target:
                wkts_left = max(0, 10 - innings_wickets)
                match.result_text = f"{match.batting_team} won by {wkts_left} wickets!"
            elif match.target is not None and innings_runs == match.target - 1:
                match.result_text = "Match tied!"
            else:
                margin = (match.target - 1 - innings_runs) if match.target is not None else 0
                match.result_text = f"{match.bowling_team} won by {margin} runs!"

        match.save()

        return {
            "ball_id": ball.id,
            "ball": serialize_ball(ball),
            "scorecard": build_scorecard(match),
            "over_completed": over_completed,
            "settled_predictions": settled_predictions,
            "leaderboard": build_leaderboard(match) if settled_predictions else None,
            "innings_ended": innings_ended,
            "match_completed": match_completed,
            "innings_summary_facts": innings_summary_facts,
            "loop_number": match.loop_count,
        }


def reset_match_state(match_id: str, clear_predictions: bool = True, clear_chat: bool = False, increment_loop: bool = False) -> Match:
    """Resets match balls and innings state cleanly for a fresh demo loop."""
    with transaction.atomic():
        match = Match.objects.select_for_update().get(id=match_id)
        Ball.objects.filter(match=match).delete()
        if clear_predictions:
            Prediction.objects.filter(match=match).delete()
        if clear_chat:
            match.chat_messages.all().delete()
        if not increment_loop:
            InningsSummary.objects.filter(match=match).delete()
            match.loop_count = 0
        else:
            match.loop_count += 1
        match.status = Match.STATUS_LIVE
        match.current_innings = 1
        match.batting_team = match.team_a
        match.bowling_team = match.team_b
        match.target = None
        match.result_text = ""
        # Keep seq strictly monotonic across resets when looping automatically so
        # connected WS clients with seq replay never miss fresh deliveries.
        if not increment_loop:
            match.last_seq = 0
        assign_opening_players(match)
        match.save()
        return match
