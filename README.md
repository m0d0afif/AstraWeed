<!--
  AstraWeed · README
  Visual assets: hero, blueprint, core and animations generated in Higgsfield (GPT Image 2.6);
  diagrams in assets/svg are hand-written animated SVG; photos in assets/photos are the real tent.
-->

<p align="center">
  <img src="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj/hf_20261218_161402_c0c95711-2f60-4e74-90f2-e0aadf36da56.png" alt="AstraWeed — autonomous grow intelligence" width="100%">
</p>

<p align="center">
  <img src="assets/svg/logo.svg" width="54" alt=""><br>
  <b>A grow tent with no gardener. Just a model, a Raspberry Pi and a very strict set of rules.</b><br>
  <sub>RDWC · 3 sites · driven by <code>GPT ASTRA 6.3</code> · live on stream</sub>
</p>

<p align="center">
  <a href="#-boot-it"><img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0d1a15?style=flat-square&labelColor=07100d&color=b6ff3b"></a>
  <a href=".github/workflows/ci.yml"><img alt="tests" src="https://img.shields.io/badge/tests-16%20passing-0d1a15?style=flat-square&labelColor=07100d&color=2ee6c5"></a>
  <img alt="model" src="https://img.shields.io/badge/brain-GPT%20ASTRA%206.3-0d1a15?style=flat-square&labelColor=07100d&color=b6ff3b">
  <img alt="hardware" src="https://img.shields.io/badge/runs%20on-Raspberry%20Pi%205-0d1a15?style=flat-square&labelColor=07100d&color=2ee6c5">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-0d1a15?style=flat-square&labelColor=07100d&color=6f8f80"></a>
  <a href="README.ru.md"><img alt="ru" src="https://img.shields.io/badge/читать-по--русски-0d1a15?style=flat-square&labelColor=07100d&color=ffb23b"></a>
</p>

```text
┌─ GROW LOG ─────────────────────────────────────────────────────────────────────┐
│ tent     Tent 2 · RDWC · 3 sites + control bucket · 60 L                        │
│ strain   Donutz Triploid          stage  VEG · week 1        light  18/6        │
│ brain    gpt-astra-6.3            cycle  every 300 s         reflex every 5 s   │
│ humans   0 decisions / day        status ● LIVE                                 │
└────────────────────────────────────────────────────────────────────────────────┘
```

---

## ░ 00 · What you are looking at

<table>
<tr>
<td width="58%"><img src="assets/photos/tent2-rdwc.jpg" alt="Tent 2: three RDWC sites and the control bucket"></td>
<td>

**This is Tent 2.** Three square DWC sites with clay pebbles. A black control bucket at the back. White PVC ties them into one recirculating loop.

Nobody adjusts anything by hand. Every five minutes **ASTRA** gets a snapshot: numbers, a short trend and a photo of the canopy. It then *calls tools*: dim the light, raise the exhaust, dose 1.2 ml of pH-down.

Each call goes through a safety envelope written in plain Python. If ASTRA asks for something stupid, the envelope says no and **tells it why**. The refusal comes back as the tool result, and ASTRA re-plans.

</td>
</tr>
</table>

<p align="center">
  <img src="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj/hf_20261218_161404_9069e26c-31f1-4380-8bd3-81c8b6d2f209.gif" width="32%" alt="seedling loop">
  <img src="assets/photos/veg-week1-closeup.jpg" width="32%" alt="veg week 1 close-up">
  <img src="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj/hf_20261218_161403_e050307e-b293-45ec-8e5f-63eb50499711.gif" width="32%" alt="telemetry HUD loop">
</p>
<p align="center"><sub>left & right: Higgsfield loops · centre: the real canopy, veg week 1</sub></p>

---

## ░ 01 · The loop

<p align="center"><img src="assets/svg/loop.svg" width="100%" alt="SENSE → REFLEX → THINK → GATE → ACT → JOURNAL → BROADCAST"></p>

The design has two speeds on purpose:

