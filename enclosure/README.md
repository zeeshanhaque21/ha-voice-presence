# Voice + Presence Enclosure

Blender MCP-maintained enclosure for the purchased Home Assistant voice + presence satellite parts:

- Type-C ESP32-S3 SuperMini (ESP32-S3FH4R2), ASIN B0GS283V6F
- HLK-LD2410C 24 GHz radar
- Teyleten Robot MAX98357 I2S amplifier breakout
- Two round INMP441 I2S microphone breakouts
- DWEII 3 W, 8 ohm, JST-PH2.0 enclosed speaker
- eXinko AHT20+BMP280 temperature, humidity, and pressure module, AliExpress item 3256806546750874

## Artifacts

- `voice_presence_enclosure.blend` - editable Blender 5.2 model, all components placed
- `build_enclosure.py` - legacy procedural generator for the pre-MCP revision, not the current source of truth
- `inspect_scene.py`, `probe_overlap.py`, `probe_capture.py`, and `probe_mic_path.py` - legacy diagnostics retained for reference
- `verify_stl.py` - parses the exported STLs directly and gates them for printing
- `diagnose_stl.py` - locates over-used edges in an STL by coordinate, for when `verify_stl.py` fails
- `exports/body.stl` - printable tub, oriented open side up
- `exports/lid.stl` - printable L shaped lid, already turned over ready for the bed
- `renders/assembly.png` - exploded three-quarter view
- `renders/plan.png` - orthographic plan, lid hidden
- `renders/rear.png` - orthographic rear elevation, lid hidden; this is the service view
- `renders/front.png` - orthographic front elevation

The `.blend` file is the current source of truth and is edited through Blender MCP.
Do not rebuild it with `build_enclosure.py`, because that script predates the AHT20 and the consolidated component objects.

Open interactively:

```bash
blender voice_presence_enclosure.blend
```

## Working in Blender

The scene has 14 objects split into three collections.
Each purchased assembly is one mesh object rather than separate PCB, pad, pin, and package objects.

- `Enclosure` - `BODY_PRINT` and `LID_PRINT`
- `Components` - speaker, radar, amplifier, ESP32-S3, two microphones, and AHT20+BMP280
- `Presentation` - camera, lights, and ground plane

Scene units are metric with a unit scale of 0.001, so Blender's N-panel reports millimetres directly.

## Current design

- Outside: 116 x 32 x 46 mm
- Wall, floor, and lid: 2.4 mm
- Speaker centred on the front behind a seven-slot grille, trapped by C section channels and two floor seats, spanning z = 11.5 to 42.5 mm
- MAX98357 and ESP32-S3 SuperMini flat on the floor *underneath* the speaker, in slide-in pockets
- LD2410C on the front right behind an intact 1.15 mm RF window, in a slide-down C section channel with return lips and a bottom stop
- AHT20+BMP280 on the front left in a slide-down channel, 16.4 x 16.0 x 3 mm, facing three direct-air vents
- Two INMP441s under the lid, 55 mm apart, with their bottom ports aligned to two 3.2 mm top holes
- Each microphone slides forward into a C channel and seats against the rear panel; a one-sided detent prevents a straight pull-out
- ESP32-S3 USB-C faces the rear and sits flush with the lid's rear panel, which carries the aperture
- L shaped lid: top plate and the entire rear face are one printed part, held by four M2 screws
- Two of those screws go through the top face at y = 1.0, and two go through the USB face at z = 9 mm
- Outer vertical corners are R = 4 mm fillets
- The assembled top outer edge and the USB face top and bottom edges share R = 4 mm spanning cylinders cut through both lid and body
- Ventilation through the lid top and the rear panel

### Why it shrank

The previous revision was 118 x 48 x 44 mm (249,216 mm3).
It is now 116 x 32 x 46 mm (170,752 mm3), a 31% reduction in envelope volume and a 34% reduction in footprint.

Nearly all of that came from one change: the boards no longer sit *behind* the speaker, they sit *under* it.
The speaker is only 31 mm tall in a box that has to be at least 36 mm tall anyway, so the floor beneath it was dead volume, while the 18 mm of depth the boards used to occupy behind it forced the box to 48 mm deep.
Depth is now set by the speaker's own 16 mm plus wiring room, not by board footprints.

It is a slimmer slab rather than a squat box, which is why the height went up by 2 mm while everything else came down.

## Screwless retention

No component is fastened.
Every part slides into a captive feature and the closed lid is what retains it.
The four lid screws are the only fasteners in the whole assembly.

