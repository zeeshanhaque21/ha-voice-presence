# HA voice + presence (4 MB ESP32-S3)

## What is flashed now

`voice-presence-s3-4mb.yaml` is on the native-USB 4 MB stick
(`/dev/cu.usbmodem1101`, MAC `e0:72:a1:e9:fe:b4`).

It boots with PSRAM, Hey Jarvis, I2S, and the real `ld2410` UART parser.
WiFi still needs real credentials in `secrets.yaml`.

## Simulate without Amazon parts

### Presence (works today)

**MEASURED path:** ESP8266 UART simulator is flashed on
`/dev/cu.usbserial-110` (`ld2410-uart-sim-8266.yaml`).

Wire two lines to the already-flashed 4 MB voice board:

| Sim (ESP8266) | Voice (4 MB S3) |
|---|---|
| **TX** (GPIO1 / pin labeled TX) | **GPIO13** (RX) |
| **GND** | **GND** |

Then:

```bash
cd /Users/zeeshanhaque/Projects/ha-voice-presence
esphome logs voice-presence-s3-4mb.yaml --device /dev/cu.usbmodem1101
```

Every 5 s the sim cycles empty → moving → still → moving+still.
On the voice log you want `Presence` / `Moving Target` / `Still Target`
state changes (not `Firmware version: 0.00`).

The 16 MB S3 sim (`ld2410-uart-sim.yaml`) is ready to compile but its
CH9102 USB path currently refuses both stub and ROM flash writes.

Zero-wire fallback: flash `voice-presence-s3-4mb-sim-template.yaml` on the
voice board. It auto-cycles template presence entities over USB logs and
exposes a HA **Simulate Presence** select. That does not exercise the real
`ld2410` UART parser.

### Voice (cannot fully simulate)

Without both INMP441s + MAX98357 + speaker:

- On-device wake word will not hear anything useful.
- Boot button can still start Assist, but the mic stream is floating noise.
- Test HA Assist itself from the phone/browser while waiting on parts.

## Wiring diagram

![ESP32-S3 voice + presence wiring](docs/figures/circuit_diagram.png)

Full-system schematic: dual INMP441 (GPIO4 WS, GPIO5 SCK, GPIO6 SD), MAX98357A (GPIO8 LRCLK, GPIO9 BCLK, GPIO10 DIN, 5 V), LD2410C (GPIO12 TX, GPIO13 RX, 5 V), AHT20+BMP280 (GPIO1 SDA, GPIO2 SCL, 3.3 V).
AI-generated and reviewed (7.8/10, see `docs/figures/circuit_diagram_review_log.json`); the tables below are authoritative when they disagree.

## Dual microphone wiring

The enclosure and `voice-presence-s3-4mb.yaml` now use two INMP441 modules as a
55 mm horizontal array.
Both microphones share the same I2S clock and data wiring:

| Signal | ESP32-S3 | Left INMP441 | Right INMP441 |
|---|---|---|---|
| 3.3 V | 3V3 | VDD | VDD |
| Ground | GND | GND, L/R | GND |
| Word select | GPIO4 | WS | WS |
| Bit clock | GPIO5 | SCK | SCK |
| Data | GPIO6 | SD | SD |
| Channel select | - | L/R to GND | L/R to 3V3 |

Opposite L/R straps make the microphones drive different slots on the shared
data line.
ESPHome captures the bus as stereo, Micro Wake Word listens to channel 0, and
Home Assistant 2026.6+ receives both channels for Assist.
This improves channel selection and room-noise handling; it is not acoustic
echo cancellation of the satellite's own speaker.

## AHT20+BMP280 wiring

The eXinko module puts an AHT20 and a BMP280 on one I2C bus.
Home Assistant sees `Temperature` and `Humidity` from the AHT20, plus `Pressure`.
`BMP280 Temperature` is a diagnostic entity only; use the AHT20 temperature for the room.

Pin order on the board, left to right with the header at the top: SCL, GND, SDA, VDD.

| Module | ESP32-S3 |
|---|---|
| VDD | 3V3 |
| GND | GND |
| SDA | GPIO1 |
| SCL | GPIO2 |

Do not solder the included header through the wall.
Solder wires on the cavity side, or fit the header pointing inward.

ESPHome scans the bus at startup.
It expects the AHT20 at `0x38` and the BMP280 at `0x76`.
If pressure never appears, the clone may be strapped to `0x77`; the boot I2C scan will show which.
The entities update every 60 seconds.

## Power reminder (when parts arrive)

Power MAX98357 Vin and LD2410C VCC from **5 V**, not the S3 3.3 V pin.
Power both INMP441 modules and the AHT20+BMP280 from 3.3 V.
Use a common ground for every component.