| | runs | needs network | can the model touch it |
|---|---|---|---|
| **Reflex path** | every 5 s | no | **no.** Hard-coded reactions to heat, humidity, pump dry-run and air-pump loss |
| **Photoperiod** | every 5 s | no | **no.** Day and night come from the clock, never from a prompt |
| **Thinking path** | every 300 s | yes | yes, via 10 tools and always through the gate |
| **Fallback autopilot** | when the model fails | no | it *is* the model's stand-in: a deterministic band controller |

If the API goes down at 3 a.m., the tent doesn't notice. The autopilot takes the next cycle and the reflexes never stopped.

<details>
<summary><b>One thinking cycle, step by step</b></summary>

```mermaid
sequenceDiagram
    autonumber
    participant S as Sensors
    participant C as Controller
    participant A as GPT ASTRA 6.3
    participant G as Safety gate
    participant H as Relays / pumps
    participant J as Journal + WS

    S->>C: telemetry (T, RH, VPD, pH, EC, level, DO)
    C->>C: reflexes + photoperiod
    C->>A: system prompt + state JSON + canopy photo
    loop up to 8 tool calls
        A->>G: adjust_ph(down, 3.0 ml)
        G-->>G: clamp to hourly budget → 2.0 ml
        G->>H: dose ph_down 2.0 ml
        G-->>A: {ok: true, applied: 2.0, notes: ["trimmed"]}
        A->>G: set_air_pump(off)
        G-->>A: {ok: false, notes: ["DO is non-negotiable"]}
    end
    A->>C: log_note("pH 6.24 → dosing down 2 ml, rechecking next cycle")
    C->>J: decision + every verdict
    J-->>J: dashboard / OBS overlay update
```
</details>

---

## ░ 02 · Meet ASTRA

<img src="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj/hf_20261218_161404_bde4bae5-0388-455e-ae22-957a7ca20ddc.png" align="right" width="44%" alt="ASTRA core concept">

`GPT ASTRA 6.3` connects over any **OpenAI-compatible** `/chat/completions` endpoint with tool calling and vision. Point `ASTRA_BASE_URL` at it and you're done.

Its whole job description fits on one screen ([`brain/prompt.py`](src/astraweed/brain/prompt.py)):

> airflow before chemistry · pH moves ≤ 0.2 per cycle · A and B in equal ml · ignore noise under 3 % · VPD is the compass · one journal note per cycle, calm and a little dry

Its **entire reach into the physical world** is the ten tools below. Nothing else, no shell, no free-form GPIO:

<br clear="right">

| tool | what it moves | gate rules |
|---|---|---|
| `set_light(on, intensity_pct)` | LED driver, relay + 0-10 V dim | refused at night · refused above hard heat · toggle rate-limit 10 min |
| `set_fan(speed_pct)` | clip fan | clamped 0-100 |
| `set_exhaust(speed_pct)` | inline EC fan | clamped 0-100 |
| `set_humidifier(on)` | humidifier relay | refused at hard RH max |
| `set_dehumidifier(on)` | dehumidifier relay | — |
| `dose_nutrients(part, ml)` | peristaltic A / B | ≤ 10 ml per call · ≤ 30 ml per hour · refused if reservoir low or EC near max |
| `adjust_ph(direction, ml)` | peristaltic pH− / pH+ | ≤ 8 ml per hour · refused if already at the edge |
| `top_off(liters)` | RO solenoid | ≤ 6 L per hour · refused when full |
| `set_air_pump(on)` | air pump | **model cannot switch it off** |
| `log_note(text)` | journal + stream overlay | 280 chars |

---

## ░ 03 · The walls

Two kinds of numbers live in config, and they are not the same thing:

```text
             hard min                 target band (soft)                hard max
  pH   5.2 ───────┤··················[ 5.7 ███████ 6.1 ]·················├─────── 6.8
  EC   0.2 ───────┤··············[ 1.0 ███████████ 1.6 ]·················├─────── 2.6
  °C    15 ───────┤················[ 23 ██████████ 27 ]··················├─────── 32
       └ walls: enforced by SafetyEnvelope, alarms, reflexes ┘   └ ASTRA steers here ┘
```

