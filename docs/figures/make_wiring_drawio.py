"""Generate docs/figures/wiring.drawio deterministically. Pins mirror voice-presence-s3-4mb.yaml."""

import os
from xml.sax.saxutils import escape as esc

cells = []
nid = [2]


def new_id():
    nid[0] += 1
    return f"c{nid[0]}"


def vertex(val, style, x, y, w, h, parent="1"):
    id = new_id()
    cells.append(
        f'<mxCell id="{id}" value="{esc(val)}" style="{style}" vertex="1" parent="{parent}">'
        f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
    )
    return id


def edge(style, src=None, tgt=None, points=(), sp=None, tp=None, label=""):
    id = new_id()
    s = f' source="{src}"' if src else ""
    t = f' target="{tgt}"' if tgt else ""
    g = '<mxGeometry relative="1" as="geometry">'
    if sp:
        g += f'<mxPoint x="{sp[0]}" y="{sp[1]}" as="sourcePoint"/>'
    if tp:
        g += f'<mxPoint x="{tp[0]}" y="{tp[1]}" as="targetPoint"/>'
    if points:
        g += (
            '<Array as="points">'
            + "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in points)
            + "</Array>"
        )
    g += "</mxGeometry>"
    cells.append(
        f'<mxCell id="{id}" value="{esc(label)}" style="{style}" edge="1" parent="1"{s}{t}>{g}</mxCell>'
    )
    return id


# net colours (match old reference: red 5V, orange 3V3, black GND, blue mic I2S, green amp I2S, purple UART, teal I2C)
C = {
    "v5": "#d62728",
    "v33": "#e07b00",
    "gnd": "#000000",
    "i2s_mic": "#1f77b4",
    "i2s_spk": "#2ca02c",
    "uart": "#9467bd",
    "i2c": "#0e9aa7",
    "spk": "#8c564b",
    "led": "#c9a200",
    "btn": "#555555",
    "nc": "#999999",
}


def wire(color, **kw):
    style = (
        f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=none;startArrow=none;"
        f"strokeWidth=2.5;jumpStyle=arc;jumpSize=8;strokeColor={color};fontSize=10;"
    )
    return edge(style, **kw)


def dot(x, y, color, r=4):
    return vertex(
        "",
        f"ellipse;fillColor={color};strokeColor={color};",
        x - r,
        y - r,
        2 * r,
        2 * r,
    )


BOARD = (
    "rounded=1;arcSize=8;whiteSpace=wrap;html=1;fillColor=#f2f2f2;strokeColor=#333333;strokeWidth=2;"
    "verticalAlign=top;fontStyle=1;fontSize=13;container=1;pointerEvents=0;spacingTop=2;"
)
LBL = "text;html=1;fontSize=12;verticalAlign=middle;fontFamily=Helvetica;"
PADR = 6


def board(title, x, y, w, h):
    return vertex(title, BOARD, x, y, w, h)


def pin(parent, label, side, py, bw, color, nc=False):
    """Pad circle on the board edge + label inside. side 'l' or 'r'. py = y relative to parent. Returns pad id."""
    st = f"ellipse;fillColor=#ffffff;strokeColor={color};strokeWidth=2.5;"
    if nc:
        st = (
            f"ellipse;fillColor=#ffffff;strokeColor={C['nc']};strokeWidth=1.5;dashed=1;"
        )
    if side == "l":
        pad = vertex("", st, -PADR, py - PADR, 2 * PADR, 2 * PADR, parent=parent)
        vertex(
            label,
            LBL + "align=left;" + ("fontColor=#888888;" if nc else ""),
            PADR + 4,
            py - 10,
            130,
            20,
            parent=parent,
        )
    else:
        pad = vertex("", st, bw - PADR, py - PADR, 2 * PADR, 2 * PADR, parent=parent)
        vertex(
            label,
            LBL + "align=right;" + ("fontColor=#888888;" if nc else ""),
            bw - PADR - 134,
            py - 10,
            130,
            20,
            parent=parent,
        )
    return pad


