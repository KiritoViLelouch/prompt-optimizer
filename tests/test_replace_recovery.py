"""Replace outcomes and last-result recovery (2.2 P1/P2) with offline platform doubles."""

import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ui_fixture import UIFixture  # Adds src to the import path.
from model_client import Result, Usage
from windows_ui_fixture import COUNTER_FILE, install_call_counter

SENTINEL = "SENTINEL-DRAFT-7f3a1c do not publish"
RESULT = "SENTINEL-RESULT-9b2e candidate text"


def synthetic_stream(_system, _message, *, on_delta=None, **_options):
    if on_delta:
        on_delta(RESULT)
    return Result(RESULT, Usage(), 0, None, 0.01, 0)


class FixtureCounterTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture(config={"scenario": "development", "language": "en", "candidates": 1})
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app
        self.app._call_model_stream = synthetic_stream
        self.output = io.StringIO()
        self.path = Path(self.fixture.profile.name) / COUNTER_FILE
        self.counter = install_call_counter(self.app, self.path, lambda line: self.output.write(line + "\n"))
        self.addCleanup(setattr, self.app, "_ui_sink", None)

    def counts(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_startup_publishes_zeros(self):
        self.assertEqual(self.counts(), {"sessions": 0, "generate": 0, "cache_get": 0})
        self.assertIn("[fixture] sessions=0 generate=0 cache_get=0", self.output.getvalue())

    def test_normal_run_counts_and_publishes_counts_only(self):
        app, posted = self.app, []
        app._ui_sink = posted.append
        with patch.object(app, "_selection_target", return_value=(5, 6)), \
                patch.object(app, "_copy_current_selection", return_value=SENTINEL), \
                patch.object(app, "get_clipboard_text", return_value="clipboard " + SENTINEL), \
                patch.object(app, "_selection_anchor", return_value=(10, 10)):
            app.process_selection()
        data = self.counts()
        self.assertEqual(set(data), {"sessions", "generate", "cache_get"})
        # Positive control: a zero later is only meaningful because a normal run counts here.
        self.assertEqual(data["sessions"], 1)
        self.assertGreaterEqual(data["generate"], 1)
        self.assertGreaterEqual(data["cache_get"], 1)
        self.assertIn("picker", [item[0] for item in posted])
        published = self.path.read_text(encoding="utf-8") + self.output.getvalue()
        for secret in (SENTINEL, RESULT, "clipboard"):
            self.assertNotIn(secret, published)
        self.assertRegex(self.output.getvalue().splitlines()[-1],
                         r"^\[fixture\] sessions=\d+ generate=\d+ cache_get=\d+$")

    def test_wrappers_call_through_unchanged(self):
        app = self.app
        self.assertEqual(app._call_model_stream("system", "draft").text, RESULT)
        self.assertEqual(self.counts()["generate"], 1)
        with self.assertRaises(Exception):
            app._call_model("system", "draft", 10, task="predict")  # network stays blocked
        self.assertEqual(self.counts()["generate"], 2)
        self.assertIsNone(app.cache_get("missing-key"))
        self.assertEqual(self.counts()["cache_get"], 1)


if __name__ == "__main__":
    unittest.main()
