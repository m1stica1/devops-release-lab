import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler
import threading

from app import make_server
from release import atomic_json, promote, rollback

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.active = self.state / "active.json"

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, str(ROOT / "release.py"), "--state", str(self.state), *map(str, args)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def live(self):
        server = make_server("127.0.0.1", 0, self.active)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), thread.join(), server.server_close()))
        return f"http://127.0.0.1:{server.server_port}"

    def read(self, url):
        with OPENER.open(url, timeout=2) as response:
            self.assertEqual(response.status, 200)
            return json.load(response)

    def test_complete_cli_release_journey(self):
        self.cli("promote", ROOT / "release.json")
        url = self.live()
        self.assertEqual(self.read(url + "/version")["version"], "v1")
        self.cli("promote", ROOT / "examples/v2.json")
        self.assertEqual(self.read(url + "/healthz"), {"version": "v2", "status": "ok"})
        before = self.active.read_bytes()
        previous = (self.state / "previous.json").read_bytes()
        error = self.cli("promote", ROOT / "examples/v3-bad.json", expected=1)
        self.assertIn("503", error.stderr)
        self.assertEqual(self.active.read_bytes(), before)
        self.assertEqual((self.state / "previous.json").read_bytes(), previous)
        self.assertEqual(self.read(url + "/version")["version"], "v2")
        self.cli("rollback")
        self.assertEqual(self.read(url + "/healthz"), {"version": "v1", "status": "ok"})

    def test_no_previous(self):
        self.cli("rollback", expected=1)
        self.assertFalse(self.active.exists())

    def test_bad_manifest_does_not_activate(self):
        candidate = self.state / "broken.json"
        atomic_json(candidate, {"version": "v3", "healthy": "true"})
        self.cli("promote", candidate, expected=1)
        self.assertFalse(self.active.exists())

    def test_duplicate_release_preserves_previous(self):
        promote(ROOT / "release.json", self.state)
        promote(ROOT / "examples/v2.json", self.state)
        promote(ROOT / "examples/v2.json", self.state)
        self.assertEqual(rollback(self.state), "v1")

    def test_missing_manifest_returns_503(self):
        with self.assertRaises(HTTPError) as error:
            self.read(self.live() + "/healthz")
        self.assertEqual(error.exception.code, 503)

    def test_failed_probe_keeps_active(self):
        promote(ROOT / "release.json", self.state)
        with patch("release.probe", side_effect=TimeoutError("probe timeout")):
            with self.assertRaises(TimeoutError):
                promote(ROOT / "examples/v2.json", self.state)
        self.assertEqual(json.loads(self.active.read_text())["version"], "v1")


if __name__ == "__main__":
    unittest.main()