# ---------------- power buses ----------------
Y5, Y33, YG = 60, 90, 1120
X0, X1 = 40, 1500
BUS = (
    "edgeStyle=none;html=1;endArrow=none;startArrow=none;strokeWidth=3;strokeColor={c};"
)
edge(BUS.format(c=C["v5"]), sp=(X0, Y5), tp=(X1, Y5))
edge(BUS.format(c=C["v33"]), sp=(X0, Y33), tp=(X1, Y33))
edge(BUS.format(c=C["gnd"]), sp=(X0, YG), tp=(X1, YG))
TXT = (
    "text;html=1;align=left;verticalAlign=middle;fontSize=12;fontStyle=1;fontColor={c};"
)
vertex(
    "5 V bus = USB-C VBUS, taken from the ESP32 5V pin",
    TXT.format(c=C["v5"]),
    X0,
    Y5 - 26,
    400,
    20,
)
vertex(
    "3.3 V bus = ESP32 on-board regulator (3V3 pin)",
    TXT.format(c=C["v33"]),
    X0 + 130,
    Y33 - 26,
    320,
    20,
)
vertex("GND bus (common ground)", TXT.format(c=C["gnd"]), X0, YG + 4, 300, 20)


def tap(pad, side, rail_x, py, bus_y, color):
    exit_ = "exitX=0;exitY=0.5;" if side == "l" else "exitX=1;exitY=0.5;"
    wire(color + ";" + exit_, src=pad, points=[(rail_x, py)], tp=(rail_x, bus_y))
    dot(rail_x, bus_y, color)