* **Target bands** ([`config/grow_profiles.yaml`](config/grow_profiles.yaml)) are what ASTRA aims for, per stage.
* **Limits** ([`config/astraweed.yaml`](config/astraweed.yaml) → `limits:`) are walls. Neither ASTRA nor the autopilot can cross them. Only the operator can, with a token.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> seedling
    seedling --> veg: roots in reservoir
    veg --> flower: switch to 12/12
    flower --> flush: trichomes check
    flush --> dry: harvest
    dry --> [*]
    note right of veg: 18/6 · VPD 0.8–1.2 · EC 1.0–1.6
    note right of flower: 12/12 · VPD 1.2–1.5 · EC 1.4–2.0
```

<p align="center"><img src="assets/svg/photoperiod.svg" width="340" alt="photoperiod dial"></p>

Full rule list and threat model: [`docs/SAFETY.md`](docs/SAFETY.md).

---

## ░ 04 · The plumbing

<p align="center"><img src="assets/svg/rdwc.svg" width="100%" alt="RDWC water and data flow"></p>

<details>
<summary><b>Bill of materials, exploded</b></summary>
<br>
<p align="center"><img src="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj/hf_20261218_161403_6fed6740-cc44-496d-a4b1-ee8c9e0f725d.png" width="100%" alt="exploded DWC bucket"></p>

| part | role | bus |
|---|---|---|
| Raspberry Pi 5 (4 GB) | ASTRA edge node | — |
| SHT31 | air temperature / RH | I²C `0x44` |
| SCD41 *(optional)* | CO₂ | I²C `0x62` |
| DS18B20, waterproof | water temperature | 1-Wire GPIO4 |
| Analog pH board + probe | pH | ADS1115 A0 |
| Analog EC board + K1 probe | EC | ADS1115 A1 |
| Float / ultrasonic level | reservoir level | ADS1115 A2 |
| 16-ch opto relay board, active-low | every on/off load | GPIO |
| 4× 12 V peristaltic pumps | A, B, pH−, pH+ | relays |
| 0-10 V PWM converter ×3 | LED dim, EC fans | GPIO 12/13/18 |
| USB camera | canopy photo for vision | USB |

Pin map, calibration and wiring photos: [`docs/HARDWARE.md`](docs/HARDWARE.md).
</details>

---

## ░ 05 · Boot it

**No hardware, no API key.** The simulator and the autopilot are enough to see the whole thing move:

```bash
git clone https://github.com/m0d0afif/AstraWeed && cd AstraWeed
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

astra demo --hours 24          # fast-forward a simulated day in the terminal
astra run --sim --speed 60     # dashboard on http://localhost:8420, 1 real s = 1 sim min
```

```text
h00  T  25.1°C  RH 53.3%  VPD 1.21  pH 5.97  EC 1.30  H2O  91.8%  │ autopilot: 2/2 actions applied
h03  T  24.3°C  RH 63.2%  VPD 0.86  pH 6.09  EC 1.30  H2O  91.2%  │ autopilot: 1/1 actions applied
h07  T  24.6°C  RH 51.5%  VPD 1.23  pH 6.07  EC 1.31  H2O  90.4%  │ autopilot: 2/2 actions applied
```

**With the brain switched on:**

```bash
cp .env.example .env            # ASTRA_API_KEY, ASTRA_BASE_URL, ASTRA_OPERATOR_TOKEN
astra check                     # prints resolved config, says which brain will run
astra run --sim                 # same loop, GPT ASTRA 6.3 decides
```

**On the Pi, for real:**

```bash
pip install -e ".[pi,camera]"
sudo cp deploy/astraweed.service /etc/systemd/system/ && sudo systemctl enable --now astraweed
# or
docker compose up -d
```

---

## ░ 06 · Talk to it

<p align="center"><img src="assets/dashboard.png" width="100%" alt="AstraWeed mission-control dashboard"></p>
<p align="center"><sub>mission control at <code>:8420</code>: simulator backend, autopilot brain, real screenshot</sub></p>

| | |
|---|---|
| `GET /` | mission-control dashboard (live gauges, VPD chart, action ledger, ASTRA's last thought) |
| `GET /overlay` | **OBS browser source**, 1280×720, transparent. Sensor chips + ASTRA's note slide in on every cycle |
| `GET /api/status` | tent, brain, targets, latest telemetry, alarms |
| `GET /api/telemetry?n=720` · `/api/actions` · `/api/decisions` | history from the journal |
| `WS /ws` | stream of `telemetry`, `action`, `decision` events |
| `POST /api/think` 🔒 | force a reasoning cycle now |
| `POST /api/pause` · `/api/resume` 🔒 | freeze the model (reflexes keep running) |
| `POST /api/action` 🔒 | manual tool call as `operator`, still gated |

🔒 = `Authorization: Bearer $ASTRA_OPERATOR_TOKEN`

```bash
curl -s -X POST localhost:8420/api/action \
  -H "Authorization: Bearer $ASTRA_OPERATOR_TOKEN" -H 'content-type: application/json' \
  -d '{"tool":"set_exhaust","args":{"speed_pct":80},"reason":"viewer asked nicely"}'
