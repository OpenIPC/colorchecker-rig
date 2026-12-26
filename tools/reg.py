"""Raw register access to the cc-sensor node over HTTP, for driver development.

    from reg import Dev
    d = Dev(0x39)            # host from $CC_SENSOR_HOST, default sensor-01;
                             # writes send $CC_SENSOR_TOKEN if it is set
    d.w(0x80, 0x03); d.r(0xFC, 2)
"""
import json
import os
import urllib.request

HOST = os.environ.get("CC_SENSOR_HOST", "sensor-01")
TOKEN = os.environ.get("CC_SENSOR_TOKEN", "")  # matches CONFIG_CC_API_TOKEN, if that is set
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # LAN: no proxy


class Dev:
    def __init__(self, addr, host=HOST):
        self.base = f"http://{host}/reg?addr={addr}"

    def r(self, reg, n=1):
        with _opener.open(f"{self.base}&reg={reg}&len={n}", timeout=10) as f:
            return bytes.fromhex(json.load(f)["data"])

    def r8(self, reg):
        return self.r(reg)[0]

    def w(self, reg, *data):
        req = urllib.request.Request(
            f"{self.base}&reg={reg}&data={bytes(data).hex()}", method="POST",
            headers={"X-CC-Token": TOKEN} if TOKEN else {})
        with _opener.open(req, timeout=10) as f:
            return json.load(f)
