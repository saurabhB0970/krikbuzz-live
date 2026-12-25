import json
import logging
import re

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

# Deterministic moderation patterns (prevents flaky tests and works without API keys)
_MODERATION_PATTERNS = [
    re.compile(r"\b(kill yourself|kys|go die|i will kill|murder you|shoot you)\b", re.I),
    re.compile(r"\b(idiot|moron|stupid|dumbass|asshole|bastard|bitch|fuck(?:ing|er|ed)?|shithead|cunt|dickhead|slut|whore)\b", re.I),
    re.compile(r"\b(nigger|faggot|retard(?:ed)?|chink|kike|spic|paki)\b", re.I),
    re.compile(r"\b(hate (?:all|you|these)|scumbag|trash human|worthless piece)\b", re.I),
]

_UNANSWERABLE_KEYWORDS = [
    "weather",
    "rain",
    "temperature",
    "forecast",
    "humidity",
    "pitch report",
    "wife",
    "girlfriend",
    "salary",
    "net worth",
    "auction price",
    "contract",
    "age of",
    "how old",
    "born",
    "next ball",
    "who will win",
    "will win",
    "prediction",
    "predict who",
    "future",
    "tomorrow",
    "yesterday",
    "world cup 2023",
    "ipl",
    "flight",
    "hotel",
    "umpire name",
    "coach name",
    "commentator",
    "stadium capacity",
    "ticket price",
    "recipe",
    "stock",
    "crypto",
    "president",
    "capital of",
]


def _llm_configured() -> bool:
    provider = getattr(settings, "LLM_PROVIDER", "none")
    if provider == "openai" and getattr(settings, "OPENAI_API_KEY", ""):
        return True
    if provider == "gemini" and getattr(settings, "GEMINI_API_KEY", ""):
        return True
    return False


def _call_llm(system_prompt: str, user_prompt: str, max_tokens: int = 200, temperature: float = 0.2) -> str | None:
    provider = getattr(settings, "LLM_PROVIDER", "none")
    try:
        if provider == "openai" and settings.OPENAI_API_KEY:
            url = f"{settings.OPENAI_BASE_URL}/chat/completions"
            headers = {
                "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": settings.OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()

        if provider == "gemini" and settings.GEMINI_API_KEY:
            model = settings.GEMINI_MODEL
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            params = {"key": settings.GEMINI_API_KEY}
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "maxOutputTokens": max_tokens,
                    "temperature": temperature,
                },
            }
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(url, params=params, json=payload)
                resp.raise_for_status()
                data = resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as exc:
        logger.warning("LLM call failed (%s), using deterministic fallback: %s", provider, exc)
    return None


