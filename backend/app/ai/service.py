import json
import logging
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider, get_default_provider
from app.models.entities import Ball, Innings, Match
from app.services.scoring_service import build_match_detail, format_overs

logger = logging.getLogger("krikbuzz.ai.service")

# Deterministic safety filter runs before LLM moderation so abusive text is caught
# instantly even if the external LLM is down or slow.
_ABUSIVE_PATTERNS = [
    re.compile(r"\b(idiot|moron|loser|stupid|trash|pathetic|shut\s*up|scum)\b", re.IGNORECASE),
    re.compile(r"\b(fuck\w*|shit\w*|bitch\w*|asshole\w*|bastard\w*|dick\w*|cunt\w*)\b", re.IGNORECASE),
    re.compile(r"\b(kill\s+yourself|kys|i\s+will\s+kill|die\s+you|hate\s+all)\b", re.IGNORECASE),
    re.compile(r"\b(fraud|cheater|fixed\s+match|scammer)\b", re.IGNORECASE),
]


@dataclass
class ModerationResult:
    allowed: bool
    reason: str | None = None
    provider: str = "rules"


@dataclass
class CommentaryResult:
    text: str
    provider: str


@dataclass
class AskResult:
    answer: str
    grounded: bool
    provider: str
    facts_used: list[str]


@dataclass
class SummaryResult:
    highlights: list[str]
    best_batting: str
    best_bowling: str
    turning_points: str
    provider: str


def _deterministic_commentary(ball_data: dict) -> str:
    over = ball_data["over"]
    ball = ball_data["ball"]
    bowler = ball_data["bowler"]
    striker = ball_data["striker"]
    bat_runs = ball_data["bat_runs"]
    total_runs = ball_data["total_runs"]
    extra_type = ball_data.get("extra_type")
    is_wicket = ball_data.get("is_wicket", False)
    wicket_type = ball_data.get("wicket_type") or "out"
    dismissed = ball_data.get("dismissed_player") or striker

    prefix = f"{over - 1}.{ball} {bowler} to {striker}:"
    if is_wicket:
        return f"{prefix} WICKET! {dismissed} is {wicket_type}. Big breakthrough for the bowling side."
    if extra_type == "wide":
        return f"{prefix} Wide ball, {total_runs} extra run{'s' if total_runs != 1 else ''} added to the total."
    if extra_type == "noball":
        return f"{prefix} No-ball! {total_runs} run{'s' if total_runs != 1 else ''} conceded and a free delivery follows."
    if extra_type in ("bye", "legbye"):
        label = "Leg bye" if extra_type == "legbye" else "Bye"
        return f"{prefix} {label}, {total_runs} run{'s' if total_runs != 1 else ''} taken."
    if bat_runs == 6:
        return f"{prefix} SIX! Launched over the rope for a maximum."
    if bat_runs == 4:
        return f"{prefix} FOUR! Crisp stroke racing away to the boundary."
    if bat_runs == 0:
        return f"{prefix} Dot ball, tidy delivery with no run scored."
    if bat_runs == 1:
        return f"{prefix} Single taken, strike rotated."
    if bat_runs == 2:
        return f"{prefix} Good running between the wickets for two runs."
    return f"{prefix} {bat_runs} runs added off the bat."


