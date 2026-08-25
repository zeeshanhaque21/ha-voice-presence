# Project agent notes

Lifted out of the global `~/AGENTS.md` so they only load in this project.

- For ha-voice-presence enclosure CAD, edit via Blender MCP in `enclosure/voice_presence_enclosure.blend`; do not rebuild from legacy `build_enclosure.py`.
- Enclosure design preference: rounded corners/edges for visual appeal, and screws split 2 on the top face plus 2 on the back (USB-port) face rather than 4 on top.
- Building a Home Assistant voice+presence node: primary board is ESP32-S3 SuperMini ESP32-S3FH4R2 (ASIN B0GS283V6F, 4 MB flash / 2 MB PSRAM); 16 MB / 8 MB S3 reserved for wake-word headroom. Stack: two INMP441 I2S mics 55 mm apart, MAX98357 amp, 3 W 8 Ω JST-PH2.0 speaker, HLK-LD2410C UART radar, eXinko AHT20+BMP280 (AliExpress 3256806546750874). Power MAX98357 and LD2410C from 5 V; mics and env sensor from 3.3 V.
- ha-voice-presence enclosure: Blender MCP edits `enclosure/voice_presence_enclosure.blend` (source of truth; legacy `build_enclosure.py` is stale). 116×32×46 mm L-lid, screwless slide-in retention; print body open-up and lid top-face-down; run `enclosure/verify_stl.py` before slicing.
