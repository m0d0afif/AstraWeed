<p align="center">
  <img src="assets/svg/logo.svg" width="64" alt="AstraWeed">
</p>

<h1 align="center">AstraWeed</h1>

<p align="center">
  Autonomous controller for a hydroponic RDWC grow tent, driven by the <b>GPT ASTRA 6.3</b> model.<br>
  Sensors in, relay and pump commands out, every decision checked by a deterministic safety layer.
</p>

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3fb950?style=flat-square">
  <a href=".github/workflows/ci.yml"><img alt="tests" src="https://img.shields.io/badge/tests-16%20passing-3fb950?style=flat-square"></a>
  <img alt="model" src="https://img.shields.io/badge/model-GPT%20ASTRA%206.3-58a6ff?style=flat-square">
  <img alt="hardware" src="https://img.shields.io/badge/hardware-Raspberry%20Pi%205-58a6ff?style=flat-square">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-8b949e?style=flat-square"></a>
  <a href="README.ru.md"><img alt="ru" src="https://img.shields.io/badge/README-на%20русском-d29922?style=flat-square"></a>
</p>

<p align="center">
  <img src="assets/photos/tent2-overview.jpg" width="100%" alt="Tent 2: three RDWC sites and the control bucket">
  <br><sub><b>Tent 2</b>, veg week 1. Three RDWC sites with clay pebbles; the black control bucket at the back carries the probes. Frame from the <a href="https://www.youtube.com/watch?v=RJ5UjEGXrQk">project live stream</a>.</sub>
</p>

---

## Contents