```

---

## ░ 07 · Repo map

```text
AstraWeed/
├── src/astraweed/
│   ├── brain/
│   │   ├── agent.py        ← AstraAgent (tool-calling loop) + Autopilot fallback
│   │   ├── prompt.py       ← system prompt + per-cycle state JSON
│   │   └── tools.py        ← the 10 tools: ASTRA's whole world
│   ├── hal/
│   │   ├── base.py         ← Hardware interface
│   │   ├── sim.py          ← first-order tent physics for dev & tests
│   │   └── pi.py           ← Raspberry Pi: I²C, 1-Wire, ADS1115, relays, PWM, camera
│   ├── safety.py           ← SafetyEnvelope: gate, hourly ledgers, reflexes, alarms
│   ├── scheduler.py        ← photoperiod clock
│   ├── controller.py       ← the heartbeat
│   ├── storage.py          ← SQLite journal
│   ├── api.py              ← FastAPI + WebSocket
│   ├── cli.py              ← `astra run | demo | check | status`
│   └── web/                ← dashboard.html · overlay.html
├── config/                 ← astraweed.yaml (limits) · grow_profiles.yaml (targets)
├── tests/                  ← safety rules, sim physics, mocked GPT ASTRA 6.3, API auth
├── docs/                   ← ARCHITECTURE · HARDWARE · SAFETY · PROMPTING
├── deploy/                 ← systemd unit
├── assets/                 ← photos · animated SVG diagrams · dashboard shot
├── scripts/                ← vendor_media.sh (pull Higgsfield renders into the repo)
└── Dockerfile · docker-compose.yml · Makefile · .github/workflows/ci.yml
```

---

## ░ 08 · Grow plan

```text
 SEEDLING        VEG ◀ you are here       FLOWER              FLUSH         DRY
 ───●────────────────●─────────────────────○───────────────────○─────────────○──▶
  v0.5 sim       v0.6.3 RDWC + vision   v0.7 multi-tent      v0.8 yield    v1.0
  + reflexes     + OBS overlay          + per-site sensors   journal →     public
                 + operator API         + CO₂ injection      fine-tuning   dataset
```

- [x] simulator, safety envelope, reflexes
- [x] GPT ASTRA 6.3 tool loop with safety feedback, autopilot fallback
- [x] dashboard, OBS overlay, operator API
- [ ] per-site pH/EC in each bucket (catch root issues early)
- [ ] Grafana / Prometheus exporter
- [ ] multi-tent: one ASTRA, several tents, shared journal
- [ ] export the journal as a dataset: state → action → outcome

---

## ░ 09 · Before you plant anything

AstraWeed is **plant-agnostic** software: swap the profile and it grows lettuce, basil or tomatoes just as well. Growing cannabis is legal in some places and illegal in others. **You** are responsible for knowing and following the laws where you live. Nothing in this repository is legal advice.

Electricity and water share a tent here. Use RCD/GFCI protection and drip loops. Don't run mains through a relay board rated for less. Read [`docs/SAFETY.md`](docs/SAFETY.md) before wiring.

<p align="center"><sub>MIT · built for the stream · <img src="assets/svg/logo.svg" width="14" alt=""> ASTRA is watching the VPD so you don't have to</sub></p>
