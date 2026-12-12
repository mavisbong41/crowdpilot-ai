import json
import unittest

from forecast import REPLAY, TEST_START, WEEK, evaluate, features, load


class ForecastTests(unittest.TestCase):
    def test_no_target_or_future_readings(self):
        y, out = load()
        for t in (WEEK, TEST_START, len(y) - 1):
            self.assertEqual(features(y, out, t), features(y[:t], out[:t], t))

    def test_replay_alignment_and_metrics(self):
        y, _ = load()
        data = json.loads(REPLAY.read_text())
        self.assertEqual(len(data["dates"]), 21)
        self.assertEqual(data["actual"], y[TEST_START:].tolist())
        self.assertEqual(data["weekly"], y[TEST_START - WEEK:-WEEK].tolist())
        self.assertEqual(data["last"], y[TEST_START - 1:-1].tolist())
        self.assertEqual(data, evaluate())
        for baseline in ("last", "weekly"):
            self.assertLess(data["metrics"]["forest"]["mae"], data["metrics"][baseline]["mae"])
