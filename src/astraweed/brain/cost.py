"""Token accounting and a back-of-the-envelope monthly budget for GPT-6.3 Astra."""
from __future__ import annotations

from ..config import AstraSettings
from ..models import Usage


def usage_from_chat(u: dict | None, a: AstraSettings) -> Usage:
    """Convert a Chat Completions / Responses `usage` object into Usage with a USD price."""
    if not u:
        return Usage()
    inp = u.get("prompt_tokens", u.get("input_tokens", 0)) or 0
    out = u.get("completion_tokens", u.get("output_tokens", 0)) or 0
    det_in = u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}
    det_out = u.get("completion_tokens_details") or u.get("output_tokens_details") or {}
    cached = det_in.get("cached_tokens", 0) or 0
    reasoning = det_out.get("reasoning_tokens", 0) or 0
    cost = ((inp - cached) * a.price_input + cached * a.price_cached_input + out * a.price_output) / 1e6
    return Usage(inp, cached, out, reasoning, round(cost, 6))


# Typical token footprint of one routine cycle (measured shape, rounded):
CYCLE = {
    "prefix_cached": 1_800,   # system prompt + 10 tool schemas, identical every cycle -> prompt cache
    "state": 1_200,           # telemetry JSON, 1 h trend, last notes
    "photo": 400,             # one 768x432 canopy JPEG
    "audio": 120,             # 5 s microphone clip
    "output": 800,            # tool calls + journal note + low-effort reasoning
}
REVIEW = {"input": 45_000, "output": 6_000}  # 24 h time-lapse via video_read + day journal, high effort


def estimate(a: AstraSettings) -> dict:
    c = CYCLE
    fresh = c["state"] + (c["photo"] if a.vision else 0) + (c["audio"] if a.audio else 0)
    per_cycle = (fresh * a.price_input + c["prefix_cached"] * a.price_cached_input
                 + c["output"] * a.price_output) / 1e6
    cycles_day = 86_400 / a.think_every_s
    review_day = (REVIEW["input"] * a.price_input + REVIEW["output"] * a.price_output) / 1e6 if a.daily_review else 0
    day = per_cycle * cycles_day + review_day
    return {"per_cycle_usd": round(per_cycle, 4), "cycles_per_day": round(cycles_day),
            "review_per_day_usd": round(review_day, 3), "per_day_usd": round(day, 2),
            "per_month_usd": round(day * 30, 1)}
