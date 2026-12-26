"""MCP server exposing the colour-checker rig's sensor node to agents.

Run from the repository root (stdio transport):
    uv run --quiet --with mcp --with numpy python -m cc.mcp_server

The lights themselves are driven by the separate "switches" MCP server
(light_set, switch_set). This one only measures.
"""
import functools

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from cc import rig
from cc.sensor import SensorError

mcp = MCPServer("color-checker")


def tool(fn):
    """Register fn as a tool; sensor and argument errors reach the agent as tool errors."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (SensorError, ValueError) as e:
            raise ToolError(str(e)) from None
    return mcp.tool()(wrapper)


@tool
def sensor_info() -> dict:
    """Health of the sensor node: firmware version, uptime, reset reason, and whether
    each of the two light sensors (tcs3530, tcs3448) answers ("ok"). Call it first when a
    measurement fails or looks wrong. A small uptime with reset_reason "panic" or
    "watchdog" means the node crashed and restarted."""
    return rig.info()


@tool
def scene_measure(include_raw: bool = False) -> dict:
    """Measure the light falling on the sensor head (which sits next to the ColorChecker):

    - lux: illuminance.
    - x, y: CIE 1931 chromaticity.
    - cct_k: correlated colour temperature in kelvin; duv: distance from the blackbody
      curve (positive = greenish, negative = pinkish). When |duv| > 0.02 the light is not
      white and cct_k is only a rough label.
    - valid: false means do not use the numbers (e.g. sensor saturated); warnings lists
      softer problems such as low signal.
    - uncertainty: for each value, the range it could lie in given how much one sensor
      may differ from the datasheet. It is a worst-case bound on a FIXED offset of this
      sensor, not noise: absolute lux may be off by about 10 % and cct_k by more, but
      differences between two readings are trustworthy (repeatability is about 0.1 %).
    - relative: IR and other extra channels as a fraction of the Y channel.

    Takes about 0.3 to 0.6 s. After changing a light, wait about 4 s before measuring:
    the bulbs fade and settle. To check the room is dark, switch the lights off, measure,
    and look at lux. Light the sensor cannot see (shadowed, behind it) is not measured.

    include_raw adds the raw counts of both sensors, for debugging."""
    return rig.measure(include_raw=include_raw)


@tool
def scene_flicker(rate_hz: float = 4000, single: bool = False) -> dict:
    """Measure flicker of the light at the sensor head: which frequencies are present and
    how strong they are. Use it to explain banding or exposure pumping in camera footage.

    - peaks: list of {frequency_hz, amplitude_pct, confirmed}, strongest first.
      amplitude_pct is the size of that component relative to the mean light level.
      confirmed is true when a second capture at a different sample rate shows the same
      frequency (real), false when it does not (an alias of something faster than
      max_frequency_hz, or a sensor artefact: do not report it as flicker), and null when
      it could not be checked.
    - confirmed_hz: the strongest confirmed frequency, or null if there is none.
    - flicker_detected: false means steady light within the noise floor (noise_floor_pct).
    - modulation_pct: peak-to-peak variation, (max-min)/(max+min). It includes sensor
      noise, which grows with rate_hz, so prefer the peak amplitudes for weak flicker.
    - valid: false if samples were lost or clipped.

    rate_hz is the sample rate, 352..13585 Hz. Frequencies up to rate_hz / 2 can be seen,
    with a resolution of rate_hz / 2048. Pick the lowest rate that covers the frequency of
    interest: about 400 for mains flicker (50/60 Hz and harmonics), 4000 (the default) for
    the PWM dimming of the bulbs (about 1 kHz), 13585 for faster drivers.
    Takes about 1.5 s at 4000 Hz and longer at lower rates; single=true halves that by
    skipping the confirming capture, and then no peak carries "confirmed"."""
    return rig.measure_flicker(rate_hz=rate_hz, single=single)


@tool
def sensor_raw(gain: int | None = None, atime: int | None = None, astep: int | None = None,
               xgain: int | None = None, xsamples: int | None = None,
               auto: bool = True) -> dict:
    """Raw counts from both sensors, for diagnostics and calibration work. Prefer
    scene_measure for anything about the light itself.

    tcs3530 (X, Y, Z, IR, HgL, HgH, Clear, Flicker): xgain is the gain code 0..12 (each
    step doubles, 8 = 128x), xsamples 1..2048 sets the integration time in units of
    0.25 ms. tcs3448 (eleven visible bands F1..F8, FZ, FY, FXL, plus NIR, VIS, FD, each in
    three passes): gain is the gain code 0..12, integration time is
    (atime+1)*(astep+1)*2.78 us. With auto=true (default) both sensors search for a gain
    that avoids saturation, starting from the given codes.

    Behind the diffuser the tcs3448 gets little light: in a dim room pass atime=119,
    astep=599 (200 ms per pass) for usable counts. Its bands are not yet scaled against
    each other, so the counts are not a spectrum."""
    return rig.raw(gain=gain, atime=atime, astep=astep, xgain=xgain, xsamples=xsamples,
                   auto=auto)


if __name__ == "__main__":
    mcp.run()