1. [The project](#1-the-project)
2. [The grow space](#2-the-grow-space)
3. [How the controller works](#3-how-the-controller-works)
4. [What the model is allowed to do](#4-what-the-model-is-allowed-to-do)
5. [Safety layer](#5-safety-layer)
6. [Hardware](#6-hardware)
7. [Quick start](#7-quick-start)
8. [API, dashboard and stream overlay](#8-api-dashboard-and-stream-overlay)
9. [Repository layout](#9-repository-layout)
10. [Roadmap](#10-roadmap)
11. [Legal and electrical notice](#11-legal-and-electrical-notice)

---

## 1. The project

Nobody adjusts this tent by hand. A Raspberry Pi reads the sensors every five seconds. Every five minutes it sends the current state, a one-hour trend and a canopy photo to **GPT ASTRA 6.3**. The model answers only with tool calls: dim the light, raise the exhaust, dose 1.5 ml of pH-down.

Every call passes through a safety layer written in plain Python before any relay moves. If a request is unsafe, the layer refuses it and returns the reason to the model as the tool result. The model then picks a different action in the same cycle.

The whole run is broadcast live. The stream overlay shows the sensor readings and the model's latest journal note.

| | |
|---|---|
| **System** | Recirculating deep water culture (RDWC), 3 sites + control bucket, ≈ 60 L |
| **Current run** | Donutz Triploid, vegetative stage, week 1, 18/6 photoperiod |
| **Sensor loop** | 5 s: read, check reflexes, enforce photoperiod |
| **Decision loop** | 300 s: GPT ASTRA 6.3 with tool calling and vision |
| **Fallback** | deterministic autopilot whenever the model is unreachable |
| **Human input** | none in normal operation; operator API for overrides |

---

## 2. The grow space

### Tent 2 · RDWC

<table>
<tr>
<td width="55%"><img src="assets/photos/tent2-site1-closeup.jpg" alt="Site 1 close-up"></td>
<td>

**Site 1, close-up.** A seedling in a net pot filled with expanded clay pebbles. The lid is wrapped in foil tape to keep light off the nutrient solution, which prevents algae in the root zone.

Behind it you can see the PVC manifold that ties the sites together, with a **blue ball valve** for isolating a bucket during maintenance.

The black bucket without a plant is the **control bucket**. The circulation pump, the air stone and all probes (pH, EC, water temperature, level) sit there, and dosing happens there too.

</td>
</tr>
</table>

<table>
<tr>
<td width="50%"><img src="assets/photos/veg-week1-closeup.jpg" alt="Canopy, veg week 1"></td>
<td>

**Canopy, veg week 1.** This is the photo the model receives with every decision cycle.

From this image it checks leaf posture (droop, clawing), colour (yellowing, tip burn) and spacing. It logs what it sees as part of its journal note.

</td>
</tr>
</table>

### Day and night

<table>
<tr>
<td width="50%"><img src="assets/photos/tent2-overview.jpg" alt="Tent 2, lights on"><br><sub>Lights on: 06:00–24:00</sub></td>
<td width="50%"><img src="assets/photos/tent2-night-ir.jpg" alt="Tent 2, lights off, infrared camera"><br><sub>Lights off: camera switches to infrared</sub></td>
</tr>
</table>

The photoperiod is enforced by the controller's clock, **not by the model**. In veg the tent runs 18 h on and 6 h off. The switch to flower (12/12) is a single config change. During the dark period the safety layer refuses any request to turn the light on.

### Tent 3 · propagation

<p align="center"><img src="assets/photos/tent3-propagation.jpg" width="100%" alt="Tent 3 with a humidity dome and seed tray"></p>

Seeds start in a vented humidity dome on a wire rack. They move to Tent 2 once their roots come through the plug. Tent 3 runs the `seedling` profile: low light intensity, RH 65–75 %, EC 0.4–0.8.

### A real reading from the stream

The tent controller app on the stream showed this reading for Tent 2:

| air temperature | humidity | VPD |
|---|---|---|
| 76.3 °F (24.6 °C) | 37.9 % | 1.92 kPa |

The veg profile targets a VPD of 0.8–1.2 kPa, so this air is too dry for young plants. Given the same numbers, ASTRA's first lever would be humidity, not chemistry. It would switch the humidifier on, lower the exhaust speed and re-check on the next cycle. The safety layer would allow both actions: humidity is far from the hard limit of 80 %.

---

## 3. How the controller works

<p align="center"><img src="assets/svg/loop.svg" width="100%" alt="Control loop"></p>

The controller runs at two speeds on purpose:

| path | period | needs network | can the model change it |
|---|---|---|---|
| Reflexes | 5 s | no | **no.** Fixed reactions to heat, high humidity, pump dry-run and air-pump loss |
| Photoperiod | 5 s | no | **no.** Day and night follow the clock |
| Decision cycle | 300 s | yes | yes, through 10 tools, every call checked |
| Autopilot | on model error | no | replaces the model for that cycle |

If the API is down, the tent keeps running: the reflexes never stop, and the autopilot holds the target bands until the model is back.

<details>
<summary><b>One decision cycle in detail</b></summary>

```mermaid
sequenceDiagram
    autonumber
    participant S as Sensors
    participant C as Controller
    participant A as GPT ASTRA 6.3
    participant G as Safety layer
    participant H as Relays / pumps
    participant J as Journal

    S->>C: telemetry (T, RH, VPD, pH, EC, level, DO)
    C->>C: reflexes + photoperiod
    C->>A: state JSON + 1 h trend + canopy photo
    loop up to 8 tool calls
        A->>G: adjust_ph(down, 3.0 ml)
        G-->>G: clamp to hourly budget → 2.0 ml
        G->>H: dose ph_down 2.0 ml
        G-->>A: ok, applied 2.0 ml (trimmed)
        A->>G: set_air_pump(off)
        G-->>A: refused: dissolved oxygen is non-negotiable
    end
    A->>C: log_note("pH 6.24, dosed 2 ml down, re-check next cycle")
    C->>J: decision + every verdict
```
</details>

---

## 4. What the model is allowed to do

The model has no shell and no direct access to the GPIO pins. Its only way to affect the tent is these ten tools ([`brain/tools.py`](src/astraweed/brain/tools.py)):

| tool | hardware | limits enforced by the safety layer |
|---|---|---|
| `set_light(on, intensity_pct)` | LED driver: relay + 0–10 V dimming | refused in dark period and above hard heat limit; max one toggle per 10 min |
| `set_fan(speed_pct)` | clip fan | 0–100 % |
| `set_exhaust(speed_pct)` | inline EC fan | 0–100 % |
| `set_humidifier(on)` | humidifier | refused at RH hard max |
| `set_dehumidifier(on)` | dehumidifier | — |
| `dose_nutrients(part, ml)` | peristaltic pumps A / B | ≤ 10 ml per call, ≤ 30 ml per hour; refused when reservoir is low or EC is near max |
| `adjust_ph(direction, ml)` | peristaltic pumps pH− / pH+ | ≤ 8 ml per hour; refused near the pH hard limits |
| `top_off(liters)` | RO water solenoid | ≤ 6 L per hour; refused when full |
| `set_air_pump(on)` | air pump | the model cannot switch it off |
| `log_note(text)` | journal + stream overlay | 280 characters |

The system prompt is short and lives in [`brain/prompt.py`](src/astraweed/brain/prompt.py). Its main rules:
- airflow before chemistry;
- pH moves no more than 0.2 per cycle;
- A and B are always dosed in equal amounts;
- ignore noise under 3 %;
- one journal note per cycle.

---

## 5. Safety layer

There are two kinds of numbers in the config, and they mean different things:

| | defined in | who enforces | example (veg) |
|---|---|---|---|
| **Target bands** | [`config/grow_profiles.yaml`](config/grow_profiles.yaml) | the model steers into them | pH 5.7–6.1, EC 1.0–1.6, VPD 0.8–1.2 |
| **Hard limits** | [`config/astraweed.yaml`](config/astraweed.yaml) → `limits` | code, always | pH 5.2–6.8, EC ≤ 2.6, air ≤ 32 °C |

Reflexes run every 5 seconds and cannot be overridden by the model:

| condition | reaction |
|---|---|
| air ≥ 35 °C | lights off, exhaust 100 % |
| air ≥ 32 °C | exhaust 100 %, lights dimmed to ≤ 50 % |
| RH ≥ 80 % | humidifier off, dehumidifier on, exhaust ≥ 80 % |
| reservoir < 12.5 % | circulation pump off (dry-run protection) |
| air pump off | air pump on |

```mermaid
stateDiagram-v2
    direction LR
    [*] --> seedling
    seedling --> veg: roots in reservoir
    veg --> flower: switch to 12/12
    flower --> flush
    flush --> dry: harvest
    dry --> [*]
```

<p align="center"><img src="assets/svg/photoperiod.svg" width="320" alt="Photoperiod: veg 18/6 outer ring, flower 12/12 inner ring"></p>

Full rule list and threat model: [`docs/SAFETY.md`](docs/SAFETY.md).

---

## 6. Hardware

<p align="center"><img src="assets/svg/rdwc.svg" width="100%" alt="RDWC water and data flow"></p>

| part | role | connection |
|---|---|---|
| Raspberry Pi 5 (4 GB) | controller | — |
| SHT31 | air temperature / humidity | I²C `0x44` |
| SCD41 *(optional)* | CO₂ | I²C `0x62` |
| DS18B20, waterproof | water temperature | 1-Wire, GPIO 4 |
| Analog pH board + probe | pH | ADS1115 A0 |
| Analog EC board + K1 probe | EC | ADS1115 A1 |
| Float / ultrasonic sensor | reservoir level | ADS1115 A2 |
| 16-channel opto-isolated relay board | all on/off loads | GPIO |
| 4 × 12 V peristaltic pumps | A, B, pH−, pH+ | relays |
| 3 × PWM → 0–10 V converters | LED dimming, EC fans | GPIO 12 / 13 / 18 |
| USB camera | canopy photo | USB |

Pin map, probe calibration and bring-up order: [`docs/HARDWARE.md`](docs/HARDWARE.md).

---

## 7. Quick start

You can try everything without hardware or an API key. The simulator and the autopilot run the full loop:

```bash
git clone https://github.com/m0d0afif/AstraWeed && cd AstraWeed
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

astra demo --hours 24          # simulated day in the terminal
astra run --sim --speed 60     # dashboard at http://localhost:8420
```

```text
h00  T  25.1°C  RH 53.3%  VPD 1.21  pH 5.97  EC 1.30  H2O  91.8%  │ autopilot: 2/2 actions applied
h03  T  24.3°C  RH 63.2%  VPD 0.86  pH 6.09  EC 1.30  H2O  91.2%  │ autopilot: 1/1 actions applied
h07  T  24.6°C  RH 51.5%  VPD 1.23  pH 6.07  EC 1.31  H2O  90.4%  │ autopilot: 2/2 actions applied
```

With the model:

```bash
cp .env.example .env           # ASTRA_API_KEY, ASTRA_BASE_URL, ASTRA_OPERATOR_TOKEN
astra check                    # shows the resolved config and which brain will run
astra run
```

On the Raspberry Pi:

```bash
pip install -e ".[pi,camera]"
sudo cp deploy/astraweed.service /etc/systemd/system/
sudo systemctl enable --now astraweed
# or: docker compose up -d
```

---

## 8. API, dashboard and stream overlay

<p align="center"><img src="assets/dashboard.png" width="100%" alt="AstraWeed dashboard"></p>
<p align="center"><sub>Dashboard at <code>:8420</code>, simulator backend</sub></p>

| endpoint | purpose |
|---|---|
| `GET /` | dashboard: live readings against target bands, trend chart, action log, last decision |
| `GET /overlay` | OBS browser source, 1280×720, transparent background |
| `GET /api/status` | tent, brain, targets, latest telemetry, alarms |
| `GET /api/telemetry` · `/api/actions` · `/api/decisions` | history from the SQLite journal |
| `WS /ws` | live `telemetry`, `action` and `decision` events |
| `POST /api/think` 🔒 | run a decision cycle now |
| `POST /api/pause` · `/api/resume` 🔒 | pause the model (reflexes keep running) |
| `POST /api/action` 🔒 | manual tool call as operator, still checked by the safety layer |

🔒 requires `Authorization: Bearer $ASTRA_OPERATOR_TOKEN`.

---

## 9. Repository layout

```text
src/astraweed/
├── brain/
│   ├── agent.py        GPT ASTRA 6.3 tool-calling loop + autopilot fallback
│   ├── prompt.py       system prompt and per-cycle state
│   └── tools.py        the 10 tools
├── hal/
│   ├── base.py         hardware interface
│   ├── sim.py          tent simulator for development and tests
│   └── pi.py           Raspberry Pi: I²C, 1-Wire, ADS1115, relays, PWM, camera
├── safety.py           limits, hourly budgets, reflexes, alarms
├── scheduler.py        photoperiod
├── controller.py       main loop
├── storage.py          SQLite journal
├── api.py              FastAPI + WebSocket
├── cli.py              astra run | demo | check | status
└── web/                dashboard.html, overlay.html
config/                 astraweed.yaml (limits), grow_profiles.yaml (targets)
tests/                  safety rules, simulator, mocked model, API auth
docs/                   ARCHITECTURE, HARDWARE, SAFETY, PROMPTING
deploy/                 systemd unit
```

---

## 10. Roadmap

- [x] Simulator, safety layer, reflexes
- [x] GPT ASTRA 6.3 tool loop with safety feedback, autopilot fallback
- [x] Dashboard, OBS overlay, operator API
- [ ] Per-site pH/EC probes in each bucket
- [ ] Prometheus exporter / Grafana dashboard
- [ ] Several tents under one controller (Tent 2 + Tent 3)
- [ ] Journal export as a dataset: state → action → outcome

---

## 11. Legal and electrical notice

The software itself does not care what it grows: change the profile and it will run lettuce, basil or tomatoes. Growing cannabis is legal in some jurisdictions and illegal in others. You are responsible for complying with the laws where you live.

Mains power and water share the same space here. Use RCD/GFCI protection and drip loops, and keep the electronics above the waterline. Read [`docs/SAFETY.md`](docs/SAFETY.md) before wiring.

<sub>MIT License · Photos: frames from the project live stream, enhanced (denoise, contrast, upscale); no generated imagery.</sub>
