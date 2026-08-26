# Backlog

## In flight
## Queued
- [ ] epaper-shortlist - E-paper display shortlist for HA dashboard (repo: ha-voice-presence) (kind: note) (since 2026-08-18)
  RECOMMENDED ROUTE: repurpose used e-reader, not bare panel. Free/cheapest and includes panel+controller+touch+wifi+battery+enclosure.
  (0) OWN NOOK - $0. Verify model on back: need BNRV300 (Simple Touch) or BNRV350 (GlowLight). BNRV100/BNRV200/Nook Color = wrong (Color is LCD not eink). Route: root w/ NookManager, install fullscreen browser (Einkbro/Opera Mobile), point at HA dashboard kiosk URL, disable sleep, USB power. No soldering.
  (0b) Replacement Nook if own one is wrong model/dead - live ebay 2026-08-18: BNRV300 'TESTED WORKING' seller yad-3447 $26.69 free ship (6 units); BNRV300 'powers on' $19.99+$8.13; parts-only $18.74+$6.44. ~$27 delivered beats every bare-panel option below.
  BUY-NEW OPTIONS (only if e-reader route fails):
  (1) 7.5in TOUCH pick: GooDisplay GDEY075T7-T01, $42.44+$9.15 ship (~$51.59, coupon -> ~$45.59), aliexpress item 3256806380879678, 800x480 BW cap-touch, ESP32: SPI display + I2C touch, GxEPD2/ESPHome 7.50in-v2. Only 7.5 touch on market; Waveshare touch stops at 2.9in.
  (2) Best value no-touch: TRMNL BYOD 7.5in DIY kit $31, includes XIAO ESP32-S3 + battery chg + HA support, item 3256809346186925.
  (3) Cheapest ready module: 7.5in BW UC8179 SPI $29.75, item 3256806313811440.
  (4) Cheapest raw: HINK-E075A07 BWR panel $19.36 + ~$5 DESPI-C02 adapter, slow tri-color refresh, item 3256802110978204.
  (5) Kindle ED060SC7 6in 800x600 $15.90 delivered, ebay 256360050989: bare panel, needs EPDiy v7 board (+$40-60); canonical EPDiy panel, fast refresh/grayscale hacking only, not cheap dashboard route. EPDiy self-fab at JLCPCB not worth it (PCBWay report: $201 for min qty 5 assembled = ~$40/board).
  TOOLING NOTE: ebay/aliexpress block cloakbrowser+chrome-devtools-axi; use ego-browser (reuses logged-in session) - 'ego-browser nodejs' heredoc, useOrCreateTaskSpace + openOrReuseTab + js().
## Done
- [x] volume-intent - Fix ESP32 speaker volume intent matching (repo: ha-voice-presence) (kind: bug) (done 2026-08-26)
