// Housing and stand for the colour-checker sensor node, v3 (free-standing).
// The box stands upright on the desk beside the ColorChecker, sensor window facing
// the same way as the chart, and holds the chart's side edge. Printed parts:
//   base     - back half of the box (ESP32 side): four posts with pegs carry the
//              perfboard, one wall is open over the USB-C ports
//   lid      - front half with a window over both sensors; the diffuser sheet sits
//              in a pocket on its inside face; a lip along one long side lies on
//              the front of the chart's border
//   retainer - frame pressed into that pocket, clamping the sheet against the lid
//   clamp    - bar behind the chart, pulled against the lip by two M3 screws
//   shoe     - foot the box stands in; also carries the chart's corner
//   foot     - slotted foot under the chart; print two (middle and far end)
// Four M3 x 12 screws in the corners join lid and base and squeeze the perfboard
// between the base posts and the lid pillars. Lid + sheet + retainer come off as
// one piece and seat the same way every time.
//
// Box coordinates: perfboard frame, looking at the sensor side. y = 0 at the sensor
// end, x = 0 on the antenna side, x = W on the USB side, z = 0 at the perfboard's
// sensor-side surface, +z towards the light.
// World coordinates (stand, views): Z up, X to the right seen from the front,
// Y away from the viewer. The box stands on its far end: sensors at the top, USB
// opening on the left, chart to the right.

part = "assembly";   // base | lid | retainer | clamp | shoe | foot | assembly | exploded
ONLY = "";           // one component for the web viewer (see export_viewer.py)

/* [Perfboard and what is on it] (coupon v1 confirmed the XY numbers) */
W = 50;  L = 100;
pcb_t = 1.7;
hole_x = 2.7;  hole_y = 3.0;      // corner holes, about 2.3 mm wide
esp_y0 = 33.3;  esp_w = 27.7;     // ESP32 board across the far side
usb_out = 6.2;                    // USB-C shells beyond the edge at x = W
ant_out = 8.0;                    // antenna tip beyond the edge at x = 0
above = 5.0;                      // tallest part on the sensor side
below = 8.0;                      // lowest part on the ESP32 side (USB-C shells)
chip48 = [9.2, 25.2];             // TCS3448 chip centre
chip30 = [32.6, 18.9];            // TCS3530 chip centre

/* [Diffuser] */
ptfe_t = 0.5;                     // sheet thickness
ptfe = [42, 26];                  // cut the sheet to this size
ptfe_xy = [0, 9];                 // its corner nearest the origin
win = [3, 12, 39, 32];            // window over the sensors: x0, y0, x1, y1
diff_gap = 3.0;                   // sheet above the tallest sensor-side part

/* [Shell] */
wall = 2.0;
floor_t = 1.6;
lid_t = 2.0;
below_clear = 3.0;                // air under the ESP32 stack (cables, wire loops)
ant_clear = 1.5;                  // antenna tip to the wall
usb_clear = 0.6;                  // USB shells to the wall's inner face
end_clear = 0.4;                  // perfboard ends to the end walls
usb_margin = 0.5;                 // opening beyond the ESP32 board's edges

/* [Perfboard support] */
post_d = 6.0;
peg_d = 1.9;                      // peg into the board's corner hole
peg_h = 1.4;
pillar_d = 4.4;                   // lid pillar pressing on each corner; slim so the
                                  // one next to the TCS3530 board clears its corner

/* [Fasteners: M3 x 12, any head up to 6 mm wide] */
m3_clear = 3.4;
m3_pilot = 3.1;                   // screw forms its own thread; 3.1 chosen from screw_coupon (2.7-3.0 too tight as printed)
m3_head = 6.4;                    // counterbore
m3_len = 12;
m3_grip = 3.0;                    // lid material under the head
boss_d = 6.0;                     // base boss (limited by the gap beside the board)
lid_boss_d = 9.0;
boss_y = 4.2;                     // boss centres from each end of the cavity

/* [Chart and its clamp] */
chart = [290, 204];               // the user's ColorChecker, landscape: width, height (measured)
chart_t = 1.5;                    // its thickness (measured)
chart_border = [9, 13];           // plain border outside the patches: left, bottom (measured)
grip = 7.0;                       // how much of the chart's left border the lip covers
lip_len = 6.5 + 7.0;              // lid lip beyond the antenna-side wall: screw_zone + grip
screw_zone = 6.5;                 // part of that next to the wall, for the clamp screws
clamp_t = 8.0;                    // clamp bar thickness (thread for the screws)
pinch = 0.3;                      // how much tighter than the chart the jaw closes
clamp_screw_y = [22, 84];         // along the lip, from the sensor end

/* [Stand] */
tilt = 5;                         // degrees the chart and box lean back
foot_h = 12;                      // height of the feet: pockets are foot_h - foot_floor deep,
                                  // which must stay under the chart's bottom border
