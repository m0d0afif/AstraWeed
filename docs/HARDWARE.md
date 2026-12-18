# Hardware

## Pin map (BCM numbering, default config)

| function | GPIO | notes |
|---|---|---|
| light relay | 17 | LED driver mains via contactor |
| light dim (PWM → 0-10 V) | 12 | hardware PWM0 |
| clip fan relay / PWM | 27 / 18 | |
| exhaust relay / PWM | 22 / 13 | EC inline fan |
| humidifier | 23 | |
| dehumidifier | 24 | |
| air pump | 25 | defaults ON at boot |
| circulation pump | 5 | defaults ON at boot |
| dose A / dose B | 6 / 16 | |
| pH down / pH up | 19 / 26 | |
| RO top-off solenoid | 21 | |
| DS18B20 | 4 | enable `dtoverlay=w1-gpio` |
| I²C SDA / SCL | 2 / 3 | SHT31 `0x44`, ADS1115 `0x48`, SCD41 `0x62` |

All pins are configurable in `config/astraweed.yaml → hardware`.

## Calibration

### Peristaltic pumps
1. Run the pump for exactly 60 s into a measuring cylinder (`POST /api/action` as operator with `dose_nutrients`, or a GPIO test script).
2. `pump_ml_per_s = measured_ml / 60`.

### pH probe (two-point)
1. Probe in pH 7.00 buffer → note ADS1115 A0 voltage `V7`.
2. Probe in pH 4.00 buffer → note `V4`.
3. Slope `= (V4 - V7) / 3`. Edit `PiHardware._ph_from_v`: `ph = 7 + (V7 - v) / slope`.

### EC probe
1. Probe in 1.413 mS/cm solution at 25 °C → voltage `V`.
2. Gain `= 1.413 / V`. Edit `PiHardware._ec_from_v` (temperature compensation is already applied, 2 %/°C).

### Level sensor
Read the voltage at empty and full and map it linearly in `_level_from_v`.

## Bring-up order

1. Pi alone, `astra run --sim`: dashboard works.
2. Sensors connected, `backend: pi`, all relays **unplugged from loads**: check readings and listen for relay clicks.
3. Low-voltage loads only (fans, air pump).
4. Mains loads, with an RCD, while you watch.
5. Give the API key to ASTRA last.
