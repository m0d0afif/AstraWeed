# Safety

> The model is a planner, not a controller. Everything that can hurt the plants, the house or a person is decided in code that runs without a network.

## Layers, outermost first

| layer | lives in | fails how |
|---|---|---|
| **Electrical** | RCD/GFCI, fuses, drip loops, relays rated for the load | physically |
| **Reflexes** | `SafetyEnvelope.reflexes()` every tick | closed: lights off, exhaust 100 %, air pump on |
| **Photoperiod** | `scheduler.py` every tick | lights follow the clock even if ASTRA is down |
| **Gate** | `SafetyEnvelope.check()` for every action | refuses and explains; the reason goes back to the model |
| **Hourly ledgers** | `Ledger` in `safety.py` | budgets for nutrients, pH solution, top-off water |
| **Autopilot** | `brain/agent.py::Autopilot` | replaces the model whenever a call raises |
| **Operator** | `/api/pause`, `/api/action` with bearer token | a human can freeze ASTRA. Reflexes keep running |

## Gate rules

* `set_light`: refused during the dark period (operator may override), refused if air ≥ hard max, max one toggle per `min_seconds_between_light_toggles` unless the toggle comes from a reflex or the schedule.
* `dose_nutrients`: refused if reservoir < `min_water_level_pct` or EC ≥ hard max − 0.1. Clamped per call and per hour.
* `adjust_ph`: refused if already within 0.2 of the hard edge in that direction. Hourly budget.
* `top_off`: refused at ≥ 97 %. Hourly budget.
* `set_air_pump(off)`: refused unless the source is `operator`.
* `set_humidifier(on)`: refused at hard RH max.
* Percentages are clamped to 0–100 and the clamp is reported.

## Reflexes

| condition | reaction |
|---|---|
| air ≥ max + 3 °C | lights **off**, exhaust 100 % |
| air ≥ max | exhaust 100 %, lights dimmed to ≤ 50 % |
| RH ≥ max | humidifier off, dehumidifier on, exhaust ≥ 80 % |
| RH ≤ min with dehumidifier on | dehumidifier off |
| reservoir < ½ minimum | circulation pump off (dry-run protection) |
| air pump off | air pump on |

## Threat model, briefly

* **Hallucinated tools / args:** unknown tools are rejected before the gate, and JSON schemas use `additionalProperties: false`.
* **Prompt injection via the camera** (a sign held up to the lens): the image can only influence *which* gated tools get called. It can't widen the gate.
* **Stream chat:** the viewer chat is **not** wired to the model. If you add it, put it in the user message as untrusted data, never in the system prompt.
* **Runaway dosing:** worst case per hour is 30 ml nutrients + 8 ml pH solution, by construction.

## Electrical checklist

- [ ] Whole tent on an RCD/GFCI.
- [ ] Relay board rated for the inrush current of the LED driver, or use a contactor.
- [ ] Drip loops on every cable entering the tent.
- [ ] Pi, relays and PSUs mounted **above** the waterline and outside the tent.
- [ ] Peristaltic pump tubing checked weekly.
