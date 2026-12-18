"""`astra` command line."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from .config import load_config
from .controller import Controller
from .hal import TentSimulator, build_hardware
from .storage import Journal

BANNER = r"""
   ╔═╗╔═╗╔╦╗╦═╗╔═╗  ╦ ╦╔═╗╔═╗╔╦╗
   ╠═╣╚═╗ ║ ╠╦╝╠═╣  ║║║║╣ ║╣  ║║   driven by OpenAI GPT-6.3 Astra
   ╩ ╩╚═╝ ╩ ╩╚═╩ ╩  ╚╩╝╚═╝╚═╝═╩╝
"""


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(name)-12s %(message)s", datefmt="%H:%M:%S")


def cmd_run(args) -> None:
    import uvicorn

    from .api import create_app

    cfg = load_config(args.config)
    if args.sim:
        cfg.hardware.backend = "sim"
    hw = build_hardware(cfg, time_scale=args.speed)
    ctl = Controller(cfg, hw, Journal(cfg.tent.db_path))
    print(BANNER)
    uvicorn.run(create_app(ctl), host=args.host, port=args.port, log_level="warning")


def cmd_demo(args) -> None:
    """Fast-forward a simulated day in the terminal - no API key, no hardware."""
    cfg = load_config(args.config)
    cfg.astra.think_every_s = 0
    sim = TentSimulator(seed=7)
    ctl = Controller(cfg, sim, Journal(":memory:"))

    async def go():
        print(BANNER)
        for hour in range(args.hours):
            sim.advance(3600)
            t = await ctl.tick()
            d = await ctl.think(force=True)
            print(f"h{hour:02d}  T {t.air_temp_c:5.1f}°C  RH {t.humidity_pct:4.1f}%  VPD {t.vpd:4.2f}  "
                  f"pH {t.ph:4.2f}  EC {t.ec_ms:4.2f}  H2O {t.water_level_pct:5.1f}%  │ {d.summary if d else ''}")

    asyncio.run(go())


def cmd_status(args) -> None:
    import httpx

    r = httpx.get(f"http://{args.host}:{args.port}/api/status", timeout=5)
    json.dump(r.json(), sys.stdout, indent=2, ensure_ascii=False)
    print()


def cmd_check(args) -> None:
    cfg = load_config(args.config)
    print(json.dumps(cfg.model_dump(mode="json"), indent=2, ensure_ascii=False))
    print("\nASTRA key:", "set" if cfg.astra.api_key else f"missing (${cfg.astra.api_key_env}) → autopilot")


def cmd_cost(args) -> None:
    from .brain.cost import CYCLE, REVIEW, estimate

    cfg = load_config(args.config)
    e = estimate(cfg.astra)
    print(f"model            {cfg.astra.model}")
    print(f"routine cycle    every {cfg.astra.think_every_s} s · ~{sum(CYCLE.values()) - CYCLE['output']} in"
          f" / {CYCLE['output']} out tokens · ${e['per_cycle_usd']}")
    print(f"daily review     {'on' if cfg.astra.daily_review else 'off'} · ~{REVIEW['input']} in / "
          f"{REVIEW['output']} out · ${e['review_per_day_usd']}")
    print(f"per day          ${e['per_day_usd']}  ({e['cycles_per_day']} cycles)")
    print(f"per month        ${e['per_month_usd']}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="astra", description="AstraWeed controller")
    p.add_argument("-c", "--config", default=None)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="start controller + dashboard")
    r.add_argument("--sim", action="store_true", help="force simulator backend")
    r.add_argument("--speed", type=float, default=1.0, help="simulator time multiplier")
    r.add_argument("--host", default="0.0.0.0")
    r.add_argument("--port", type=int, default=8420)
    r.set_defaults(fn=cmd_run)

    d = sub.add_parser("demo", help="simulate a grow day in the terminal")
    d.add_argument("--hours", type=int, default=24)
    d.set_defaults(fn=cmd_demo)

    s = sub.add_parser("status", help="query a running controller")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8420)
    s.set_defaults(fn=cmd_status)

    k = sub.add_parser("cost", help="estimate GPT-6.3 Astra spend for the current config")
    k.set_defaults(fn=cmd_cost)

    c = sub.add_parser("check", help="validate and print resolved config")
    c.set_defaults(fn=cmd_check)

    args = p.parse_args(argv)
    _setup_logging(args.verbose)
    args.fn(args)


if __name__ == "__main__":
    main()
