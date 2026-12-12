import json
import unittest

from rolling import REPORT, WEEK, folds, run


class RollingTests(unittest.TestCase):
    def test_folds_and_report(self):
        windows = list(folds())
        self.assertEqual(len(windows), 7)
        for week, train, start, end in windows:
            self.assertEqual(start - train, WEEK * 2)
            self.assertEqual(end - start, WEEK)
            self.assertEqual(end, week * WEEK)
        self.assertEqual(run(), json.loads(REPORT.read_text()))
