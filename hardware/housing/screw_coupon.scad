// M3 pilot-hole test bar for the housing base bosses.
// Same conditions as the base: hole axis vertical, opening on top, blind,
// 6 mm of plastic across (boss_d), screw M3 x 12 with 9 mm in the plastic.
// Holes grow from the notched end.
pilots = [2.7, 2.8, 2.9, 3.0, 3.1];   // base as printed 2026-12-25 was 2.6: too tight
boss_d = 6.0;
depth  = 10;      // as in the base
floor_t = 1.2;
pitch  = 9;
$fn = 48;

n = len(pilots);
len_x = pitch * n;
difference() {
    cube([len_x, boss_d, depth + floor_t]);
    for (i = [0 : n - 1])
        translate([pitch * (i + 0.5), boss_d / 2, floor_t]) cylinder(d = pilots[i], h = depth + 1);
    // notch marks the 2.7 mm end
    translate([-1, -1, depth + floor_t - 2]) cube([3, boss_d + 2, 3]);
}
