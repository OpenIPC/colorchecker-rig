"""HTTP client for the cc-sensor node (firmware/). Standard library only.

The node address comes from $CC_SENSOR_HOST (an IP address or a name your
network resolves); the default is the firmware's DHCP hostname. All calls
bypass any HTTP proxy: the node lives on the local network.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_HOST = "sensor-01"

# Firmware limits, for estimating how long a measurement can take.
TCS3448_STEP_S = 2.78e-6      # one integration step
TCS3448_CYCLES = 3            # SMUX cycles per measurement
TCS3530_SAMPLE_S = 250e-6
AUTO_GAIN_ATTEMPTS = 6        # either sensor, when auto gain is on
MEASURE_DEFAULTS = {"atime": 29, "astep": 599, "xsamples": 400}


def measure_seconds(atime=None, astep=None, xsamples=None, auto=None):
    """Upper bound on how long the node needs for one /measure request."""
    atime = MEASURE_DEFAULTS["atime"] if atime is None else atime
    astep = MEASURE_DEFAULTS["astep"] if astep is None else astep
    xsamples = MEASURE_DEFAULTS["xsamples"] if xsamples is None else xsamples
    attempts = 1 if auto is not None and not auto else AUTO_GAIN_ATTEMPTS
    spectral = TCS3448_CYCLES * (atime + 1) * (astep + 1) * TCS3448_STEP_S + 0.3
    xyz = 2 * xsamples * TCS3530_SAMPLE_S + 0.3
    return attempts * (spectral + xyz)
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SensorError(Exception):
    pass


class Sensor:
    def __init__(self, host=None, timeout=20.0):
        self.host = host or os.environ.get("CC_SENSOR_HOST", DEFAULT_HOST)
        self.timeout = timeout

    def _get(self, path, _timeout=None, _partial=(), **params):
        """GET `path`. `_partial` names top-level keys that make an error
        response still worth returning (see `measure`)."""
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"http://{self.host}{path}" + (f"?{query}" if query else "")
        try:
            with _opener.open(url, timeout=_timeout or self.timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            # The node reports problems as {"error": "..."} with a 4xx/5xx status.
            try:
                body = json.load(e)
            except ValueError:
                body = {}
            finally:
                e.close()
            if not isinstance(body, dict):
                body = {}
            parts = [body[k] for k in _partial if isinstance(body.get(k), dict)]
            if any(p.get("ok") for p in parts):
                return body
            detail = body.get("error", "") or "; ".join(
                f"{k}: {body[k].get('error', 'failed')}" for k in _partial
                if isinstance(body.get(k), dict) and not body[k].get("ok"))
            raise SensorError(f"{path}: HTTP {e.code} {detail}".strip()) from None
        except (urllib.error.URLError, OSError) as e:
            raise SensorError(f"{self.host} unreachable: {e}") from None

    def info(self):
        return self._get("/info")

    def measure(self, gain=None, atime=None, astep=None, xgain=None, xsamples=None,
                auto=None):
        """Raw counts from both sensors. See firmware/main/http_api.h.

        Each sensor's block carries its own "ok". When one sensor fails the
        node answers with an error status, but the other's data is still
        returned here; only when both fail is SensorError raised. Long
        integration settings get a correspondingly longer timeout.
        """
        need = measure_seconds(atime, astep, xsamples, auto) + 5
        return self._get("/measure", _timeout=max(self.timeout, need),
                         _partial=("tcs3448", "tcs3530"),
                         gain=gain, atime=atime, astep=astep, xgain=xgain,
                         xsamples=xsamples, auto=None if auto is None else int(auto))

    def flicker(self, samples=None, sample_time=None, gain=None, auto=None):
        """One contiguous run of flicker-photodiode samples (at most 2048).

        Sample rate is 720 kHz / (sample_time + 1); sample_time 52..2047.
        """
        return self._get("/flicker", samples=samples, sample_time=sample_time, gain=gain,
                         auto=None if auto is None else int(auto))