foot_floor = 3;                   // plastic under the box and the chart
foot_depth = [38, 52];            // in front of / behind the chart's front face
foot_w = 30;                      // width of a chart foot
foot_at = [0.52, 1.0];            // where the chart feet go, as a fraction of the chart's width
foot_inset = 12;                  // the last one's distance from the chart's far edge
fit = 0.35;                       // clearance of the pockets, per side
foot_plate = 4;                   // thickness of the foot outside the pocket walls
foot_wall = 3;                    // pocket wall thickness

/* [Retainer] */
ret_t = 1.6;
ret_clear = 0.2;
rib = 1.2;
bump = 0.25;

$fn = 48;
eps = 0.01;

// derived
z_pcb_bot = -pcb_t;
z_floor = z_pcb_bot - below - below_clear;
z_lid_in = above + diff_gap + ptfe_t;       // lid's inside face; sheet lies against it
z_top = z_lid_in + lid_t;
cx0 = -ant_out - ant_clear;  cx1 = W + usb_out + usb_clear;
cy0 = -end_clear;            cy1 = L + end_clear;
ox0 = cx0 - wall;  ox1 = cx1 + wall;  oy0 = cy0 - wall;  oy1 = cy1 + wall;
holes = [[hole_x, hole_y], [W - hole_x, hole_y], [hole_x, L - hole_y], [W - hole_x, L - hole_y]];
bx0 = cx0 + lid_boss_d / 2 - 0.2;           // antenna-side bosses: in the gap beside the board
bx1 = (W + cx1) / 2;                         // USB-side bosses: centred in the narrower gap
bosses = [[bx0, cy0 + boss_y], [bx1, cy0 + boss_y], [bx0, cy1 - boss_y], [bx1, cy1 - boss_y]];
pocket = [ptfe_xy[0] - 0.3, ptfe_xy[1] - 0.3, ptfe_xy[0] + ptfe[0] + 0.3, ptfe_xy[1] + ptfe[1] + 0.3];
chart_x1 = ox0 - screw_zone - 0.5;           // chart's edge inside the clamp (box frame)
z_head = m3_grip;                            // underside of the screw head, above the parting line

module box(x0, y0, z0, x1, y1, z1) translate([x0, y0, z0]) cube([x1 - x0, y1 - y0, z1 - z0]);

module shell_ring(z0, z1)
    difference() {
        box(ox0, oy0, z0, ox1, oy1, z1);
        box(cx0, cy0, z0 - eps, cx1, cy1, z1 + eps);
    }

module base() {
    difference() {
        union() {
            box(ox0, oy0, z_floor - floor_t, ox1, oy1, z_floor);
            shell_ring(z_floor - eps, 0);
            for (h = holes) {
                translate([h[0], h[1], z_floor - eps]) cylinder(d = post_d, h = z_pcb_bot - z_floor + eps);
                translate([h[0], h[1], z_pcb_bot - eps]) cylinder(d = peg_d, h = peg_h);
                box(h[0] - post_d / 2, h[1] < L / 2 ? cy0 - eps : h[1], z_floor - eps,
                    h[0] + post_d / 2, h[1] < L / 2 ? h[1] : cy1 + eps, z_pcb_bot);
            }
            for (b = bosses) {
                translate([b[0], b[1], z_floor - eps]) cylinder(d = boss_d, h = -z_floor + eps);
                box(b[0] - boss_d / 2, b[1] < L / 2 ? cy0 - eps : b[1], z_floor - eps,
                    b[0] + boss_d / 2, b[1] < L / 2 ? b[1] : cy1 + eps, 0);
            }
        }
        for (b = bosses) translate([b[0], b[1], z_head - m3_len - 1]) cylinder(d = m3_pilot, h = m3_len + 2);
        // open wall over both USB-C ports, down to the floor: the cable's moulded
        // plug has to pass the wall to seat fully
        box(cx1 - eps, esp_y0 - usb_margin, z_floor, ox1 + eps, esp_y0 + esp_w + usb_margin, eps);
    }
}

module window_cut() {
    hull() {
        box(win[0], win[1], z_lid_in - eps, win[2], win[3], z_lid_in);
        // 45 degree flare to the outside, so the edge shades less at low angles
        box(win[0] - lid_t, win[1] - lid_t, z_top, win[2] + lid_t, win[3] + lid_t, z_top + eps);
    }
}

