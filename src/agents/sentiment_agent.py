"""Sentiment agent.

Pulls optional news / social sentiment and — if an LLM API key is
configured — asks the model for a short directional opinion. Falls
back to a neutral vote when no external data source is available so
the overall ensemble still works offline.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from ..analysis.signals import SignalVote
from ..config import get_settings
from .base_agent import AgentContext, BaseAgent


class SentimentAgent(BaseAgent):
    name = "sentiment"

    SYSTEM_PROMPT = (
        "You are an expert financial analyst giving a short directional "
        "opinion on a currency pair for a 5-minute binary option.\n"
        "Reply with compact JSON: "
        '{"direction":"CALL|PUT|HOLD","confidence":0.0-1.0,"reason":"..."}.'
    )

    def __init__(self, weight: float = 0.10):
        super().__init__(weight=weight)
        self.settings = get_settings()
        self._client: Any = None
        self._ready: Optional[bool] = None

    # ----------------------- Lazy LLM client -----------------------

    def _get_client(self):
        if self._ready is False:
            return None
        if self._client is not None:
            return self._client
        if not self.settings.openai_api_key:
            self._ready = False
            return None
        try:
            from openai import OpenAI

            kwargs: dict[str, Any] = {"api_key": self.settings.openai_api_key}
            if self.settings.llm_base_url:
                kwargs["base_url"] = self.settings.llm_base_url
            self._client = OpenAI(**kwargs)
            self._ready = True
            return self._client
        except Exception as exc:
            self.log.warning("OpenAI client unavailable: {}", exc)
            self._ready = False
            return None

    # --------------------------- Entry -----------------------------

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        client = self._get_client()
        if client is None:
            # No LLM configured — return neutral but non-blocking vote.
            return self._hold(
                "No LLM API key configured; sentiment agent inactive.",
                confidence=0.2,
            )

        snapshot = self._build_snapshot(ctx)
        try:
            vote = await asyncio.to_thread(self._call_llm, client, snapshot)
            return vote
        except Exception as exc:
            self.log.warning("LLM call failed: {}", exc)
            return self._hold(f"LLM call failed: {exc}", confidence=0.1)

    # --------------------- LLM prompt building ---------------------

    def _build_snapshot(self, ctx: AgentContext) -> str:
        df = ctx.candles
        if df is None or df.empty:
            return json.dumps({"asset": ctx.asset, "timeframe": ctx.timeframe})
        last = df.tail(30)
        payload = {
            "asset": ctx.asset,
            "timeframe": ctx.timeframe,
            "last_close": float(df["close"].iloc[-1]),
            "last_30_closes": [round(x, 5) for x in last["close"].tolist()],
            "regime": ctx.regime,
            "indicators": {
                "rsi": round(float(getattr(ctx.indicator_bundle, "rsi", 50.0)), 2),
                "adx": round(float(getattr(ctx.indicator_bundle, "adx", 0.0)), 2),
                "macd_hist": round(
                    float(getattr(ctx.indicator_bundle, "macd_hist", 0.0)), 6
                ),
                "bb_width": round(
                    float(getattr(ctx.indicator_bundle, "bb_width", 0.0)), 5
                ),
            },
        }
        return json.dumps(payload, default=str)

    def _call_llm(self, client: Any, snapshot: str) -> SignalVote:
        resp = client.chat.completions.create(
            model=self.settings.llm_model,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": snapshot},
            ],
            temperature=0.3,
            max_tokens=200,
        )
        content = (resp.choices[0].message.content or "").strip()
        # Strip common code fences
        if content.startswith("```"):
            content = content.strip("`")
            if content.lower().startswith("json"):
                content = content[4:]
            content = content.strip()
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return self._hold(f"LLM returned non-JSON: {content[:120]}", 0.1)

        direction = str(parsed.get("direction", "HOLD")).upper()
        confidence = float(parsed.get("confidence", 0.3))
        reason = str(parsed.get("reason", ""))[:256]
        return self._vote(direction, confidence, f"LLM: {reason}", details=parsed)
