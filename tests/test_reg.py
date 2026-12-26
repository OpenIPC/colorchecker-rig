import http.server
import importlib.util
import json
import os
import threading
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("reg", os.path.join(ROOT, "tools", "reg.py"))
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)


class Node(http.server.BaseHTTPRequestHandler):
    """Stands in for the firmware's /reg and records what it was sent."""
    seen = []

    def _answer(self, body):
        type(self).seen.append((self.command, self.path, self.headers.get("X-CC-Token"),
                                self.headers.get("Origin")))
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._answer({"data": "a55a"})

    def do_POST(self):
        self._answer({"written": 2})

    def log_message(self, *args):
        pass


class RegTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Node)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host = f"127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Node.seen.clear()
        self.addCleanup(setattr, reg, "TOKEN", reg.TOKEN)

    def test_write_sends_the_token(self):
        reg.TOKEN = "s3cret"
        reg.Dev(0x39, host=self.host).w(0x80, 0x03, 0x01)
        method, path, token, origin = Node.seen[0]
        self.assertEqual(method, "POST")
        self.assertIn("data=0301", path)
        self.assertEqual(token, "s3cret")
        # The firmware refuses anything with an Origin header.
        self.assertIsNone(origin)

    def test_write_without_a_token_sends_no_header(self):
        reg.TOKEN = ""
        reg.Dev(0x39, host=self.host).w(0x80, 0x03)
        self.assertIsNone(Node.seen[0][2])

    def test_read_needs_no_token(self):
        reg.TOKEN = "s3cret"
        self.assertEqual(reg.Dev(0x39, host=self.host).r(0xFC, 2), b"\xa5\x5a")
        method, _, token, _ = Node.seen[0]
        self.assertEqual(method, "GET")
        self.assertIsNone(token)


if __name__ == "__main__":
    unittest.main()
