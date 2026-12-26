"""What the rig can do, as plain functions returning JSON-ready dicts.

The command line (scripts/cc) and the MCP server (cc/mcp_server.py) are thin
wrappers around these, so both behave the same.
"""
from cc import color, flicker
from cc.sensor import Sensor

MOD_CLOCK_HZ = 720000
SAMPLE_TIME_MIN, SAMPLE_TIME_MAX = 52, 2047


def info(sensor=None):
    """Firmware, uptime and health of the sensor node and both sensors."""
    return (sensor or Sensor()).info()


def raw(sensor=None, **settings):
    """Raw counts from both sensors, exactly as the node reports them."""
    return (sensor or Sensor()).measure(**settings)


def measure(sensor=None, xgain=None, xsamples=None, auto=None, include_raw=False):
    """Illuminance and colour of the light at the sensor, from the TCS3530."""
    reading = (sensor or Sensor()).measure(xgain=xgain, xsamples=xsamples, auto=auto)
    out = color.tcs3530_light(reading["tcs3530"])
    out["seq"] = reading["seq"]
    t = reading["tcs3530"]
    if t.get("ok"):
        out["settings"] = {"gain_code": t["gain_code"], "integration_ms": t["tint_us"] / 1000,
                           "attempts": t["attempts"]}
    if include_raw:
        out["raw"] = reading
    return out


def sample_time_for(rate_hz):
    st = round(MOD_CLOCK_HZ / rate_hz) - 1
    if not SAMPLE_TIME_MIN <= st <= SAMPLE_TIME_MAX:
        raise ValueError(f"rate must be {MOD_CLOCK_HZ / (SAMPLE_TIME_MAX + 1):.0f}.."
                         f"{MOD_CLOCK_HZ / (SAMPLE_TIME_MIN + 1):.0f} Hz")
    return st


def measure_flicker(sensor=None, rate_hz=None, sample_time=None, samples=None, gain=None,
                    auto=None, single=False, include_samples=False):
    """Flicker frequencies and strength of the light at the sensor.

    Takes two captures at different sample rates unless single=True, and marks
    each peak "confirmed" when both show it at the same frequency. A peak at
    one of the few frequencies where a faster tone would alias to the same
    place at both rates gets a third capture at another rate to settle it.
    """
    sensor = sensor or Sensor()
    if rate_hz is not None:
        sample_time = sample_time_for(rate_hz)

    def capture(st):
        cap = sensor.flicker(samples, st, gain, auto)
        res = flicker.analyze(cap["samples"], cap["rate_hz"], cap["fullscale"], integrating=True)
        res["capture"] = {k: v for k, v in cap.items() if include_samples or k != "samples"}
        # Lost or clipped samples make every number above unreliable.
        res["valid"] = not (cap["overflow"] or cap["clipped"])
        return res

    out = capture(sample_time)
    if not single:
        # A second rate about a fifth lower, or higher when already at the
        # slow end. The ratio is deliberately not a simple fraction.
        clocks = out["capture"]["sample_time"] + 1
        second = round(clocks * 1.23) - 1
        if second > SAMPLE_TIME_MAX:
            second = round(clocks / 1.23) - 1
        check = capture(second)
        flicker.confirm(out, check)
        out["valid"] = out["valid"] and check["valid"]
        out["second_capture"] = {"rate_hz": check["rate_hz"], "valid": check["valid"],
                                 "peaks": check["peaks"]}
        if any("possible_alias_of_hz" in p for p in out["peaks"]):
            third = round(clocks * 1.41) - 1
            if third > SAMPLE_TIME_MAX:
                third = round(clocks / 1.41) - 1
            extra = capture(third)
            flicker.settle(out, extra)
            out["valid"] = out["valid"] and extra["valid"]
            out["third_capture"] = {"rate_hz": extra["rate_hz"], "valid": extra["valid"],
                                    "peaks": extra["peaks"]}
    return out