class AIService:
    def __init__(self, provider: LLMProvider | None = None):
        self.provider = provider or get_default_provider()

    async def generate_commentary(self, ball_data: dict) -> CommentaryResult:
        system_prompt = (
            "You are a concise cricket commentator. Write exactly ONE short sentence (max 22 words) "
            "describing ONLY the delivery facts provided. Do NOT invent player stats, match totals, "
            "weather, crowd reactions not implied, or extra events."
        )
        user_prompt = f"Delivery JSON:\n{json.dumps(ball_data, ensure_ascii=True)}"
        try:
            text = await self.provider.generate(system_prompt, user_prompt, temperature=0.3)
            cleaned = " ".join(text.splitlines()).strip()
            if len(cleaned) > 220:
                cleaned = cleaned[:217].rsplit(" ", 1)[0] + "..."
            return CommentaryResult(text=cleaned, provider=self.provider.name)
        except Exception as exc:
            logger.debug("Commentary fallback used (%s)", exc)
            return CommentaryResult(text=_deterministic_commentary(ball_data), provider="fallback")

    async def moderate_chat(self, text: str) -> ModerationResult:
        # 1. Fast deterministic check
        for pattern in _ABUSIVE_PATTERNS:
            if pattern.search(text):
                return ModerationResult(
                    allowed=False,
                    reason="Message contains abusive or inappropriate language",
                    provider="rules",
                )

        # 2. Optional LLM check when Gemini is configured
        if self.provider.name != "fallback":
            system_prompt = (
                "You are a cricket fan chat moderator. Reply ONLY with JSON: "
                '{"allowed": true} or {"allowed": false, "reason": "short reason"}. '
                "Block hate speech, harassment, slurs, threats, or severe profanity. "
                "Allow normal sports banter and cricket excitement."
            )
            try:
                raw = await self.provider.generate(system_prompt, f"Message: {text}", temperature=0.0)
                match = re.search(r"\{.*\}", raw, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    if data.get("allowed") is False:
                        return ModerationResult(
                            allowed=False,
                            reason=str(data.get("reason") or "Message rejected by moderation"),
                            provider=self.provider.name,
                        )
                    return ModerationResult(allowed=True, provider=self.provider.name)
            except Exception as exc:
                logger.warning("LLM moderation unavailable, allowing after rule check: %s", exc)

        return ModerationResult(allowed=True, provider="rules")

    def build_match_facts(self, db: Session, match_id: str) -> dict | None:
        match = db.query(Match).filter(Match.id == match_id).first()
        if not match:
            return None
        detail = build_match_detail(db, match)
        state = detail.current_state

        # Top scorer across current innings (and overall)
        all_batters = []
        all_bowlers = []
        for inn in detail.all_innings_states:
            for b in inn.batters:
                all_batters.append({"innings": inn.innings_number, **b.model_dump()})
            for bw in inn.bowlers:
                all_bowlers.append({"innings": inn.innings_number, **bw.model_dump()})

        top_scorer = max(all_batters, key=lambda x: (x["runs"], -x["balls"]), default=None)
        top_bowler = max(all_bowlers, key=lambda x: (x["wickets"], -x["runs_conceded"]), default=None)

        latest_wicket_ball = (
            db.query(Ball)
            .filter(Ball.match_id == match_id, Ball.is_wicket.is_(True))
            .order_by(Ball.seq.desc())
            .first()
        )
        latest_wicket = None
        if latest_wicket_ball:
            latest_wicket = {
                "innings": latest_wicket_ball.innings,
                "over": latest_wicket_ball.over_number,
                "ball": latest_wicket_ball.ball_number,
                "dismissed_player": latest_wicket_ball.dismissed_player or latest_wicket_ball.striker,
                "bowler": latest_wicket_ball.bowler,
                "wicket_type": latest_wicket_ball.wicket_type,
            }

        last_completed_over = None
        if state.over_summaries:
            last_completed_over = state.over_summaries[-1].model_dump()

        return {
            "match_id": match.id,
            "title": match.title,
            "status": match.status,
            "current_innings": match.current_innings,
            "batting_team": state.batting_team,
            "bowling_team": state.bowling_team,
            "runs": state.runs,
            "wickets": state.wickets,
            "overs": state.overs,
            "legal_balls": state.legal_balls,
            "extras": state.extras,
            "run_rate": state.run_rate,
            "target": state.target,
            "required_runs": state.required_runs,
            "required_run_rate": state.required_run_rate,
            "total_balls_recorded": match.last_seq,
            "current_batters": [b.model_dump() for b in state.current_batters],
            "current_bowler": state.current_bowler.model_dump() if state.current_bowler else None,
            "top_scorer": top_scorer,
            "top_bowler": top_bowler,
            "latest_wicket": latest_wicket,
            "last_over": last_completed_over,
        }

    def _deterministic_answer(self, question: str, facts: dict) -> AskResult:
        q = question.lower().strip()
        used: list[str] = []

        if facts["total_balls_recorded"] == 0:
            return AskResult(
                answer="No deliveries have been recorded yet, so the available match data cannot answer that question.",
                grounded=True,
                provider="grounded-engine",
                facts_used=["total_balls_recorded=0"],
            )

        if any(k in q for k in ("top scorer", "highest scorer", "most runs", "leading scorer", "best batter")):
            ts = facts["top_scorer"]
            if not ts:
                return AskResult(
                    answer="The available match data does not have batting statistics yet.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=[],
                )
            used.append(f"top_scorer={ts['name']} {ts['runs']}({ts['balls']})")
            return AskResult(
                answer=(
                    f"{ts['name']} is the top scorer with {ts['runs']} runs off {ts['balls']} balls "
                    f"(SR {ts['strike_rate']}, {ts['fours']} fours, {ts['sixes']} sixes)."
                ),
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if any(k in q for k in ("latest wicket", "last wicket", "who took the wicket", "who got out")):
            lw = facts["latest_wicket"]
            if not lw:
                return AskResult(
                    answer="No wickets have fallen yet in the recorded match data.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=["wickets=0"],
                )
            used.append(f"latest_wicket={lw['dismissed_player']} by {lw['bowler']}")
            return AskResult(
                answer=(
                    f"The latest wicket was {lw['dismissed_player']} ({lw['wicket_type']}), "
                    f"taken by {lw['bowler']} in innings {lw['innings']} "
                    f"(over {lw['over'] - 1}.{lw['ball']})."
                ),
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if any(k in q for k in ("top bowler", "most wickets", "best bowler", "leading wicket")):
            tb = facts["top_bowler"]
            if not tb:
                return AskResult(
                    answer="The available match data does not have bowling statistics yet.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=[],
                )
            used.append(f"top_bowler={tb['name']} {tb['wickets']}/{tb['runs_conceded']}")
            return AskResult(
                answer=(
                    f"{tb['name']} leads the bowling figures with {tb['wickets']} wicket"
                    f"{'s' if tb['wickets'] != 1 else ''} for {tb['runs_conceded']} runs in "
                    f"{tb['overs']} overs (economy {tb['economy']})."
                ),
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if "run rate" in q or "crr" in q or "rrr" in q:
            used.append(f"run_rate={facts['run_rate']}")
            msg = f"The current run rate is {facts['run_rate']} ({facts['runs']}/{facts['wickets']} in {facts['overs']} overs)."
            if facts.get("required_run_rate") is not None:
                msg += f" Required run rate is {facts['required_run_rate']}."
                used.append(f"required_run_rate={facts['required_run_rate']}")
            return AskResult(answer=msg, grounded=True, provider="grounded-engine", facts_used=used)

        if "last over" in q or "previous over" in q or "runs in the last" in q:
            lo = facts["last_over"]
            if not lo:
                return AskResult(
                    answer="The available match data does not contain a recorded over yet.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=[],
                )
            used.append(f"last_over={lo['over']} runs={lo['runs']} wkts={lo['wickets']}")
            return AskResult(
                answer=(
                    f"Over {lo['over']} produced {lo['runs']} run{'s' if lo['runs'] != 1 else ''} "
                    f"and {lo['wickets']} wicket{'s' if lo['wickets'] != 1 else ''} "
                    f"({', '.join(lo['balls'])})."
                ),
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if any(k in q for k in ("how many wickets", "wickets have fallen", "wickets lost")):
            used.append(f"wickets={facts['wickets']}")
            return AskResult(
                answer=f"{facts['batting_team']} have lost {facts['wickets']} wicket{'s' if facts['wickets'] != 1 else ''} in innings {facts['current_innings']}.",
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if any(k in q for k in ("how many runs", "current score", "score", "what is the total", "extras")):
            used.append(f"score={facts['runs']}/{facts['wickets']} overs={facts['overs']}")
            extra_note = f" (including {facts['extras']} extras)" if "extra" in q else ""
            return AskResult(
                answer=(
                    f"{facts['batting_team']} are on {facts['runs']}/{facts['wickets']} "
                    f"after {facts['overs']} overs{extra_note} at a run rate of {facts['run_rate']}."
                ),
                grounded=True,
                provider="grounded-engine",
                facts_used=used,
            )

        if any(k in q for k in ("who is batting", "current batters", "at the crease", "striker")):
            cb = facts["current_batters"]
            if not cb:
                return AskResult(
                    answer="No active batters are recorded right now.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=[],
                )
            parts = [f"{b['name']} {b['runs']}*({b['balls']})" for b in cb]
            return AskResult(
                answer=f"Currently batting: {' and '.join(parts)}.",
                grounded=True,
                provider="grounded-engine",
                facts_used=parts,
            )

        if any(k in q for k in ("who is bowling", "current bowler")):
            bw = facts["current_bowler"]
            if not bw:
                return AskResult(
                    answer="No current bowler is recorded yet.",
                    grounded=True,
                    provider="grounded-engine",
                    facts_used=[],
                )
            return AskResult(
                answer=f"{bw['name']} is bowling ({bw['wickets']}/{bw['runs_conceded']} in {bw['overs']} overs).",
                grounded=True,
                provider="grounded-engine",
                facts_used=[f"current_bowler={bw['name']}"],
            )

        # Out-of-scope / ungrounded questions (e.g., weather, crowd, future guaranteed winner)
        if any(k in q for k in ("weather", "rain", "humidity", "pitch report", "attendance", "crowd", "contract", "salary", "who will win")):
            return AskResult(
                answer="The available match data cannot answer that question because it is not recorded in the live match database.",
                grounded=True,
                provider="grounded-engine",
                facts_used=[],
            )

        # Concise grounded fallback summary
        used.append(f"score={facts['runs']}/{facts['wickets']} overs={facts['overs']}")
        return AskResult(
            answer=(
                f"Based on the current match data, {facts['batting_team']} are {facts['runs']}/{facts['wickets']} "
                f"in {facts['overs']} overs (RR {facts['run_rate']}). "
                "I cannot answer details outside the recorded database statistics."
            ),
            grounded=True,
            provider="grounded-engine",
            facts_used=used,
        )

    async def ask_the_match(self, db: Session, match_id: str, question: str) -> AskResult:
        facts = self.build_match_facts(db, match_id)
        if not facts:
            return AskResult(
                answer="Match not found in the database.",
                grounded=True,
                provider="grounded-engine",
                facts_used=[],
            )

        if self.provider.name == "fallback":
            return self._deterministic_answer(question, facts)

        system_prompt = (
            "You are Krikbuzz Live's AI match assistant. Answer concisely in 1-3 sentences using ONLY "
            "the verified match facts JSON provided below. NEVER invent numbers, player names, stats, or events. "
            "Do NOT do speculative math. If the JSON does not contain the answer, explicitly say that the "
            "available match data cannot answer the question."
        )
        user_prompt = f"Verified match data:\n{json.dumps(facts, ensure_ascii=True)}\n\nQuestion: {question}"
        try:
            answer = await self.provider.generate(system_prompt, user_prompt, temperature=0.1)
            return AskResult(
                answer=answer,
                grounded=True,
                provider=self.provider.name,
                facts_used=[f"score={facts['runs']}/{facts['wickets']}", f"overs={facts['overs']}"],
            )
        except Exception as exc:
            logger.warning("Gemini ask failed, using grounded engine: %s", exc)
            return self._deterministic_answer(question, facts)

    async def generate_innings_summary(self, db: Session, match_id: str, innings_number: int) -> SummaryResult | None:
        match = db.query(Match).filter(Match.id == match_id).first()
        if not match:
            return None
        detail = build_match_detail(db, match)
        state = next((s for s in detail.all_innings_states if s.innings_number == innings_number), None)
        if not state:
            return None

        top_bat = max(state.batters, key=lambda b: (b.runs, -b.balls), default=None)
        top_bwl = max(state.bowlers, key=lambda bw: (bw.wickets, -bw.runs_conceded), default=None)
        big_over = max(state.over_summaries, key=lambda o: o.runs, default=None)

        best_batting = (
            f"{top_bat.name}: {top_bat.runs} ({top_bat.balls}b, {top_bat.fours}x4, {top_bat.sixes}x6, SR {top_bat.strike_rate})"
            if top_bat
            else "No batting data recorded."
        )
        best_bowling = (
            f"{top_bwl.name}: {top_bwl.wickets}/{top_bwl.runs_conceded} in {top_bwl.overs} overs (Econ {top_bwl.economy})"
            if top_bwl
            else "No bowling data recorded."
        )
        highlights = [
            f"{state.batting_team} finished on {state.runs}/{state.wickets} in {state.overs} overs (RR {state.run_rate}).",
            f"Extras conceded: {state.extras}.",
            (
                f"Highest-scoring over was over {big_over.over} with {big_over.runs} runs."
                if big_over
                else "No completed overs recorded."
            ),
        ]
        turning_points = (
            f"Over {big_over.over} ({big_over.runs} runs, {big_over.wickets} wicket(s)) shaped the momentum."
            if big_over
            else "No turning points recorded."
        )

        if self.provider.name != "fallback":
            system_prompt = (
                "Summarize a cricket innings strictly from the provided verified JSON. "
                'Return JSON with keys: "highlights" (array of 3 strings), "best_batting" (string), '
                '"best_bowling" (string), "turning_points" (string). Do not invent any statistics.'
            )
            try:
                raw = await self.provider.generate(
                    system_prompt,
                    json.dumps(
                        {
                            "batting_team": state.batting_team,
                            "runs": state.runs,
                            "wickets": state.wickets,
                            "overs": state.overs,
                            "extras": state.extras,
                            "best_batting": best_batting,
                            "best_bowling": best_bowling,
                            "big_over": big_over.model_dump() if big_over else None,
                        },
                        ensure_ascii=True,
                    ),
                    temperature=0.2,
                )
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    hl = parsed.get("highlights")
                    if isinstance(hl, list) and len(hl) >= 3:
                        return SummaryResult(
                            highlights=[str(x) for x in hl[:3]],
                            best_batting=str(parsed.get("best_batting") or best_batting),
                            best_bowling=str(parsed.get("best_bowling") or best_bowling),
                            turning_points=str(parsed.get("turning_points") or turning_points),
                            provider=self.provider.name,
                        )
            except Exception as exc:
                logger.warning("Innings summary LLM failed, using fallback: %s", exc)

        return SummaryResult(
            highlights=highlights,
            best_batting=best_batting,
            best_bowling=best_bowling,
            turning_points=turning_points,
            provider="fallback",
        )
