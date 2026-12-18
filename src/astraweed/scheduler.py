"""Photoperiod clock. Owned by code, not by the model, so a bad answer can never flip day and night."""
from __future__ import annotations

from datetime import datetime, timedelta


def lights_should_be_on(now: datetime, on_hour: int, photoperiod_h: float) -> bool:
    start = now.replace(hour=on_hour, minute=0, second=0, microsecond=0)
    if now < start:
        start -= timedelta(days=1)
    return now - start < timedelta(hours=photoperiod_h)


def minutes_to_switch(now: datetime, on_hour: int, photoperiod_h: float) -> int:
    start = now.replace(hour=on_hour, minute=0, second=0, microsecond=0)
    if now < start:
        start -= timedelta(days=1)
    off = start + timedelta(hours=photoperiod_h)
    nxt = off if now < off else start + timedelta(days=1)
    return int((nxt - now).total_seconds() // 60)