module lid() {
    difference() {
        union() {
            box(ox0 - lip_len, oy0, z_lid_in, ox1, oy1, z_top);       // plate + chart lip
            shell_ring(0, z_lid_in + eps);
            for (h = holes) translate([h[0], h[1], 0]) cylinder(d = pillar_d, h = z_lid_in + eps);
            for (b = bosses) intersection() {
                translate([b[0], b[1], 0]) cylinder(d = lid_boss_d, h = z_lid_in + eps);
                box(cx0 - eps, cy0 - eps, 0, cx1 + eps, cy1 + eps, z_top);
            }
            difference() {   // pocket walls for the sheet and the retainer
                box(pocket[0] - rib, pocket[1] - rib, z_lid_in - ptfe_t - ret_t, pocket[2] + rib, pocket[3] + rib, z_lid_in + eps);
                box(pocket[0], pocket[1], z_lid_in - ptfe_t - ret_t - eps, pocket[2], pocket[3], z_lid_in + 2 * eps);
            }
        }
        window_cut();
        for (h = holes) translate([h[0], h[1], -eps]) cylinder(d = peg_d + 0.8, h = 0.6);   // room for the peg's tip
        for (b = bosses) {
            translate([b[0], b[1], -eps]) cylinder(d = m3_clear, h = z_top + 2 * eps);
            translate([b[0], b[1], z_head]) cylinder(d = m3_head, h = z_top);
        }
        for (y = clamp_screw_y) translate([ox0 - screw_zone / 2, y, z_lid_in - eps]) cylinder(d = m3_clear, h = lid_t + 2 * eps);
    }
}

module retainer() {
    z1 = z_lid_in - ptfe_t;  z0 = z1 - ret_t;
    x0 = pocket[0] + ret_clear;  x1 = pocket[2] - ret_clear;
    y0 = pocket[1] + ret_clear;  y1 = pocket[3] - ret_clear;
    difference() {
        union() {
            box(x0, y0, z0, x1, y1, z1);
            for (x = [x0 + 6, (x0 + x1) / 2, x1 - 6], y = [y0, y1])
                translate([x, y, z0]) cylinder(r = ret_clear + bump, h = ret_t);
        }
        box(win[0] - 1.5, win[1] - 1.5, z0 - eps, win[2] + 1.5, win[3] + 1.5, z1 + eps);
    }
}

// Bar behind the chart. Its heel bears on the lid lip next to the screws, so
// tightening them closes the jaw to (chart_t - pinch) and no further.
module clamp() {
    zj = z_lid_in - chart_t + pinch;         // jaw face, against the chart's back
    difference() {
        union() {
            box(ox0 - lip_len, oy0, zj - clamp_t, ox0 - 0.3, oy1, zj);
            box(ox0 - screw_zone, oy0, zj - eps, ox0 - 0.3, oy1, z_lid_in);   // heel
        }
        for (y = clamp_screw_y) translate([ox0 - screw_zone / 2, y, zj - clamp_t + 1.2]) cylinder(d = m3_pilot, h = clamp_t + chart_t);
    }
}

// ---- stand ----
// Box frame -> world: the box stands on its far end, front towards -Y, then
// everything leans back by `tilt` about the desk line under the chart's front face.
module to_world() rotate([-tilt, 0, 0]) translate([0, z_lid_in, oy1 + foot_floor])
    multmatrix([[-1, 0, 0, 0], [0, 0, -1, 0], [0, -1, 0, 0], [0, 0, 0, 1]]) children();

module m_chart() box(chart_x1 - chart[0], oy1 - chart[1], z_lid_in - chart_t, chart_x1, oy1, z_lid_in);

// What the feet have to make room for: the closed box with lip and clamp, and the
// chart. `g` grows the shape sideways and front to back, to make the pocket walls.
module envelope_box(g = 0)   box(ox0 - lip_len - fit - g, oy0, z_floor - floor_t - fit - g, ox1 + fit + g, oy1 + fit, z_top + fit + g);
module envelope_chart(g = 0) box(chart_x1 - chart[0] - fit, oy1 - chart[1], z_lid_in - chart_t - fit - g, chart_x1 + 5, oy1 + fit, z_lid_in + fit + g);

// A foot is a low plate for the footprint plus walls only around what it holds.
module foot_body(x0, x1) {
    box(x0, -foot_depth[0], 0, x1, foot_depth[1], foot_plate);
    intersection() {
        box(x0, -foot_depth[0], 0, x1, foot_depth[1], foot_h);
        to_world() { children(); }
    }
}

module shoe() difference() {
    foot_body(-ox1 - fit - foot_wall, -(chart_x1 - 24)) { envelope_box(foot_wall); envelope_chart(foot_wall); }
    to_world() { envelope_box(); envelope_chart(); }
}

// A chart foot is the same part wherever it stands: the slot runs straight through.
function foot_x0(f) = -(chart_x1 - chart[0] * f) - (f >= 1 ? foot_inset + foot_w : foot_w / 2);
module foot(f = 1) difference() {
    foot_body(foot_x0(f), foot_x0(f) + foot_w) envelope_chart(foot_wall);
    to_world() envelope_chart();
}

