#!/usr/bin/env python3
"""Generate docs/figures/wiring.drawio deterministically. Pins mirror voice-presence-s3-4mb.yaml."""
from xml.sax.saxutils import escape as esc

cells = []
nid = [2]
def new_id():
    nid[0] += 1
    return f"c{nid[0]}"

def vertex(val, style, x, y, w, h, parent="1", id=None, raw=False):
    id = id or new_id()
    val = esc(val)  # raw=True: html tags survive as entities (draw.io decodes them)
    cells.append(f'<mxCell id="{id}" value="{val}" style="{style}" vertex="1" parent="{parent}"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    return id

def edge(style, src=None, tgt=None, points=(), sp=None, tp=None, label=""):
    id = new_id()
    s = f' source="{src}"' if src else ""
    t = f' target="{tgt}"' if tgt else ""
    g = '<mxGeometry relative="1" as="geometry">'
    if sp: g += f'<mxPoint x="{sp[0]}" y="{sp[1]}" as="sourcePoint"/>'
    if tp: g += f'<mxPoint x="{tp[0]}" y="{tp[1]}" as="targetPoint"/>'
    if points: g += '<Array as="points">' + "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in points) + "</Array>"
    g += "</mxGeometry>"
    cells.append(f'<mxCell id="{id}" value="{esc(label)}" style="{style}" edge="1" parent="1"{s}{t}>{g}</mxCell>')
    return id

# colours per net
C = dict(v5="#d62728", v33="#e07b00", gnd="#000000", i2s_mic="#1f77b4", i2s_spk="#2ca02c",
         uart="#9467bd", i2c="#0e9aa7", spk="#8c564b")
def wire(color, **kw):
    style = (f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=none;startArrow=none;"
             f"strokeWidth=2;jumpStyle=arc;jumpSize=8;strokeColor={color};fontSize=10;")
    return edge(style, **kw)
def dot(x, y, color, r=4):
    return vertex("", f"ellipse;fillColor={color};strokeColor={color};", x - r, y - r, 2 * r, 2 * r)

BOX = ("rounded=1;whiteSpace=wrap;html=1;fillColor=#f7f7f7;strokeColor=#555555;verticalAlign=top;"
       "fontStyle=1;fontSize=13;container=1;pointerEvents=0;spacingTop=4;")
PIN = "rounded=1;whiteSpace=wrap;html=1;fontSize=11;fillColor=#ffffff;strokeColor=#888888;"
PIN_NC = PIN + "dashed=1;fontColor=#888888;"
PW, PH = 96, 22

def box(title, x, y, w, h):
    return vertex(title, BOX, x, y, w, h)
def pin(parent, label, side, py, bw, style=PIN):
    """side: 'l' pin sits on left edge, 'r' on right edge. py = absolute y of pin centre."""
    x = 0 if side == "l" else bw - PW
    return vertex(label, style, x, py - PH // 2, PW, PH, parent=parent)

# ---------------- power buses ----------------
Y5, Y33, YG = 60, 90, 1000
X0, X1 = 40, 1500
BUS = "edgeStyle=none;html=1;endArrow=none;startArrow=none;strokeWidth=3;strokeColor={c};"
edge(BUS.format(c=C["v5"]), sp=(X0, Y5), tp=(X1, Y5))
edge(BUS.format(c=C["v33"]), sp=(X0, Y33), tp=(X1, Y33))
edge(BUS.format(c=C["gnd"]), sp=(X0, YG), tp=(X1, YG))
TXT = "text;html=1;align=left;verticalAlign=middle;fontSize=12;fontStyle=1;fontColor={c};"
vertex("5 V bus (ESP32 5V pin / USB VBUS)", TXT.format(c=C["v5"]), X0, Y5 - 26, 300, 20)
vertex("3.3 V bus (ESP32 3V3 pin)", TXT.format(c=C["v33"]), X0 + 340, Y33 - 26, 260, 20)
vertex("GND bus (common ground)", TXT.format(c=C["gnd"]), X0, YG + 4, 300, 20)

def tap(pin_id, side, rail_x, py, bus_y, color):
    """pin -> horizontal to rail_x -> vertical to bus."""
    exit_ = "exitX=0;exitY=0.5;" if side == "l" else "exitX=1;exitY=0.5;"
    wire(color + ";" + exit_, src=pin_id, points=[(rail_x, py)], tp=(rail_x, bus_y))
    dot(rail_x, bus_y, color)

# ---------------- ESP32-S3 SuperMini ----------------
EX, EY, EW, EH = 560, 200, 260, 660
esp = box("ESP32-S3 SuperMini\n4 MB flash / 2 MB PSRAM", EX, EY, EW, EH)
# top power pins
p5 = vertex("5V", PIN, 30, 60, 60, PH, parent=esp)
p33 = vertex("3V3", PIN, EW - 90, 60, 60, PH, parent=esp)
pg = vertex("GND", PIN, 30, EH - 30 - PH, 60, PH, parent=esp)
wire(C["v5"] + ";exitX=0.5;exitY=0;", src=p5, tp=(EX + 60, Y5)); dot(EX + 60, Y5, C["v5"])
wire(C["v33"] + ";exitX=0.5;exitY=0;", src=p33, tp=(EX + EW - 60, Y33)); dot(EX + EW - 60, Y33, C["v33"])
wire(C["gnd"] + ";exitX=0.5;exitY=1;", src=pg, tp=(EX + 60, YG)); dot(EX + 60, YG, C["gnd"])

# left pins (mic I2S), right pins (I2C, spk I2S, UART) - absolute y
L = {"GPIO4  WS": 400, "GPIO5  SCK": 430, "GPIO6  SD": 460}
R = {"GPIO1  SDA": 340, "GPIO2  SCL": 370,
     "GPIO8  LRCLK": 460, "GPIO9  BCLK": 490, "GPIO10  DIN": 520,
     "GPIO12  TX": 760, "GPIO13  RX": 790}
lp = {k: vertex(k, PIN, 0, y - EY - PH // 2, PW + 10, PH, parent=esp) for k, y in L.items()}
rp = {k: vertex(k, PIN, EW - PW - 10, y - EY - PH // 2, PW + 10, PH, parent=esp) for k, y in R.items()}

# ---------------- microphones ----------------
MW = 220
def mic(title, x, y, sig_order, sig_y, strap):
    m = box(title, x, y, MW, 200)
    sig = {n: pin(m, n, "r", sy - y, MW) for n, sy in zip(sig_order, sig_y)}
    vdd = pin(m, "VDD", "l", 40, MW)
    gnd = pin(m, "GND", "l", 70, MW)
    lr = pin(m, "L/R", "l", 130, MW)
    vertex(strap, "text;html=1;fontSize=10;fontColor=#555;align=left;", PW + 4, 119, 110, PH, parent=m)
    return m, sig, vdd, gnd, lr

# Mic A above, Mic B below. Bus branch columns per signal (WS outermost so nothing crosses).
BX = {"WS": 470, "SCK": 440, "SD": 410}
mA, sA, vA, gA, lrA = mic("Mic A - INMP441 (left channel)", 100, 140, ["WS", "SCK", "SD"], [180, 210, 240], "strap to GND")
mB, sB, vB, gB, lrB = mic("Mic B - INMP441 (right channel)", 100, 560, ["SD", "SCK", "WS"], [600, 630, 660], "strap to 3V3")
mic_y = {"WS": (180, 660), "SCK": (210, 630), "SD": (240, 600)}
for k, esp_pin in lp.items():
    sig = k.split()[-1]
    y = L[k]; bx = BX[sig]
    d = dot(bx, y, C["i2s_mic"])
    wire(C["i2s_mic"] + ";exitX=0;exitY=0.5;", src=esp_pin, tgt=d)
    wire(C["i2s_mic"] + ";exitX=0.5;exitY=0;entryX=1;entryY=0.5;", src=d, tgt=sA[sig], points=[(bx, mic_y[sig][0])])
    wire(C["i2s_mic"] + ";exitX=0.5;exitY=1;entryX=1;entryY=0.5;", src=d, tgt=sB[sig], points=[(bx, mic_y[sig][1])])
# power for mics: 3V3 rail x=80 up, GND rail x=60 down; L/R straps join the VDD/GND wire with a junction
for (vdd, gnd, lr, by, strap_to) in [(vA, gA, lrA, 140, "gnd"), (vB, gB, lrB, 560, "v33")]:
    tap(vdd, "l", 80, by + 40, Y33, C["v33"])
    tap(gnd, "l", 60, by + 70, YG, C["gnd"])
    if strap_to == "gnd":
        wire(C["gnd"] + ";exitX=0;exitY=0.5;", src=lr, points=[(60, by + 130)], tp=(60, by + 70))
        dot(60, by + 70, C["gnd"])
    else:
        wire(C["v33"] + ";exitX=0;exitY=0.5;", src=lr, points=[(80, by + 130)], tp=(80, by + 40))
        dot(80, by + 40, C["v33"])

# ---------------- right side modules ----------------
RX_ = 1000; RW = 260
R5, R33, RG = 1430, 1450, 1470  # rails on the far right
def right_box(title, y, h):
    return box(title, RX_, y, RW, h)

# AHT20 + BMP280 (I2C)
env = right_box("AHT20 + BMP280 (eXinko I2C module)\nAHT20 0x38, BMP280 0x76 (or 0x77)", 250, 140)
e_sda = pin(env, "SDA", "l", 90, RW); e_scl = pin(env, "SCL", "l", 120, RW)
e_vdd = pin(env, "VDD", "r", 90, RW); e_gnd = pin(env, "GND", "r", 120, RW)
wire(C["i2c"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO1  SDA"], tgt=e_sda)
wire(C["i2c"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO2  SCL"], tgt=e_scl)
tap(e_vdd, "r", R33, 340, Y33, C["v33"]); tap(e_gnd, "r", RG, 370, YG, C["gnd"])

# MAX98357A amp
amp = right_box("MAX98357A I2S amplifier (mono)", 420, 240)
a_lrc = pin(amp, "LRC", "l", 40, RW); a_bclk = pin(amp, "BCLK", "l", 70, RW); a_din = pin(amp, "DIN", "l", 100, RW)
pin(amp, "GAIN  n/c (9 dB)", "l", 140, RW, PIN_NC); pin(amp, "SD  n/c", "l", 170, RW, PIN_NC)
a_vin = pin(amp, "VIN", "r", 40, RW); a_gnd = pin(amp, "GND", "r", 200, RW)
a_p = pin(amp, "+", "r", 120, RW); a_m = pin(amp, "-", "r", 150, RW)
wire(C["i2s_spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO8  LRCLK"], tgt=a_lrc)
wire(C["i2s_spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO9  BCLK"], tgt=a_bclk)
wire(C["i2s_spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO10  DIN"], tgt=a_din)
tap(a_vin, "r", R5, 460, Y5, C["v5"]); tap(a_gnd, "r", RG, 620, YG, C["gnd"])
# speaker
spk = box("Speaker\n3 W 8 ohm, JST-PH", 1290, 480, 110, 120)
s_p = pin(spk, "+", "l", 60, 110); s_m = pin(spk, "-", "l", 90, 110)
wire(C["spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=a_p, tgt=s_p)
wire(C["spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=a_m, tgt=s_m)

# LD2410C radar
rad = right_box("HLK-LD2410C mmWave radar\nUART 256000 8N1", 690, 140)
r_rx = pin(rad, "RX", "l", 70, RW); r_tx = pin(rad, "TX", "l", 100, RW)
r_vcc = pin(rad, "VCC", "r", 70, RW); r_gnd = pin(rad, "GND", "r", 100, RW)
wire(C["uart"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO12  TX"], tgt=r_rx)
wire(C["uart"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=rp["GPIO13  RX"], tgt=r_tx)
tap(r_vcc, "r", R5, 760, Y5, C["v5"]); tap(r_gnd, "r", RG, 790, YG, C["gnd"])

# ---------------- title, legend, notes ----------------
vertex("HA voice + presence node - wiring (voice-presence-s3-4mb.yaml)",
       "text;html=1;fontSize=18;fontStyle=1;align=left;", X0, 0, 800, 30)
leg = vertex("Legend", "rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#666666;verticalAlign=top;fontStyle=1;",
             X0, 780, 200, 30 + 20 * 8)
rows = [("5 V", "v5"), ("3.3 V", "v33"), ("GND", "gnd"), ("I2S mic bus (shared)", "i2s_mic"),
        ("I2S speaker", "i2s_spk"), ("UART radar", "uart"), ("I2C sensors", "i2c"), ("Speaker", "spk")]
for i, (name, k) in enumerate(rows):
    vertex("", f"rounded=0;html=1;fillColor={C[k]};strokeColor={C[k]};", 10, 34 + 20 * i, 30, 6, parent=leg)
    vertex(name, "text;html=1;align=left;verticalAlign=middle;fontSize=11;", 50, 27 + 20 * i, 150, 20, parent=leg)
vertex("<b>Notes</b><br>"
       "1. Both mics share WS/SCK/SD; dots = wire junctions.<br>"
       "2. Mic A L/R strapped to GND = left slot, Mic B L/R to 3V3 = right slot.<br>"
       "3. MAX98357A VIN and LD2410C VCC on 5 V; mics and env sensor on 3.3 V.<br>"
       "4. GAIN and SD left floating (9 dB, mono mix).<br>"
       "5. ESP32 GPIO12 (TX) feeds radar RX; radar TX returns on GPIO13 (RX).<br>6. GPIO0 = on-board BOOT button; USB-C = flash and logs.",
       "text;html=1;align=left;verticalAlign=top;fontSize=11;whiteSpace=wrap;spacing=6;"
       "rounded=0;strokeColor=#666666;fillColor=#ffffff;", 260, 780, 280, 170, raw=True)

xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="drawio" version="26.0.0"><diagram name="wiring">'
       '<mxGraphModel grid="1" gridSize="10" page="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
       + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>\n")
import os
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wiring.drawio")
open(out, "w").write(xml)
print(out, len(cells), "cells")
