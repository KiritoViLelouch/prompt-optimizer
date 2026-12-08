from pathlib import Path
import unittest

from benchmark_aoi import disjoint_split, edit_distance, replay


class BenchmarkTests(unittest.TestCase):
    def test_groups_near_duplicates_and_unverified_times_are_excluded(self):
        rows = [
            {"id":"before","group":"shared","at":"2026-11-01T09:00:00+00:00","draft":"An early test case"},
            {"id":"after","group":"shared","at":"2026-11-12T09:00:00+00:00","draft":"A later test case"},
            {"id":"similar1","group":"a","at":"2026-11-01T10:00:00+00:00",
             "draft":"Explain the structure of these experimental reporting metrics."},
            {"id":"similar2","group":"b","at":"2026-11-12T10:00:00+00:00",
             "draft":"Explain the structure of the experimental reporting metrics."},
            {"id":"untrusted","group":"unknown","at":"2026-11-12T00:00:00","draft":"No timezone"},
            {"id":"lesson","group":"learning","at":"2026-11-10T00:30:00+08:00","draft":"Offline"},
            {"id":"test","group":"testing","at":"2026-11-10T12:00:00+08:00","draft":"Holdout"},
        ]
        train,test,excluded=disjoint_split(rows,"2026-11-09T20:00:00+00:00")
        self.assertEqual([row["id"] for row in train],["lesson"])
        self.assertEqual([row["id"] for row in test],["test"])
        self.assertEqual({row["id"] for row in excluded},{"before","after","similar1","similar2","untrusted"})

    def test_edit_distance_code_points_and_empty(self):
        self.assertEqual(edit_distance("kitten","sitting"),3)
        self.assertEqual(edit_distance("技术术语","技术名词"),2)
        self.assertEqual(edit_distance("",""),0)
        self.assertEqual(edit_distance("","🎯"),1)

    def test_end_to_end_report_marks_live_metrics_as_unrun(self):
        fixture=Path(__file__).with_name("fixtures")/"aoi_personalization.json"
        report=replay(fixture)
        self.assertEqual(report["scope_leaks"],0)
        self.assertEqual(report["unexpected_memory_injections"],0)
        self.assertEqual(report["extra_foreground_requests"],0)
        self.assertEqual(report["real_model_requests"],0)
        self.assertEqual(report["actual_user_benefit"],"NOT RUN")
        self.assertEqual(report["split"]["training"],21)
        self.assertEqual(report["split"]["holdout"],9)
        self.assertEqual(len(report["trials"]),27)