# ---------------- ESP32-S3 SuperMini (board drawing) ----------------
EX, EY, EW, EH = 560, 200, 260, 720
esp = board("", EX, EY, EW, EH)
# antenna block with meander
vertex(
    "",
    "rounded=1;arcSize=20;fillColor=#3a3a3a;strokeColor=#222222;",
    60,
    10,
    140,
    44,
    parent=esp,
)
mx = 70
edge(
    "edgeStyle=none;rounded=0;endArrow=none;strokeColor=#bdbdbd;strokeWidth=3;",
    sp=(EX + mx, EY + 44),
    tp=(EX + mx + 120, EY + 44),
    points=[
        (EX + mx + d, EY + (20 if i % 4 in (1, 2) else 44))
        for i, d in enumerate(range(0, 121, 10))
    ],
)
vertex(
    "ESP32-S3 SuperMini",
    LBL + "fontStyle=1;fontSize=14;align=center;",
    20,
    56,
    220,
    22,
    parent=esp,
)
vertex(
    "4 MB flash / 2 MB PSRAM",
    LBL + "fontSize=11;align=center;fontColor=#555555;",
    20,
    76,
    220,
    18,
    parent=esp,
)
# chip, buttons, USB-C
vertex(
    "", "rounded=0;fillColor=#2b2b2b;strokeColor=#111111;", 40, 390, 50, 50, parent=esp
)
vertex(
    "",
    "rounded=1;arcSize=30;fillColor=#5a5a5a;strokeColor=#333333;",
    35,
    420,
    60,
    8,
    parent=esp,
)  # decorative pad row
vertex(
    "",
    "rounded=1;arcSize=50;fillColor=#9e9e9e;strokeColor=#333333;",
    50,
    EH - 42,
    24,
    24,
    parent=esp,
)
vertex(
    "",
    "rounded=1;arcSize=50;fillColor=#9e9e9e;strokeColor=#333333;",
    EW - 74,
    EH - 42,
    24,
    24,
    parent=esp,
)
vertex("BOOT", LBL + "fontSize=9;align=center;", 38, EH - 58, 48, 14, parent=esp)
vertex("RST", LBL + "fontSize=9;align=center;", EW - 86, EH - 58, 48, 14, parent=esp)
vertex(
    "",
    "rounded=1;arcSize=50;fillColor=#c8c8c8;strokeColor=#333333;strokeWidth=2;",
    EW // 2 - 30,
    EH - 44,
    60,
    30,
    parent=esp,
)
vertex(
    "USB-C: sole power input (5 V) + USB-serial-JTAG",
    LBL + "fontSize=10;align=left;fontColor=#555555;whiteSpace=wrap;",
    EW // 2 + 16,
    EH + 4,
    200,
    30,
    parent=esp,
)
edge(
    f"edgeStyle=none;html=1;endArrow=block;endFill=1;strokeWidth=3;strokeColor={C['v5']};",
    sp=(EX + EW // 2, EY + EH + 90),
    tp=(EX + EW // 2, EY + EH + 2),
)
vertex(
    "USB-C PSU / phone charger\n5 V, 2 A or more",
    LBL + "fontSize=11;fontStyle=1;align=center;whiteSpace=wrap;",
    EX + EW // 2 - 90,
    EY + EH + 92,
    180,
    34,
)
# power pins (top-ish, left / right edges)
p5 = pin(esp, "5V", "l", 110, EW, C["v5"])
p33 = pin(esp, "3V3", "l", 140, EW, C["v33"])
pg = pin(esp, "GND", "l", 660, EW, C["gnd"])
wire(
    C["v5"] + ";exitX=0;exitY=0.5;",
    src=p5,
    points=[(EX - 40, EY + 110)],
    tp=(EX - 40, Y5),
)
dot(EX - 40, Y5, C["v5"])
wire(
    C["v33"] + ";exitX=0;exitY=0.5;",
    src=p33,
    points=[(EX - 20, EY + 140)],
    tp=(EX - 20, Y33),
)
dot(EX - 20, Y33, C["v33"])
wire(
    C["gnd"] + ";exitX=0;exitY=0.5;",
    src=pg,
    points=[(EX - 40, EY + 660)],
    tp=(EX - 40, YG),
)
dot(EX - 40, YG, C["gnd"])

L = {"GPIO4  (WS)": 400, "GPIO5  (SCK)": 430, "GPIO6  (SD)": 460}
R = {
    "GPIO1  (SDA)": 340,
    "GPIO2  (SCL)": 370,
    "GPIO8  (LRCLK)": 460,
    "GPIO9  (BCLK)": 490,
    "GPIO10  (DIN)": 520,
    "GPIO7  (AMP SD)": 590,
    "GPIO11  (LED)": 620,
    "GPIO3  (BTN)": 650,
    "GPIO12  (TX)": 760,
    "GPIO13  (RX)": 790,
}
lp = {k: pin(esp, k, "l", y - EY, EW, C["i2s_mic"]) for k, y in L.items()}
rcol = {
    "GPIO1": "i2c",
    "GPIO2": "i2c",
    "GPIO8": "i2s_spk",
    "GPIO9": "i2s_spk",
    "GPIO10": "i2s_spk",
    "GPIO7": "i2s_spk",
    "GPIO11": "led",
    "GPIO3": "btn",
    "GPIO12": "uart",
    "GPIO13": "uart",
}
rp = {k: pin(esp, k, "r", y - EY, EW, C[rcol[k.split()[0]]]) for k, y in R.items()}
# unused pads for realism (grey)
for yy in (560,):
    pin(esp, "", "r", yy - EY, EW, C["nc"], nc=True)
for yy in (560, 590, 620, 650):
    pin(esp, "", "l", yy - EY, EW, C["nc"], nc=True)

# ---------------- microphones ----------------
MW = 240


def mic(title, x, y, sig_order, sig_y, strap):
    m = board("", x, y, MW, 200)
    vertex(
        title, LBL + "fontStyle=1;fontSize=13;align=left;", 0, -26, 320, 22, parent=m
    )
    vertex(
        "",
        "ellipse;fillColor=#2b2b2b;strokeColor=#111111;strokeWidth=3;",
        100,
        112,
        76,
        76,
        parent=m,
    )  # capsule
    vertex(
        "", "ellipse;fillColor=#444444;strokeColor=none;", 125, 137, 26, 26, parent=m
    )
    sig = {
        n: pin(m, n, "r", sy - y, MW, C["i2s_mic"]) for n, sy in zip(sig_order, sig_y)
    }
    vdd = pin(m, "VDD", "l", 40, MW, C["v33"])
    gnd = pin(m, "GND", "l", 70, MW, C["gnd"])
    lr = pin(m, "L/R", "l", 130, MW, C["v33"] if "3V3" in strap else C["gnd"])
    vertex(
        strap,
        LBL + "fontSize=10;fontColor=#555555;align=left;",
        8,
        146,
        90,
        16,
        parent=m,
    )
    return m, sig, vdd, gnd, lr


BX = {"WS": 470, "SCK": 440, "SD": 410}
mA, sA, vA, gA, lrA = mic(
    "INMP441 - Mic A (left channel)",
    100,
    140,
    ["WS", "SCK", "SD"],
    [180, 210, 240],
    "strap to GND",
)
mB, sB, vB, gB, lrB = mic(
    "INMP441 - Mic B (right channel)",
    100,
    560,
    ["SD", "SCK", "WS"],
    [600, 630, 660],
    "strap to 3V3",
)
mic_y = {"WS": (180, 660), "SCK": (210, 630), "SD": (240, 600)}
for k, esp_pin in lp.items():
    sig = k.split()[-1].strip("()")
    y = L[k]
    bx = BX[sig]
    d = dot(bx, y, C["i2s_mic"])
    wire(C["i2s_mic"] + ";exitX=0;exitY=0.5;", src=esp_pin, tgt=d)
    wire(
        C["i2s_mic"] + ";exitX=0.5;exitY=0;entryX=1;entryY=0.5;",
        src=d,
        tgt=sA[sig],
        points=[(bx, mic_y[sig][0])],
    )
    wire(
        C["i2s_mic"] + ";exitX=0.5;exitY=1;entryX=1;entryY=0.5;",
        src=d,
        tgt=sB[sig],
        points=[(bx, mic_y[sig][1])],
    )
for vdd, gnd, lr, by, strap_to in [
    (vA, gA, lrA, 140, "gnd"),
    (vB, gB, lrB, 560, "v33"),
]:
    tap(vdd, "l", 80, by + 40, Y33, C["v33"])
    tap(gnd, "l", 60, by + 70, YG, C["gnd"])
    if strap_to == "gnd":
        wire(
            C["gnd"] + ";exitX=0;exitY=0.5;",
            src=lr,
            points=[(60, by + 130)],
            tp=(60, by + 70),
        )
        dot(60, by + 70, C["gnd"])
    else:
        wire(
            C["v33"] + ";exitX=0;exitY=0.5;",
            src=lr,
            points=[(80, by + 130)],
            tp=(80, by + 40),
        )
        dot(80, by + 40, C["v33"])

# ---------------- right side modules ----------------
RX_ = 1000
RW = 260
R5, R33, RG = 1430, 1450, 1470


def right_board(title, y, h):
    b = board("", RX_, y, RW, h)
    vertex(
        title, LBL + "fontStyle=1;fontSize=13;align=left;", 0, -26, 360, 22, parent=b
    )
    return b


def sig(color, a, b):
    wire(color + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;", src=a, tgt=b)


env = right_board("AHT20 + BMP280 (I2C, 0x38 / 0x76)", 250, 140)
e_sda = pin(env, "SDA", "l", 90, RW, C["i2c"])
e_scl = pin(env, "SCL", "l", 120, RW, C["i2c"])
e_vdd = pin(env, "VDD", "r", 90, RW, C["v33"])
e_gnd = pin(env, "GND", "r", 120, RW, C["gnd"])
sig(C["i2c"], rp["GPIO1  (SDA)"], e_sda)
sig(C["i2c"], rp["GPIO2  (SCL)"], e_scl)
tap(e_vdd, "r", R33, 340, Y33, C["v33"])
tap(e_gnd, "r", RG, 370, YG, C["gnd"])

amp = right_board("MAX98357A I2S amplifier", 420, 240)
a_lrc = pin(amp, "LRCLK", "l", 40, RW, C["i2s_spk"])
a_bclk = pin(amp, "BCLK", "l", 70, RW, C["i2s_spk"])
a_din = pin(amp, "DIN", "l", 100, RW, C["i2s_spk"])
pin(amp, "GAIN   n/c (9 dB)", "l", 140, RW, C["nc"], nc=True)
a_sd = pin(amp, "SD (enable)", "l", 170, RW, C["i2s_spk"])
a_vin = pin(amp, "Vin", "r", 40, RW, C["v5"])
a_gnd = pin(amp, "GND", "r", 200, RW, C["gnd"])
a_p = pin(amp, "SPK +", "r", 120, RW, C["spk"])
a_m = pin(amp, "SPK -", "r", 150, RW, C["spk"])
sig(C["i2s_spk"], rp["GPIO8  (LRCLK)"], a_lrc)
sig(C["i2s_spk"], rp["GPIO9  (BCLK)"], a_bclk)
sig(C["i2s_spk"], rp["GPIO10  (DIN)"], a_din)
sig(C["i2s_spk"], rp["GPIO7  (AMP SD)"], a_sd)
tap(a_vin, "r", R5, 460, Y5, C["v5"])
tap(a_gnd, "r", RG, 620, YG, C["gnd"])
# loudspeaker symbol
spk = vertex(
    "",
    "shape=mxgraph.electrical.electro-mechanical.loudspeaker;html=1;fillColor=#333333;strokeColor=#111111;strokeWidth=2;",
    1310,
    505,
    40,
    80,
)
vertex(
    "3 W 8 ohm speaker\n(JST-PH 2.0)",
    LBL + "fontSize=11;align=center;whiteSpace=wrap;",
    1270,
    590,
    120,
    34,
)
wire(C["spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.35;", src=a_p, tgt=spk)
wire(C["spk"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.65;", src=a_m, tgt=spk)

rad = right_board("HLK-LD2410C mmWave radar (UART 256000 8N1)", 690, 140)
r_rx = pin(rad, "RX", "l", 70, RW, C["uart"])
r_tx = pin(rad, "TX", "l", 100, RW, C["uart"])
r_vcc = pin(rad, "5V", "r", 70, RW, C["v5"])
r_gnd = pin(rad, "GND", "r", 100, RW, C["gnd"])
sig(C["uart"], rp["GPIO12  (TX)"], r_rx)
sig(C["uart"], rp["GPIO13  (RX)"], r_tx)
tap(r_vcc, "r", R5, 760, Y5, C["v5"])
tap(r_gnd, "r", RG, 790, YG, C["gnd"])

# ---------------- front panel: LED + button ----------------
fp = right_board("Front panel", 880, 110)
fp_led = pin(fp, "LED +  (330 ohm)", "l", 40, RW, C["led"])
fp_btn = pin(fp, "BTN", "l", 70, RW, C["btn"])
fp_gnd = pin(fp, "GND", "r", 55, RW, C["gnd"])
vertex(
    "",
    "shape=mxgraph.electrical.opto_electronics.led_1;html=1;strokeColor=#000000;fillColor=#c9a200;rotation=0;",
    RX_ + 150,
    880 + 26,
    40,
    24,
)
vertex(
    "",
    "shape=mxgraph.electrical.electro-mechanical.pushbuttonMakeSwitch2;elSwitchState=1;html=1;strokeColor=#000000;",
    RX_ + 140,
    880 + 58,
    60,
    28,
)
vertex("330 R", LBL + "fontSize=9;align=center;", RX_ + 145, 880 + 4, 50, 14)
# LED and button wires: ESP GPIO11 -> LED (through resistor), GPIO3 -> BTN, other legs to panel GND -> bus
wire(
    C["led"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;",
    src=rp["GPIO11  (LED)"],
    tgt=fp_led,
    points=[(940, 620), (940, 920)],
)
wire(
    C["btn"] + ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;",
    src=rp["GPIO3  (BTN)"],
    tgt=fp_btn,
    points=[(960, 650), (960, 950)],
)
tap(fp_gnd, "r", RG, 935, YG, C["gnd"])

# ---------------- title, legend, notes ----------------
vertex(
    "HA voice + presence node - wiring (voice-presence-s3-4mb.yaml)",
    "text;html=1;fontSize=18;fontStyle=1;align=left;",
    X0,
    0,
    800,
    30,
)
leg = vertex(
    "Legend",
    "rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#666666;verticalAlign=top;fontStyle=1;",
    X0,
    780,
    200,
    30 + 20 * 10,
)
rows = [
    ("5 V", "v5"),
    ("3.3 V", "v33"),
    ("GND", "gnd"),
    ("I2S mic bus (shared)", "i2s_mic"),
    ("I2S speaker", "i2s_spk"),
    ("UART radar", "uart"),
    ("I2C sensors", "i2c"),
    ("Speaker", "spk"),
    ("Status LED", "led"),
    ("Button", "btn"),
]
for i, (name, k) in enumerate(rows):
    vertex(
        "",
        f"rounded=0;html=1;fillColor={C[k]};strokeColor={C[k]};",
        10,
        34 + 20 * i,
        30,
        6,
        parent=leg,
    )
    vertex(
        name,
        "text;html=1;align=left;verticalAlign=middle;fontSize=11;",
        50,
        27 + 20 * i,
        150,
        20,
        parent=leg,
    )
vertex(
    "<b>Notes</b><br>"
    "1. Both mics share WS/SCK/SD; dots = wire junctions.<br>"
    "2. Mic A L/R strapped to GND = left slot, Mic B L/R to 3V3 = right slot.<br>"
    "3. MAX98357A Vin and LD2410C 5V on 5 V; mics and env sensor on 3.3 V.<br>"
    "4. GAIN floating = 9 dB. SD driven by GPIO7: high = amp on (mono mix), low = shutdown between replies.<br>"
    "5. ESP32 GPIO12 (TX) feeds radar RX; radar TX returns on GPIO13 (RX).<br>"
    "6. Front button GPIO3 to GND: short press = start/stop Assist, hold 1.5 s = toggle wake word. GPIO0 BOOT button does the same short press.<br>"
    "7. Status LED on GPIO11 via 330 ohm: solid = listening, fast pulse = thinking, slow pulse = replying, strobe = error, dim = wake word off.<br>"
    "8. Whole node powered from the ESP32 USB-C port only; VBUS reaches the 5V pin, the on-board LDO makes 3.3 V. Budget for amp peaks with a 2 A supply.",
    "text;html=1;align=left;verticalAlign=top;fontSize=11;whiteSpace=wrap;spacing=6;"
    "rounded=0;strokeColor=#666666;fillColor=#ffffff;",
    260,
    780,
    230,
    290,
)

xml = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="drawio" version="26.0.0"><diagram name="wiring">'
    '<mxGraphModel grid="1" gridSize="10" page="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
    + "".join(cells)
    + "</root></mxGraphModel></diagram></mxfile>\n"
)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wiring.drawio")
with open(out, "w", encoding="utf-8") as destination:
    destination.write(xml)
print(out, len(cells), "cells")