// ---- stand-ins for everything that is not printed, for the views only ----
module m_pcb()     box(0, 0, z_pcb_bot, W, L, 0);
module m_sensors() { box(0.6, 7.2, 2.5, 16.6, 27.7, 4.1); box(18.2, 5.6, 2.5, 47.9, 32.8, 4.1);
                     translate([chip48[0] - 1.2, chip48[1] - 1.6, 4.1]) cube([2.4, 3.2, 0.9]);
                     translate([chip30[0] - 1.3, chip30[1] - 0.9, 4.1]) cube([2.6, 1.8, 0.9]); }
module m_esp()     { box(-1.5, esp_y0, z_pcb_bot - 2.4, W + 4.5, esp_y0 + esp_w, z_pcb_bot - 0.8);
                     box(-ant_out, esp_y0 + esp_w / 2 - 9, z_pcb_bot - 3.4, 0, esp_y0 + esp_w / 2 + 9, z_pcb_bot - 2.4);
                     box(4, esp_y0 + 4.5, z_pcb_bot - 5.6, 22, esp_y0 + esp_w - 4.5, z_pcb_bot - 2.4); }
module m_usb()     for (y = [41.65, 53.85]) box(W - 1.2, y - 4.5, z_pcb_bot - below, W + usb_out, y + 4.5, z_pcb_bot - below + 3.2);
module m_ptfe()    box(ptfe_xy[0], ptfe_xy[1], z_lid_in - ptfe_t, ptfe_xy[0] + ptfe[0], ptfe_xy[1] + ptfe[1], z_lid_in);
module m_screws()  { for (b = bosses) translate([b[0], b[1], z_head]) { cylinder(d = 5.5, h = 2); translate([0, 0, -m3_len]) cylinder(d = 3, h = m3_len); }
                     for (y = clamp_screw_y) translate([ox0 - screw_zone / 2, y, z_top]) { cylinder(d = 5.5, h = 2); translate([0, 0, -m3_len]) cylinder(d = 3, h = m3_len); } }

module box_assembly(gap = 0) {
    color("dimgray") translate([0, 0, -gap]) base();
    color("seagreen") m_pcb();  color("royalblue") m_sensors();  color("black") m_esp();  color("silver") m_usb();
    color("white", 0.85) translate([0, 0, gap * 0.35]) m_ptfe();
    color("orange") translate([0, 0, gap * 0.2]) retainer();
    color("slategray") translate([0, 0, gap]) lid();
    color("darkorange") translate([0, 0, -gap * 0.6]) clamp();
    color("silver") translate([0, 0, gap * 1.4]) m_screws();
}

module assembly(gap = 0) {
    translate([0, 0, gap * 1.2]) to_world() { box_assembly(gap); color("ivory") m_chart(); }
    color("darkorange") { shoe(); for (f = foot_at) foot(f); }
}

if (ONLY != "") {            // one component, in world coordinates, for the web viewer
    if (ONLY == "shoe") shoe();
    else if (ONLY == "foot") for (f = foot_at) foot(f);
    else to_world() {
        if (ONLY == "base") base();          else if (ONLY == "lid") lid();
        else if (ONLY == "retainer") retainer(); else if (ONLY == "clamp") clamp();
        else if (ONLY == "pcb") m_pcb();     else if (ONLY == "sensors") m_sensors();
        else if (ONLY == "esp") m_esp();     else if (ONLY == "usb") m_usb();
        else if (ONLY == "ptfe") m_ptfe();   else if (ONLY == "chart") m_chart();
        else if (ONLY == "screws") m_screws();
    }
}
else if (part == "base") translate([0, 0, -(z_floor - floor_t)]) base();
else if (part == "lid") translate([0, 0, z_top]) rotate([0, 180, 0]) lid();     // outside face down; a rotation, never a mirror
else if (part == "retainer") translate([0, 0, -(z_lid_in - ptfe_t - ret_t)]) retainer();
else if (part == "clamp") translate([0, 0, z_lid_in]) rotate([0, 180, 0]) clamp();   // heel up
else if (part == "shoe") shoe();
else if (part == "foot") translate([-foot_x0(1), 0, 0]) foot(1);
else if (part == "exploded") assembly(20);
else assembly();

assert(grip + 1 <= chart_border[0], "lip would reach the patches");
assert(foot_h - foot_floor + 1 <= chart_border[1], "foot slot would reach the patches");
echo(outer = [ox1 - ox0, oy1 - oy0, z_top - z_floor + floor_t], with_lip = ox1 - ox0 + lip_len,
     sheet_above_board = z_lid_in - ptfe_t, m3_thread_in_base = m3_len - m3_grip,
     clamp_thread = m3_len - lid_t - (chart_t - pinch), boss_centres = bosses);
