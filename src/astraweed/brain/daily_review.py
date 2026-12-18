"""Daily time-lapse review with GPT-6.3 Astra's `video_read` tool.

Once a day the controller stitches the canopy snapshots of the last 24 h into an MP4,
uploads it with the Files API and asks GPT-6.3 Astra to watch it through the server-side
`video_read` tool (Responses API). The model inspects the parts of the clip it needs:
leaf posture across the photoperiod, droop at night, colour drift, stretch between days.

The review produces findings and recommendations only. It calls no actuator tools;
its text is fed into the next routine cycles as context, where any change still passes
the safety layer.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..config import Config
from ..models import Usage
from .cost import usage_from_chat

log = logging.getLogger("astra.review")

REVIEW_PROMPT = """\
This is a 24 h time-lapse of the canopy in {tent} ({system}), {strain}, {stage} week {week}.
Lights were on {on_h} h and off {off_h} h. The day's grow journal is below.

Watch the clip with video_read and report, in this order:
1. Leaf posture over the day: praying, flat, drooping, clawing - and at what time it changed.
2. Colour: any yellowing, spotting, tip burn, pale new growth. Which site.
3. Growth: visible extension since the start of the clip, stretch between nodes.
4. Anything abnormal in the frame: standing water, light leaks, pests, fallen leaves, foil gaps.
5. One to three concrete recommendations for tomorrow's routine cycles, each tied to a target
   in the stage profile. Do not exceed the hard limits listed in the journal header.

Grow journal (last 24 h):
{journal}
"""


@dataclass
class Review:
    ts: float
    text: str
    clip: str
    usage: Usage


def build_timelapse(snapshot_dir: str, out_path: str, since_ts: float, fps: int = 12) -> str | None:
    """Stitch JPEG snapshots taken after `since_ts` into an MP4. Returns the path or None."""
    import cv2  # optional dependency: pip install "astraweed[camera]"

    frames = sorted(p for p in Path(snapshot_dir).glob("*.jpg") if p.stem.isdigit() and int(p.stem) >= since_ts)
    if len(frames) < 4:
        return None
    first = cv2.imread(str(frames[0]))
    h, w = first.shape[:2]
    vw = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for p in frames:
        img = cv2.imread(str(p))
        if img is not None:
            vw.write(cv2.resize(img, (w, h)))
    vw.release()
    return out_path


def _output_text(body: dict) -> str:
    parts = []
    for item in body.get("output", []):
        if item.get("type") == "message":
            parts += [c.get("text", "") for c in item.get("content", []) if c.get("type") == "output_text"]
    return "\n".join(p for p in parts if p).strip()


class DailyReviewer:
    def __init__(self, cfg: Config, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.client = client or httpx.AsyncClient(timeout=600)

    def _auth(self) -> dict:
        return {"Authorization": f"Bearer {self.cfg.astra.api_key or ''}"}

    async def upload(self, path: str) -> str:
        base = self.cfg.astra.base_url.rstrip("/")
        with open(path, "rb") as fh:
            r = await self.client.post(f"{base}/files", headers=self._auth(),
                                       data={"purpose": "user_data"},
                                       files={"file": (Path(path).name, fh, "video/mp4")})
        r.raise_for_status()
        return r.json()["id"]

    async def review(self, clip_path: str, journal: str) -> Review:
        cfg, a = self.cfg, self.cfg.astra
        tg = cfg.targets()
        file_id = await self.upload(clip_path)
        prompt = REVIEW_PROMPT.format(tent=cfg.tent.name, system=cfg.tent.system, strain=cfg.tent.strain,
                                      stage=cfg.tent.stage.value, week=cfg.tent.week,
                                      on_h=tg.photoperiod_h, off_h=24 - tg.photoperiod_h, journal=journal)
        r = await self.client.post(
            f"{a.base_url.rstrip('/')}/responses", headers=self._auth(),
            json={
                "model": a.model,
                "reasoning": {"effort": a.daily_review_effort},
                "tools": [{"type": "video_read", "execution": "server"}],
                "input": [{"role": "user", "content": [
                    {"type": "input_video_reference", "execution": "server", "file_id": file_id},
                    {"type": "input_text", "text": prompt},
                ]}],
            },
        )
        r.raise_for_status()
        body = r.json()
        return Review(time.time(), _output_text(body), clip_path, usage_from_chat(body.get("usage"), a))
