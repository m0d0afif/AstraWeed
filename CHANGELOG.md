# Changelog

## 0.6.3 - VEG
- GPT-6.3 Astra tool-calling agent with safety feedback, strict schemas, image + audio input
- Reasoning effort escalation (low → high) on alarms and refusals
- Daily 24 h time-lapse review through the Responses API video_read tool
- Token and cost accounting, `astra cost`, `GET /api/usage`
- Autopilot fallback on any model error
- RDWC simulator, safety envelope with hourly ledgers and reflexes
- FastAPI dashboard, OBS overlay, operator API, SQLite journal
