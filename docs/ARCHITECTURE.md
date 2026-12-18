# Architecture

```mermaid
flowchart LR
  subgraph Edge["ASTRA edge node · Raspberry Pi"]
    HAL[hal/ · sim or pi] -->|Telemetry| CTL[controller.py]
    CTL -->|reflexes + photoperiod| GATE[safety.py · SafetyEnvelope]
    CTL -->|every 600 s| BRAIN[brain/agent.py]
    BRAIN -->|tool calls| GATE
    GATE -->|verdict| BRAIN
    GATE -->|allowed| HAL
    CTL --> J[(storage.py · SQLite)]
    CTL --> API[api.py · FastAPI + WS]
  end
  BRAIN <-->|chat/completions: tools + image + audio| LLM[[OpenAI GPT-6.3 Astra]]
  CTL -->|daily: timelapse via Files + Responses video_read| LLM
  API --> DASH[dashboard]
  API --> OBS[OBS overlay]
  OP((operator)) -->|bearer token| API
```

## Design decisions

* **One process, one event loop.** Sensors are slow (seconds) and the model is slower (tens of seconds). asyncio is enough. Blocking pump pulses run in `asyncio.to_thread`.
* **The tool list is the API contract.** Adding a capability means adding a tool, a gate rule, a dispatcher case and a test. Never a free-form command.
* **Refusals are feedback.** The gate's verdict is returned to the model as the tool result, so the model can choose a different lever in the same cycle.
* **Everything is journaled.** Each action stores requested args, applied args and verdict notes. That makes the journal a ready dataset of `state → action → outcome`.
* **The simulator is a first-class backend.** Tests and the demo run against `TentSimulator`, so CI never needs hardware.

## Adding a sensor

1. Add a field to `Telemetry` (`models.py`).
2. Read it in `hal/pi.py` and model it in `hal/sim.py`.
3. If it has a hard range, add it to `Limits` and `SafetyEnvelope.alarms()`.
4. It shows up in ASTRA's context automatically through `Telemetry.to_dict()`.
