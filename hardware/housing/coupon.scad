// Fit coupon for the colour-checker sensor node (perfboard + ESP32-S3 + two sensor boards).
// Checks, in one thin print, every XY dimension the housing depends on. All numbers
// were read off photos (ref_*.jpg), not measured with calipers: expect +-0.5 to 1 mm.
//
// Use: lay the coupon on the SENSOR side of the perfboard, rim down, like a lid.
// Coordinates below are that view: looking at the sensor side, sensor end at y = 0,
// x = 0 on the antenna side, x = W on the USB side. `d` is depth below the coupon's
// outer face, which is also the print's z: it prints outer face down.

/* [Perfboard "PY-5*10CM"] */
W = 50;            // board width
L = 100;           // board length
pcb_t = 1.6;       // board thickness
hole_x = 2.6;      // corner hole centre from the long edge
hole_y = 3.0;      // corner hole centre from the short edge
board_hole_d = 2.0;

/* [ESP32-S3 board, on the far side, lying across the perfboard] */
esp_y0 = 33.15;    // its edge nearer the sensor end
esp_w = 27.9;      // its width (along the perfboard's length)
usb_out = 6.2;     // USB-C shells beyond the perfboard edge (x = W side)
ant_out = 8.5;     // antenna tip beyond the perfboard edge (x = 0 side)
ant_w = 18;        // antenna width
usb_native_y = 42.45;  // centre of the port marked USB
usb_com_y = 54.15;     // centre of the port marked COM

/* [Sensor boards, outlines in perfboard coordinates] */
s48 = [0.6, 7.2, 16.6, 27.7];     // TCS3448 board: x0, y0, x1, y1
s30 = [18.2, 5.6, 47.9, 32.8];    // TCS3530 board
s48_chip_x = 9.2;                 // TCS3448 chip centre
s30_chip_x = 32.6;                // TCS3530 chip centre

/* [Coupon] */
clr = 0.3;         // rim clearance to the perfboard outline
gap = 0.5;         // intended gap between a gauge edge and the thing it gauges
esp_gap = 1.0;     // same, for the ESP32 board (least certain)
wall = 1.2;
plate_t = 1.2;
rim_d = 2.0;       // rim depth below the plate: board thickness + 0.4
loop_d = 8.0;      // depth of the gauges around the ESP32 overhangs
rail = 3.0;        // width of the side rails
end_strip = 5.1;   // plate strip at the sensor end (reaches the TCS3530 board - gap)
far_strip = 6.0;
sight_d = 3.0;     // sighting holes over the 2 mm corner holes
notch = 1.2;

$fn = 48;
eps = 0.01;

esp_y1 = esp_y0 + esp_w;
esp_mid = (esp_y0 + esp_y1) / 2;
gy0 = esp_y0 - esp_gap;      // gauge prongs sit this far outside the ESP32 edges
gy1 = esp_y1 + esp_gap;

module rect(x0, y0, x1, y1) translate([x0, y0]) square([x1 - x0, y1 - y0]);

module vnotch(x, y, ang, depth = notch) translate([x, y]) rotate(ang)
    polygon([[-depth * 0.6, eps], [depth * 0.6, eps], [0, -depth]]);

// Plate: an open frame, so wire ends and solder on the board do not hold it up.
module plate2d() {
    difference() {
        union() {
            rect(-clr - wall, -clr - wall, W + clr + wall, end_strip);
            rect(-clr - wall, end_strip - eps, s48[2] + gap, s48[1] - gap);   // step over the TCS3448
            rect(-clr - wall, L - far_strip, W + clr + wall, L + clr + wall);
            rect(-clr - wall, s48[3] + gap, rail, L - far_strip + eps);       // antenna-side rail
            rect(W - rail, s30[3] + gap, W + clr + wall, L - far_strip + eps); // USB-side rail
        }
        for (x = [hole_x, W - hole_x], y = [hole_y, L - hole_y])
            translate([x, y]) circle(d = sight_d);
        // pointers at the chip centre lines
        vnotch(s30_chip_x, end_strip, 180);
        vnotch(s48_chip_x, s48[1] - gap, 180);
    }
}

// Rim around the perfboard outline, open where the ESP32 board sticks out.
module rim2d() {
    difference() {
        rect(-clr - wall, -clr - wall, W + clr + wall, L + clr + wall);
        rect(-clr, -clr, W + clr, L + clr);
        rect(-clr - wall - eps, gy0, W + clr + wall + eps, gy1);
    }
}

// U-shaped gauges around the two overhangs: prongs flank the ESP32 board,
// the bar marks how far the USB shells / the antenna should reach.
module loops2d() {
    ux = W + usb_out + esp_gap;      // inner face of the USB-side bar
    ax = -ant_out - esp_gap;         // inner face of the antenna-side bar
    difference() {
        union() {
            rect(W + clr, gy0 - wall, ux + wall, gy0);
            rect(W + clr, gy1, ux + wall, gy1 + wall);
            rect(ux, gy0 - wall, ux + wall, gy1 + wall);
            rect(ax - wall, gy0 - wall, -clr, gy0);
            rect(ax - wall, gy1, -clr, gy1 + wall);
            rect(ax - wall, gy0 - wall, ax, gy1 + wall);
        }
        // port centres on the USB bar, antenna edges on the antenna bar
        // (half the bar's thickness deep: a full-depth notch would cut it in two)
        vnotch(ux, usb_native_y, 90, wall / 2);
        vnotch(ux, usb_com_y, 90, wall / 2);
        vnotch(ax, esp_mid - ant_w / 2, -90, wall / 2);
        vnotch(ax, esp_mid + ant_w / 2, -90, wall / 2);
    }
}

module coupon_use() {
    linear_extrude(plate_t) plate2d();
    linear_extrude(plate_t + rim_d) rim2d();
    linear_extrude(loop_d) loops2d();
}

// Print orientation: outer face on the bed, rim and gauges pointing up. The
// coordinates above (x right, y down the page, d away from the viewer) are a
// right-handed frame, so turning the print over is all it takes: no mirroring.
coupon_use();
