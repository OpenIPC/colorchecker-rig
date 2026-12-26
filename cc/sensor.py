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
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SensorError(Exception):
    pass


class Sensor:
    def __init__(self, host=None, timeout=20.0):
        self.host = host or os.environ.get("CC_SENSOR_HOST", DEFAULT_HOST)
        self.timeout = timeout

    def _get(self, path, **params):
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"http://{self.host}{path}" + (f"?{query}" if query else "")
        try:
            with _opener.open(url, timeout=self.timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            # The node reports problems as {"error": "..."} with a 4xx/5xx status.
            try:
                detail = json.load(e).get("error", "")
            except ValueError:
                detail = ""
            raise SensorError(f"{path}: HTTP {e.code} {detail}".strip()) from None
        except (urllib.error.URLError, OSError) as e:
            raise SensorError(f"{self.host} unreachable: {e}") from None

    def info(self):
        return self._get("/info")

    def measure(self, gain=None, atime=None, astep=None, xgain=None, xsamples=None,
                auto=None):
        """Raw counts from both sensors. See firmware/main/http_api.h."""
        return self._get("/measure", gain=gain, atime=atime, astep=astep, xgain=xgain,
                         xsamples=xsamples, auto=None if auto is None else int(auto))

    def flicker(self, samples=None, sample_time=None, gain=None, auto=None):
        """One contiguous run of flicker-photodiode samples (at most 2048).

        Sample rate is 720 kHz / (sample_time + 1); sample_time 52..2047.
        """
        return self._get("/flicker", samples=samples, sample_time=sample_time, gain=gain,
                         auto=None if auto is None else int(auto))