| Part | How it goes in | What holds it |
|---|---|---|
| Speaker | drops down two C section channels that trap its flange, lands on two floor seats | channels in X and Y; seats and lid posts in Z |
| Radar | drops down a C section channel onto a bottom stop | channel guides and return lips; lid post in Z |
| AHT20+BMP280 | drops down the front-left channel onto a bottom stop | left side wall and right return lip; wall datum and bottom stop |
| Microphones | slide rearward into two lid C channels | channel rails and triangular lips in X/Z; rear panel and one-sided detent in Y |
| Boards | slide forward from the open rear under retaining lips | pocket walls and lips; lid rear panel (ESP) or triangular lid gusset (amp) |

The microphone detents do not require a flexing cantilever.
The 14.7 mm channel narrows to 14.2 mm at one side around a 14.0 mm disc.
A 0.2 mm nudge toward the enclosure centre clears the latch, after which the disc slides straight out; a straight pull remains captured after 0.6 mm.

**Prefer a channel lip to a lid feature where the part allows it.**
The radar first shipped with plain side ribs and no return lip, and was held against its window by a tongue on the lid instead.
That was a mistake dressed up as a decision: the radar is rectangular and enters from above, so a return lip costs nothing at assembly time and holds the board over its full height rather than at one point near the top.
The round microphone discs now avoid lid-side posts entirely by sliding in-plane through C channels moulded into the lid.

### Lid screws: two on the top, two on the USB face

Four M2 screws still hold the L-lid, but they are no longer all on the top plate.

The forward pair stays on the top face at y = 1.0, x = ±53.5 mm, clear of both lid-mounted microphone pockets.
Those two stop the top plate cantilevering forward and releasing the speaker posts, which engage by only 1.9 mm.

The rear pair goes through the USB face, which is the lid's rear panel, at x = ±47.0 mm, z = 9 mm.
Those centres sit inboard of the panel side edge, which pulls inward to about x = ±50.3 at that height, so the 6.4 mm counterbores stay complete circles instead of being clipped at the corners.
Heads sit in 6.4 mm counterbores on the outer panel.
The screws pass along Y into floor-tied bosses at about y = 10.7 mm, z = 7.6 mm, with about 5.4 mm of thread engagement, clear of the USB cutout, rear vents, and the ESP32 pocket.

Screws only on the USB face would leave the top plate free to lift at the front.
Screws only on the top would keep the old four-up layout the rear panel does not need.
The split puts clamp load on both legs of the L.

A Y-axis screw in an upright-printed body still loads layer bonds more than a Z-axis boss does.
The rear bosses overlap the side walls rather than sitting tangent to them, and they are only the secondary pair.
Use M2x8 or M2x10; stack is 2.4 mm panel plus about 5.5 mm of thread.

### The lid is L shaped

The top plate and the whole rear face are a single printed part.
Removing four screws opens two adjacent faces at once, so the floor boards are reached from behind rather than down a 27 mm slot past the overhanging speaker.
The body is therefore a tub: front wall, two side walls, floor.

The rear panel drops between the side walls, which locates it in X, and runs to the underside of the box so the back is flush with no seam along the bottom edge.
The lid's register lip is extended rearward to meet the panel so the two form one continuous section.

Print the lid with its outer top face on the bed.
The retention posts, microphone rails, triangular amplifier gusset, and rear panel then all grow upwards.
The microphone return lips are triangular in section, and the amplifier stop rises from the rear panel at less than 45 degrees, so neither creates a horizontal ceiling requiring support.

## Interference and capture checks

The current scene is checked directly through Blender MCP because its consolidated component names no longer match the legacy probe scripts.
The AHT20+BMP280 has 0.30 mm clearance to the left inner wall, a right-side return lip, and a bottom stop.
The cavity above the stop is open, so the board drops in from the top with the lid off.
`BODY_PRINT` reports zero non-manifold edges and zero loose vertices in Blender.
The current `body.stl` and `lid.stl` both pass `verify_stl.py`.

Zero interference only proves that parts fit.
It says nothing about whether they are held, which is the whole claim of a screwless design.
The AHT20+BMP280 rails, return lip, and bottom stop block lateral, inward, and downward escape.
Some free travel is expected and harmless.

Retention and assembly pull against each other, so the same script then checks the reverse: with the lid off, can each part still get in?
Every lip that captures a part is a candidate for blocking it during installation.
Both microphones clear their full 14.8 mm slide path after the intentional 0.2 mm lateral nudge that clears the one-sided detent.

