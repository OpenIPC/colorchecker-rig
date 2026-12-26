# Housing and chart stand

A two-part box for the sensor node that clamps to the left edge of a
ColorChecker Classic, plus feet that make the chart and box stand on a desk
leaning back 5°. The diffuser sits in the lid, 3 mm above the tallest part on
the sensor boards, behind a 36 x 20 mm window flared at 45°.

![Front view of the model](housing_stand_front.png)

Everything is generated from `housing.scad` (OpenSCAD). All dimensions are
named parameters at the top of the file.

## Parts to print

| File | Part | Count | Time, PLA at 0.2 mm | Weight |
|---|---|---|---|---|
| `housing_base.stl` | back half of the box, four posts with pegs for the perfboard, one wall open for the USB ports | 1 | 47 min | 26 g |
| `housing_lid.stl` | front half with the window, the diffuser pocket and the lip that lies on the chart's border | 1 | 54 min | 27 g |
| `housing_retainer.stl` | thin frame that presses the diffuser into the lid's pocket | 1 | 8 min | 0.5 g |
| `housing_clamp.stl` | bar behind the chart, pulled against the lid's lip by two screws | 1 | 20 min | 7 g |
| `housing_shoe.stl` | foot the box stands in; also carries the chart's corner | 1 | 52 min | 30 g |
| `housing_foot.stl` | slotted foot under the chart | 2 | 23 min each | 9 g each |

Printed on a 0.4 mm nozzle, 0.2 mm layers, no supports, in black PLA. The
STLs are already oriented for printing; do not let the slicer re-orient them.
Use a matte black filament: the box is in the camera's view.

To regenerate a part: `openscad -D 'part="lid"' -o housing_lid.stl housing.scad`
(`base`, `lid`, `retainer`, `clamp`, `shoe`, `foot`). Without `-D` the file
shows the whole assembly; `part="exploded"` pulls it apart.

## Print the gauges first

- `screw_coupon.stl` (12 min): five holes from 2.7 to 3.1 mm, smallest at the
  stepped end. Drive an M3 screw into each. The model uses the smallest hole
  that takes the screw with firm force (`m3_pilot`). On the reference printer
  holes came out 0.3 to 0.4 mm undersize and only 3.1 mm worked; the first
  base, modelled at 2.6 mm, could not be screwed together.
- `coupon.stl` (18 min): an open frame that drops onto the sensor side of
  your perfboard and checks the outline, the corner holes, the USB and
  antenna overhang before you print the box.

## Assembly

1. Cut the PTFE sheet to 42 x 26 mm. Lay it in the pocket on the inside of
   the lid and press the retainer frame in on top. It holds by friction; if
   it does not, a drop of glue on the frame's corners, away from the window.
2. Set the perfboard on the base's four pegs, sensors up, USB ports at the
   open wall.
3. Put the lid on and drive four M3 x 12 screws into the corners. Stop when
   the lid seats: the thread is formed in plastic.
4. Slide the chart's left border between the lid's lip and the clamp bar and
   tighten the two clamp screws through the lid.
5. Stand the box in the shoe and push the two feet onto the chart's bottom
   edge, one near the middle and one at the far end.

Run the diffuser calibration (`docs/CALIBRATION.md`, step 2) before step 4 if
you can: it needs the lid taken off and put back once, which is six screws
later on.

## What the chart must look like

The lip covers 7 mm of the chart's left border and the feet 9 mm of its
bottom border, so nothing reaches the patches on a ColorChecker Classic card
(290 x 204 x 1.5 mm, 9 mm left border, 13 mm bottom border). For another
chart change `chart`, `chart_t` and `chart_border`; the model refuses to
build if the lip or a foot slot would reach the patches.

## About the reference build

The unit in the photograph was printed before a mistake in the export was
found: its lid and clamp are mirror images of the model, so its window sits
at the bottom of the box instead of the top and its USB opening lines up only
roughly. It works and its sensors read correctly. The files here are
corrected (the lid and clamp are now turned over for printing rather than
mirrored) but the corrected lid and clamp have not been printed; their fits
are the mirror image of the ones that were tested. Base, retainer, shoe and
feet are exactly as tested.
