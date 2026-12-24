"""
OPTIONAL Live Gemini Integration Test.

This script calls the live Gemini API, requires a valid GEMINI_API_KEY supplied
via the execution environment, and consumes API quota. It is intentionally
excluded from automated CI/pytest runs.

Usage:
    GEMINI_API_KEY="<your-key>" GEMINI_MODEL="gemini-3-flash-preview" \
        python scratch/test_gemini_live.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.ai.provider import GeminiProvider  # noqa: E402
from app.ai.service import AIService  # noqa: E402


async def test_live_gemini() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("SKIP: GEMINI_API_KEY is not set in the environment. No live API calls were made.")
        return

    model = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview").strip()
    timeout = float(os.environ.get("AI_TIMEOUT_SECONDS", "15.0"))

    provider = GeminiProvider(api_key=api_key, model=model, timeout=timeout)
    svc = AIService(provider=provider)
    print("MODEL:", model)

    # 1. Live Ball Commentary
    commentary = await svc.generate_commentary({
        "over": 3,
        "ball": 4,
        "bowler": "J. Bumrah",
        "striker": "V. Kohli",
        "bat_runs": 4,
        "total_runs": 4,
        "extra_type": None,
        "is_wicket": False,
    })
    print("COMMENTARY_PROVIDER:", commentary.provider)
    print("COMMENTARY_TEXT:", commentary.text)

    # 2. Clean Chat Moderation
    clean_mod = await svc.moderate_chat("What a gorgeous cover drive!")
    print("MOD_CLEAN:", f"allowed={clean_mod.allowed}", f"provider={clean_mod.provider}")

    # 3. Abusive Chat Moderation
    abusive_mod = await svc.moderate_chat("You are such an idiot")
    print(
        "MOD_ABUSIVE:",
        f"allowed={abusive_mod.allowed}",
        f"provider={abusive_mod.provider}",
        f"reason={abusive_mod.reason}",
    )

    # 4. Ask the Match grounded generation check
    facts = {"batting_team": "Mumbai Strikers", "runs": 87, "wickets": 2, "overs": "9.3"}
    ask_answer = await provider.generate(
        "Answer in 1 concise sentence using ONLY the provided JSON.",
        f"Facts: {json.dumps(facts)}\nQuestion: What is the score?",
        temperature=0.1,
    )
    print("ASK_LIVE_TEXT:", ask_answer)

    # 5. Invalid-model fallback check
    bad_provider = GeminiProvider(api_key=api_key, model="gemini-nonexistent-model", timeout=5.0)
    bad_svc = AIService(provider=bad_provider)
    fallback_commentary = await bad_svc.generate_commentary({
        "over": 3,
        "ball": 5,
        "bowler": "J. Bumrah",
        "striker": "V. Kohli",
        "bat_runs": 6,
        "total_runs": 6,
        "extra_type": None,
        "is_wicket": False,
    })
    print("INVALID_MODEL_FALLBACK_PROVIDER:", fallback_commentary.provider)
    print("INVALID_MODEL_FALLBACK_TEXT:", fallback_commentary.text)


if __name__ == "__main__":
    asyncio.run(test_live_gemini())