**Group results do not name the culprit.**
The first dual-microphone result was a whole-group measurement and stopped after 2.1 mm.
`probe_mic_path.py` identified both PCBs as the only colliding meshes while both MEMS cans and all twelve pins cleared 16 mm.
The PCB had been modelled exactly coplanar with the lid underside: it passed while the acoustic hole relieved the contact, then registered as interference once it slid away from the hole.
Adding a realistic 0.2 mm axial fit clearance cleared both paths.

Two measurement traps are worth knowing about, because both produced confident wrong answers here.

**Coplanar faces make volume meaningless.**
The lid seats on the body across several deliberately coincident faces, and a boolean over coincident faces returns zero-thickness sheets whose computed volume is arbitrary.
Intersecting body-with-lid reported 6,718 mm3; intersecting lid-with-body on the same geometry reported 0.002 mm3.
The check now lifts the lid 0.1 mm off its seat first, so only genuine collisions survive.

**Do not infer a direction you can state.**
`probe_overlap.py` originally worked out which wall the USB-C faced from the socket's coordinates.
That picks the wrong wall whenever the board sits near a corner, and it silently probed solid plastic and reported a false obstruction.
The plug axis is now declared, with an assertion that the socket really is presented to that wall.

**Derive a face once.**
The radar now seats on the inner wall shoulder around its narrowed RF window.
`radar_rear_y()` is the single source of truth for the PCB, channel lips, and window depth.

**A mesh check on the object is not a check on the file.**
Both parts report zero non-manifold edges as Blender objects while an exported
STL can still be unfit to slice, because triangulation and the writer sit
between the two.
Do not verify an export by importing it back into Blender either: the importer
welds vertices by proximity, and welding fuses surfaces that merely pass close
to each other, inventing faults that are not in the file.
That round trip claimed 35 non-manifold edges and 11 zero-area faces on parts
that were in fact sound.
`verify_stl.py` parses the binary STL and pairs edges on exact float32 equality
instead, which needs no tolerance: a mesh written from one solid emits identical
bits for a shared corner, and a closed surface uses every edge exactly twice.

**A bevelled cutter must clear the surface it exits by more than its radius.**
The ten lid vents were cut by boxes with a 0.6 mm corner bevel spanning
z = 44.0 to 50.4, while the lid's underside sits at z = 44.4.
The cutter's rounded bottom edge therefore straddled the plane where it broke
through, so each hole was cut by a curved surface grazing that plane rather than
by a straight wall, leaving about seven edges per vent shared by more than two
faces.
Deepening the cutter fixed all 70 at once.

Worth recording how that was found, because two guesses came first and both were
wrong: cleaning up the mesh moved the count from 48 to 70, and deleting the lid's
bevel modifier left 72.
Printing the coordinates of the bad edges settled it in one run - every one sat
at exactly z = 4.00 in the exported frame, which is the underside plane, grouped
in ten clusters on the vent corners.
Locating the fault beat reasoning about it.

**Check that a modifier does what it claims.**
The lid carried a 0.6 mm three-segment angle-limited bevel that achieved nothing.
It took the part from 778 faces to 8266, and welding at 1e-4 mm collapsed it back
to 777: clamping had reduced the width to nothing on nearly every edge, because
the mesh is the output of many booleans and full of very short edges, so the
modifier only contributed around 7500 degenerate slivers.
It has been removed.
Outer rounding is done with targeted boolean cutters instead: R = 4 mm quarter-rounds on the four vertical corners and on the bed-facing bottom perimeter, and R = 4 mm spanning cylinders on the assembled top edge and on the USB face top and bottom edges.
A spanning fillet is one cutter duplicated and differenced from both `LID_PRINT` and `BODY_PRINT`, because the lid top plate is only 2.4 mm thick and a full R = 4 round cannot live in that thickness alone.
Do not put a Bevel modifier on either finished shell.
Do not re-triangulate or weld the finished shells on export: the live meshes are already clean, and a second pass can invent coplanar slivers at the rear-top seam.

**Tangency breaks manifoldness.**
A boss whose radius lands exactly on a wall's inner face, or a rail whose outer face is exactly tangent to a boss, unions into a knife edge.
Bosses now overlap the walls they attach to, and board rails run *under* the board footprint rather than outside it.

`probe_overlap.py` sweeps a 13 x 8 mm cable overmold envelope from the socket face out through the shell and reports blocking volume.
It now reports zero blocking volume from both parts, with the socket 0.04 mm from the panel's inner face.

Re-run all four checks after any change to `CONFIG`, and `verify_stl.py` before
every print.

## Dimension confidence

Confirmed from published documentation or listings:

- Speaker: 70 x 31 x 16 mm; mounting centres 63 x 24 mm (unused; channels grip the flange instead)
- LD2410C: 16 x 22 mm
- MAX98357 breakout: 20 x 18 mm
- INMP441 breakout: 14 mm diameter round board, bottom acoustic port
- ESP32-S3 SuperMini: 22.52 x 18 mm
- AHT20+BMP280: 16.4 x 16.0 x 3 mm from the listing dimension photo and spec `16*16*3mm`; 4-pin 2.54 mm header along one edge

Provisional until the delivered parts can be measured:

- PCB thicknesses, taken as 1.0 to 1.2 mm
- Assembled stack heights including any soldered headers
- Speaker flange thickness, taken as 2.2 mm; the channels grip it
- Where the speaker's JST lead actually exits; it is modelled leaving the rear of the can, and there are only 1.9 mm above the speaker, so nothing may sit on top of it
- Speaker rear-cavity profile, modelled as a plain box inside the 16 mm envelope

The tightest consequence of these estimates is the speaker's underside at z = 11.5 mm.
It clears the modelled board stacks by about 2 mm.
Measure the assembled height of the MAX98357 before printing, since that board sits directly beneath the speaker.

Measure the delivered AHT20+BMP280 and MAX98357 boards before printing.
Apply any dimensional corrections directly to `voice_presence_enclosure.blend` through Blender MCP.

## Trade-offs worth knowing

**The microphone mounts are rigid and share a 55 mm baseline.**
Both capsules face through the top lid and are symmetric about the enclosure centre.
The 55 mm spacing is within Espressif's recommended 40-65 mm range for a two-microphone array.
If speaker-borne vibration matters, add a thin foam gasket around each acoustic port without covering it.

**The speaker's weight is carried by the floor, not by the wall.**
The earlier design hung it on four M2 screws into the front wall.
The channels only locate it; two floor-standing seats under the flange take the load.
That removes both the cantilever and the need to hold the speaker while starting the first screw.

**The radar is datumed against the front wall without trapping its antenna.**
The RF recess is 13.5 mm wide, narrower than the 16 mm board, so side shoulders
define its Y position instead of allowing it to float into the 1.15 mm skin.
The first narrowed version also left a top shoulder; because the antenna projects
into the shallow recess, that shoulder caught it after 1.5 mm and prevented the
board sliding upward for service.
The recess now runs through the open top edge while preserving side and bottom
shoulders, and the verified upward service path is 12 mm.

**The ESP32 antenna points forward, under the speaker.**
The USB-C is at the opposite end of the board from the PCB antenna, and the USB has to face the rear panel, so the antenna necessarily faces the speaker.
It sits below the speaker rather than beside it, and mostly outboard of the speaker's magnet, but check WiFi RSSI once assembled before closing the box up.

## Printing

Both STLs are exported in print orientation and seated on z = 0, so they drop
straight onto the bed with no rotation.
That is deliberate: assembled, the lid sits above the body with its retention
posts hanging downwards, and that file dropped into a slicer stands the lid on
those posts.
Printed that way every post, tongue and rib becomes an unsupported overhang and
the mating faces come out rough, which is a quiet and expensive mistake.
Assembled coordinates stay in the `.blend`, which is what the inspection and
probe scripts read.

Gate the files before slicing:

```bash
python3 verify_stl.py
```

It needs no Blender and exits non-zero on any problem.
Current state, both parts: watertight, every edge paired exactly twice, seated
on z = 0, within a 220 x 220 x 250 mm bed.

| Part | Bed footprint | Height | Solid volume | PETG estimate |
|---|---|---|---|---|
| `body.stl` | 116.0 x 32.0 mm | 46.0 mm | 28.0 cm3 | about 20 g |
| `lid.stl` | 115.3 x 31.7 mm | 48.1 mm | 23.8 cm3 | about 17 g |

Mass is an estimate scaled from solid volume, not a slicer result; take the
slicer's number as authoritative.

Settings:

- PETG or PLA
- 0.20 mm layer height
- Four perimeters
- 20% gyroid infill
- No supports required in the exported orientations
- Print the body first and test-fit the speaker flange in its channels before
  committing to the lid, since the flange thickness is the one grip dimension
  still taken from a listing rather than measured

The radar channel carries 45 degree chamfers where it grows from the front wall.
The AHT20+BMP280 channel uses the same support-free wall-hung construction.
The left enclosure wall is the left rail; a right-side return lip and a bottom stop capture the 16.4 x 16.0 mm board.
Three vents and a shallow inner service groove face the AHT20 and BMP280 packages and keep about 1.15 mm of outer wall skin.
On the top-face-down lid, the microphone lips and MAX98357 stop are explicit
triangular prisms rather than horizontal shelves.

Keep metal and wiring away from the LD2410C antenna face.
