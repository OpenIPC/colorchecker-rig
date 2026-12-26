import http.server
import json
import threading
import unittest

from cc.sensor import Sensor, SensorError, measure_seconds


class Node(http.server.BaseHTTPRequestHandler):
    """Stands in for the firmware: answers every GET with a canned reply."""
    status, body = 200, {}

    def do_GET(self):
        data = json.dumps(type(self).body).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class SensorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Node)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.sensor = Sensor(host=f"127.0.0.1:{cls.server.server_port}", timeout=5)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_one_failed_sensor_does_not_hide_the_other(self):
        Node.status = 502
        Node.body = {"seq": 7, "tcs3448": {"ok": False, "error": "ESP_ERR_TIMEOUT"},
                     "tcs3530": {"ok": True, "counts": {"Y": 1234}}}
        reading = self.sensor.measure()
        self.assertTrue(reading["tcs3530"]["ok"])
        self.assertFalse(reading["tcs3448"]["ok"])

    def test_both_sensors_failed_names_them(self):
        Node.status = 502
        Node.body = {"tcs3448": {"ok": False, "error": "ESP_ERR_TIMEOUT"},
                     "tcs3530": {"ok": False, "error": "ESP_FAIL"}}
        with self.assertRaises(SensorError) as caught:
            self.sensor.measure()
        self.assertIn("tcs3448: ESP_ERR_TIMEOUT", str(caught.exception))
        self.assertIn("tcs3530: ESP_FAIL", str(caught.exception))

    def test_bad_arguments_are_still_an_error(self):
        Node.status, Node.body = 400, {"error": "gain 0..12"}
        with self.assertRaises(SensorError) as caught:
            self.sensor.measure(gain=99)
        self.assertIn("gain 0..12", str(caught.exception))

    def test_other_requests_do_not_return_error_bodies(self):
        Node.status, Node.body = 502, {"tcs3530": {"ok": True}}
        with self.assertRaises(SensorError):
            self.sensor.info()

    def test_measure_time_estimate(self):
        # Defaults: 50 ms per spectral cycle, 100 ms for XYZ, six attempts.
        self.assertAlmostEqual(measure_seconds(), 6 * (0.15 + 0.3 + 0.2 + 0.3), delta=0.01)
        # The longest single integration the firmware accepts: about 47 s a cycle.
        self.assertAlmostEqual(measure_seconds(atime=255, astep=65534, auto=False),
                               3 * 46.63 + 0.3 + 0.2 + 0.3, delta=0.5)


if __name__ == "__main__":
    unittest.main()