def moderate_chat_message(text: str) -> tuple[bool, str]:
    """
    Returns (is_allowed, reason_if_blocked).
    Always runs deterministic checks first, then optionally consults LLM for subtle abuse.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "Message cannot be empty."

    for pattern in _MODERATION_PATTERNS:
        if pattern.search(cleaned):
            return False, "Message blocked by moderation: abusive, hateful, or harassing language is not allowed."

    # Simple obfuscation check (e.g. f*ck, sh!t)
    deobfuscated = re.sub(r"[^a-zA-Z\s]", "", cleaned.lower())
    obfuscation_hits = ["fck", "fuk", "sht", "btch", "asshle", "kys"]
    if any(re.search(rf"\b{tok}\b", deobfuscated) for tok in obfuscation_hits):
        return False, "Message blocked by moderation: please keep fan chat respectful."

    if _llm_configured():
        result = _call_llm(
            system_prompt=(
                "You are a strict live-sports chat moderator. Reply ONLY with JSON: "
                '{"allowed": true} or {"allowed": false, "reason": "short reason"}. '
                "Block hate speech, slurs, harassment, threats, or profanity directed at people."
            ),
            user_prompt=cleaned,
            max_tokens=80,
            temperature=0.0,
        )
        if result:
            try:
                match = re.search(r"\{.*\}", result, re.S)
                if match:
                    parsed = json.loads(match.group(0))
                    if not parsed.get("allowed", True):
                        return False, parsed.get("reason") or "Message blocked by AI moderation."
            except Exception:
                pass

    return True, ""


def generate_ball_commentary(ball_data: dict) -> tuple[str, str]:
    """
    Generates a crisp 1-line commentary strictly from that ball's data.
    Returns (commentary_text, source) where source is 'llm' or 'fallback'.
    """
    bowler = ball_data["bowler"]
    striker = ball_data["striker"]
    over_display = ball_data["over_display"]
    outcome = ball_data["display_outcome"]
    bat_runs = ball_data["bat_runs"]
    extra_type = ball_data["extra_type"]
    is_wicket = ball_data["is_wicket"]
    wicket_type = ball_data.get("wicket_type", "")

    if _llm_configured():
        facts = {
            "over": over_display,
            "bowler": bowler,
            "batter": striker,
            "outcome": outcome,
            "bat_runs": bat_runs,
            "extra_type": extra_type,
            "extra_runs": ball_data["extra_runs"],
            "is_wicket": is_wicket,
            "wicket_type": wicket_type,
        }
        llm_text = _call_llm(
            system_prompt=(
                "Write exactly ONE punchy cricket commentary sentence (max 20 words). "
                "Use ONLY the facts provided. Do not invent fielders, speeds, shot zones, or prior balls."
            ),
            user_prompt=json.dumps(facts),
            max_tokens=60,
            temperature=0.35,
        )
        if llm_text:
            one_line = " ".join(llm_text.splitlines()).strip().strip('"')
            if one_line:
                return one_line[:220], "llm"

    # Deterministic, strictly grounded 1-line commentary
    if is_wicket:
        wtype = wicket_type.replace("_", " ") if wicket_type else "out"
        return f"{over_display}: WICKET! {bowler} dismisses {striker} ({wtype}).", "fallback"
    if extra_type == "wide":
        extra_runs = ball_data["extra_runs"]
        return f"{over_display}: Wide called on {bowler}; {extra_runs} extra run(s) added.", "fallback"
    if extra_type == "noball":
        if bat_runs > 0:
            return f"{over_display}: No-ball from {bowler}, and {striker} scores {bat_runs} off the bat ({ball_data['total_runs']} total).", "fallback"
        return f"{over_display}: No-ball from {bowler} to {striker}; 1 extra run conceded.", "fallback"
    if bat_runs == 6:
        return f"{over_display}: SIX! {striker} sends {bowler} over the ropes for 6.", "fallback"
    if bat_runs == 4:
        return f"{over_display}: FOUR! {striker} collects a boundary off {bowler}.", "fallback"
    if bat_runs == 0:
        return f"{over_display}: Dot ball. {bowler} keeps {striker} quiet.", "fallback"
    plural = "run" if bat_runs == 1 else "runs"
    return f"{over_display}: {striker} takes {bat_runs} {plural} off {bowler}.", "fallback"


def generate_innings_summary(summary_facts: dict) -> tuple[str, list[str], str]:
    """
    G2: Generates an AI innings summary with 3 grounded highlights.
    Returns (summary_text, [h1, h2, h3], source).
    """
    team = summary_facts["batting_team"]
    runs = summary_facts["runs"]
    wickets = summary_facts["wickets"]
    overs = summary_facts["overs_display"]
    rr = summary_facts["run_rate"]
    top_batter = summary_facts.get("top_batter")
    best_bowler = summary_facts.get("best_bowler")
    fours = summary_facts.get("fours", 0)
    sixes = summary_facts.get("sixes", 0)
    extras = summary_facts.get("extras", 0)
    dots = summary_facts.get("dots", 0)

    if _llm_configured():
        raw = _call_llm(
            system_prompt=(
                "Summarize a cricket innings using ONLY the JSON stats provided. "
                'Return strict JSON: {"summary": "1-2 sentences", "highlights": ["point 1", "point 2", "point 3"]}. '
                "Do not invent any number or player."
            ),
            user_prompt=json.dumps(summary_facts),
            max_tokens=220,
            temperature=0.2,
        )
        if raw:
            try:
                match = re.search(r"\{.*\}", raw, re.S)
                if match:
                    parsed = json.loads(match.group(0))
                    highlights = [str(h).strip() for h in parsed.get("highlights", []) if str(h).strip()][:3]
                    summary_text = str(parsed.get("summary", "")).strip()
                    if summary_text and len(highlights) == 3:
                        return summary_text, highlights, "llm"
            except Exception:
                pass

    summary_text = (
        f"{team} finished on {runs}/{wickets} in {overs} overs at a run rate of {rr}."
    )
    h1 = (
        f"Top scorer: {top_batter['name']} made {top_batter['runs']} off {top_batter['balls']} balls "
        f"({top_batter['fours']}x4, {top_batter['sixes']}x6)."
        if top_batter
        else f"Total scored: {runs} runs from {overs} overs."
    )
    h2 = (
        f"Pick of the bowlers: {best_bowler['name']} returned {best_bowler['wickets']}/{best_bowler['runs']} "
        f"in {best_bowler['overs']} overs (econ {best_bowler['economy']})."
        if best_bowler
        else f"Wickets fallen: {wickets} wickets in the innings."
    )
    h3 = f"Boundary & dot count: {fours} fours, {sixes} sixes, {dots} dot balls, and {extras} extras."
    return summary_text, [h1, h2, h3], "fallback"


def answer_match_question(question: str, stats_context: dict) -> dict:
    """
    M6(b): Strictly grounded Q&A using ONLY DB-computed stats.
    Refuses unanswerable questions without inventing numbers.
    Returns {"answer": str, "grounded": bool}.
    """
    q = (question or "").strip()
    if not q:
        return {
            "answer": "Please ask a question about the current match stats (score, top scorer, economy, wickets, run rate, dots, or boundaries).",
            "grounded": False,
        }

    q_lower = q.lower()

    # Guardrail 1: refuse clearly out-of-scope / unanswerable / predictive questions
    for kw in _UNANSWERABLE_KEYWORDS:
        if kw in q_lower:
            return {
                "answer": (
                    "I can only answer using live match statistics recorded in the database "
                    "(score, wickets, overs, run rate, top scorer, bowler economy, dots, boundaries, and extras). "
                    "I don't have data to answer that question."
                ),
                "grounded": False,
            }

    total_balls = stats_context.get("total_balls_recorded", 0)
    if total_balls == 0 and any(w in q_lower for w in ["who", "what", "how many", "top", "best", "rate", "score"]):
        return {
            "answer": "No deliveries have been bowled yet in this match, so there are no live stats to report yet.",
            "grounded": True,
        }

    # If LLM is configured, pass ONLY DB-computed stats and enforce strict JSON refusal
    if _llm_configured():
        raw = _call_llm(
            system_prompt=(
                "You are Krikbuzz AI, a strictly grounded cricket match analyst. "
                "Answer ONLY using the exact JSON match stats provided. NEVER invent numbers, "
                "players, weather, pitch details, or future predictions. "
                "If the answer is not directly supported by the JSON, refuse and set grounded=false. "
                'Respond ONLY as JSON: {"answer": "...", "grounded": true/false}.'
            ),
            user_prompt=f"STATS_JSON:\n{json.dumps(stats_context)}\n\nQUESTION: {q}",
            max_tokens=200,
            temperature=0.0,
        )
        if raw:
            try:
                match = re.search(r"\{.*\}", raw, re.S)
                if match:
                    parsed = json.loads(match.group(0))
                    if "answer" in parsed and "grounded" in parsed:
                        return {
                            "answer": str(parsed["answer"]).strip(),
                            "grounded": bool(parsed["grounded"]),
                        }
            except Exception:
                pass

    # Deterministic grounded stats Q&A engine
    batting_team = stats_context["batting_team"]
    score = stats_context["score"]
    wickets = stats_context["wickets"]
    overs = stats_context["overs_display"]
    run_rate = stats_context["run_rate"]
    dots = stats_context["dots"]
    fours = stats_context["fours"]
    sixes = stats_context["sixes"]
    extras = stats_context["extras"]
    top_scorer = stats_context.get("top_scorer")
    best_bowler = stats_context.get("best_bowler")
    most_economic = stats_context.get("most_economic_bowler")
    batters = stats_context.get("batters", [])
    bowlers = stats_context.get("bowlers", [])
    target = stats_context.get("target")

    # Direct player lookup
    for b in batters:
        parts = [p.lower() for p in b["name"].split() if len(p) > 2]
        if b["name"].lower() in q_lower or any(re.search(rf"\b{re.escape(p)}\b", q_lower) for p in parts):
            return {
                "answer": (
                    f"{b['name']} has scored {b['runs']} runs off {b['balls']} balls "
                    f"({b['fours']} fours, {b['sixes']} sixes, SR {b['strike_rate']}) — "
                    f"{'out' if b['is_out'] else 'not out'}."
                ),
                "grounded": True,
            }

    for bw in bowlers:
        parts = [p.lower() for p in bw["name"].split() if len(p) > 2]
        if bw["name"].lower() in q_lower or any(re.search(rf"\b{re.escape(p)}\b", q_lower) for p in parts):
            return {
                "answer": (
                    f"{bw['name']} has bowling figures of {bw['wickets']}/{bw['runs']} "
                    f"in {bw['overs']} overs with an economy rate of {bw['economy']} "
                    f"({bw['dots']} dots, {bw['extras']} extras)."
                ),
                "grounded": True,
            }

    if any(k in q_lower for k in ["top scorer", "highest scorer", "leading scorer", "most runs", "best batter", "best batsman"]):
        if top_scorer:
            return {
                "answer": (
                    f"Top scorer in the current innings is {top_scorer['name']} with {top_scorer['runs']} runs "
                    f"off {top_scorer['balls']} balls ({top_scorer['fours']}x4, {top_scorer['sixes']}x6, SR {top_scorer['strike_rate']})."
                ),
                "grounded": True,
            }
        return {"answer": "No batter has scored runs yet.", "grounded": True}

    if any(k in q_lower for k in ["economy", "economical", "best economy", "lowest economy"]):
        if most_economic:
            return {
                "answer": (
                    f"Most economical bowler is {most_economic['name']} with an economy of {most_economic['economy']} "
                    f"({most_economic['wickets']}/{most_economic['runs']} in {most_economic['overs']} overs)."
                ),
                "grounded": True,
            }
        return {"answer": "No bowler has bowled a legal delivery yet.", "grounded": True}

    if any(k in q_lower for k in ["best bowler", "most wickets", "leading wicket", "top bowler"]):
        if best_bowler:
            return {
                "answer": (
                    f"Best bowler so far is {best_bowler['name']} with {best_bowler['wickets']}/{best_bowler['runs']} "
                    f"in {best_bowler['overs']} overs (economy {best_bowler['economy']})."
                ),
                "grounded": True,
            }
        return {"answer": "No bowling figures recorded yet.", "grounded": True}

    if any(k in q_lower for k in ["dot", "dots", "dot ball"]):
        return {
            "answer": f"There have been {dots} dot ball(s) bowled in the current innings ({batting_team} {score}/{wickets} in {overs} overs).",
            "grounded": True,
        }

    if any(k in q_lower for k in ["six", "sixes", "6s"]):
        return {
            "answer": f"There have been {sixes} six(es) hit in the current innings.",
            "grounded": True,
        }

    if any(k in q_lower for k in ["four", "fours", "4s"]):
        return {
            "answer": f"There have been {fours} four(s) hit in the current innings.",
            "grounded": True,
        }

    if any(k in q_lower for k in ["boundar", "4s and 6s"]):
        total_b = fours + sixes
        return {
            "answer": f"There have been {total_b} boundaries in the current innings: {fours} four(s) and {sixes} six(es).",
            "grounded": True,
        }

    if any(k in q_lower for k in ["extra", "extras", "wide", "wides", "no-ball", "no ball", "noball"]):
        return {
            "answer": (
                f"Extras conceded so far: {extras} total "
                f"({stats_context['wides']} wide(s), {stats_context['noballs']} no-ball(s))."
            ),
            "grounded": True,
        }

    if any(k in q_lower for k in ["run rate", "crr", "rrr", "required rate", "scoring rate"]):
        if target:
            need = max(0, target - score)
            rrr = stats_context.get("required_run_rate", "0.00")
            return {
                "answer": (
                    f"{batting_team}'s current run rate is {run_rate} ({score}/{wickets} in {overs} overs). "
                    f"Target is {target} ({need} needed, required run rate {rrr})."
                ),
                "grounded": True,
            }
        return {
            "answer": f"{batting_team}'s current run rate is {run_rate} ({score}/{wickets} in {overs} overs).",
            "grounded": True,
        }

    if any(k in q_lower for k in ["target", "chase", "need to win", "runs needed"]):
        if target:
            need = max(0, target - score)
            return {
                "answer": f"The target is {target}. {batting_team} are {score}/{wickets} ({overs}) and need {need} more run(s).",
                "grounded": True,
            }
        return {
            "answer": "This is the first innings, so no target has been set yet.",
            "grounded": True,
        }

    if any(k in q_lower for k in ["wicket", "wickets", "out"]):
        return {
            "answer": f"{wickets} wicket(s) have fallen so far in the current innings ({batting_team} {score}/{wickets} in {overs} overs).",
            "grounded": True,
        }

    if any(k in q_lower for k in ["score", "summary", "status", "how is", "match update", "recent", "last ball"]):
        extra_msg = f" Target: {target}." if target else ""
        return {
            "answer": (
                f"{batting_team} are {score}/{wickets} in {overs} overs (CRR {run_rate}). "
                f"Boundaries: {fours}x4, {sixes}x6. Dots: {dots}. Extras: {extras}.{extra_msg}"
            ),
            "grounded": True,
        }

    # Unknown / unanswerable question — refuse safely without inventing facts
    return {
        "answer": (
            "I don't have enough match data in the database to answer that reliably. "
            "Try asking about the score, top scorer, bowler economy, wickets, run rate, dots, boundaries, or extras."
        ),
        "grounded": False,
    }
