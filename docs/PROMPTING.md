# Prompting GPT ASTRA 6.3

The system prompt lives in [`src/astraweed/brain/prompt.py`](../src/astraweed/brain/prompt.py). Each cycle the user message contains:

```json
{
 "tent":   {"name": "Tent 2", "system": "RDWC · 3 sites + control bucket", "stage": "veg", "week": 1},
 "clock":  {"local": "2026-12-18 19:20", "photoperiod": "day", "minutes_to_switch": 280},
 "now":    {"air_temp_c": 24.6, "humidity_pct": 51.5, "vpd_kpa": 1.23, "ph": 6.07, "ec_ms": 1.31, "...": "..."},
 "targets": {"vpd_kpa": {"min": 0.8, "max": 1.2}, "ph": {"min": 5.7, "max": 6.1}, "...": "..."},
 "trend_last_hour": ["… 12 points …"],
 "your_recent_notes": ["Raised exhaust to 55 %; VPD drifting high."]
}
```

plus a JPEG of the canopy when `astra.vision: true`.

## Guidelines that worked

* **Give it a priority order** ("airflow before chemistry"). Without one, the model doses pH for every 0.05 wobble.
* **Feed its own notes back.** Three previous notes give it continuity without a memory store.
* **Keep temperature low** (`0.2`). Creativity is not wanted near acid pumps.
* **One `log_note` per cycle.** It doubles as the stream overlay text, so the tone is set in the prompt.

## Using a different endpoint

Any server that speaks OpenAI-style `/chat/completions` with `tools` works:

```bash
export ASTRA_BASE_URL=https://your-gateway/v1
export ASTRA_MODEL=gpt-astra-6.3
export ASTRA_API_KEY=...
```
