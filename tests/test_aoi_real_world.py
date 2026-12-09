"""Real-world learning path: a shortcut-submitted draft must become usable evidence."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from aoi.evidence import Event, record, preference_lines
from aoi.learning import event_details, evidence_grade, learn
from aoi.store import Store, VERSION


class DraftAttributionTests(unittest.TestCase):
    """The identity the optimizer uses for a draft the user handed to it themselves."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace) VALUES('optimizer:live')")

    def message(self, name, text, day, *, draft_author="user_selected_draft", scenario="development"):
        with self.store.write() as db:
            return record(db, Event(name, "optimizer:live", name + ":draft", signal="raw_only",
                                    raw=text, scenario=scenario, draft_author=draft_author,
                                    occurred=day + "T00:00:00.000000+00:00"))

    def rows(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchall()

    def test_schema_accepts_attribution_column(self):
        self.assertEqual(VERSION, 6)
        self.message("a", "以后先给结论", "2026-11-12")
        row = self.rows("SELECT * FROM optimization_events")[0]
        self.assertIn("draft_author", row.keys())
        self.assertIn("skip_reason", row.keys())

    def test_shortcut_draft_is_not_forged_into_a_verified_author(self):
        self.message("a", "以后先给结论", "2026-11-12")
        row = self.rows("SELECT * FROM optimization_events")[0]
        self.assertEqual(row["author_kind"], "unknown")
        self.assertEqual(row["draft_author"], "user_selected_draft")
        self.assertEqual(row["provenance"], "external_selection")
        self.assertEqual(evidence_grade(row), "auxiliary")
        self.assertEqual(event_details(row), ("user_selected_draft", "user_raw_input"))

    def test_draft_without_consent_stays_unauthorized(self):
        self.message("a", "以后先给结论", "2026-11-12", draft_author=None)
        learn(self.store, at="2026-11-25T00:00:00.000000+00:00")
        row = self.rows("SELECT * FROM optimization_events")[0]
        self.assertEqual(row["local_status"], "skipped")
        self.assertEqual(row["skip_reason"], "unverified_author")
        self.assertFalse(self.rows("SELECT * FROM preference_rules"))

    def test_cloud_send_is_off_by_default_and_needs_separate_consent(self):
        self.message("a", "以后先给结论", "2026-11-12")
        row = self.rows("SELECT * FROM optimization_events")[0]
        self.assertEqual(row["allow_cloud_learning"], 0)

        # A grant that allows cloud plus the separate policy consent is still not enough
        # on its own: the draft attribution must not bypass any of the three switches.
        self.store.authorize("optimizer:cloud", allow_cloud=True)
        with self.store.write() as db:
            record(db, Event("b", "optimizer:cloud", "b:draft", signal="raw_only",
                             raw="以后先给结论", scenario="development",
                             draft_author="user_selected_draft",
                             occurred="2026-11-13T00:00:00.000000+00:00"))
        row = self.rows("SELECT * FROM optimization_events WHERE optimization_group_id='b'")[0]
        self.assertEqual(row["allow_cloud_learning"], 0)

        self.store.configure(cloud_selected=True)
        with self.store.write() as db:
            record(db, Event("c", "optimizer:cloud", "c:draft", signal="raw_only",
                             raw="以后先给结论", scenario="development",
                             draft_author="user_selected_draft",
                             occurred="2026-11-14T00:00:00.000000+00:00"))
        row = self.rows("SELECT * FROM optimization_events WHERE optimization_group_id='c'")[0]
        self.assertEqual(row["allow_cloud_learning"], 1)

    def test_keyword_free_preference_is_kept_by_the_wide_extractor(self):
        self.assertEqual(preference_lines("不要用 emoji"), ("不要用 emoji",))
        self.message("a", "不要用 emoji", "2026-11-12")
        row = self.rows("SELECT * FROM optimization_events")[0]
        self.assertEqual(json.loads(row["features_json"])["excerpts"], ["不要用 emoji"])

    def test_auxiliary_evidence_needs_five_groups_over_three_days(self):
        days = ["2026-11-12", "2026-11-13", "2026-11-14"]
        for index, day in enumerate(days):
            self.message("g%d" % index, "以后先给结论再给理由", day)
        learn(self.store, at="2026-11-25T00:00:00.000000+00:00")
        rule, = self.rows("SELECT * FROM preference_rules")
        self.assertEqual(rule["status"], "candidate")

        for index, day in enumerate(["2026-11-15", "2026-11-16"]):
            self.message("h%d" % index, "以后先给结论再给理由", day)
        learn(self.store, at="2026-11-25T00:00:00.000000+00:00")
        rule, = self.rows("SELECT * FROM preference_rules")
        self.assertEqual(rule["status"], "active")
        grades = {row["evidence_grade"] for row in self.rows("SELECT * FROM rule_evidence")}
        self.assertEqual(grades, {"auxiliary"})

    def test_verified_author_keeps_the_original_threshold(self):
        for index, day in enumerate(["2026-11-12", "2026-11-13", "2026-11-14"]):
            with self.store.write() as db:
                record(db, Event("v%d" % index, "optimizer:live", "v%d:draft" % index,
                                 signal="raw_only", author="human_verified", raw="以后先给结论再给理由",
                                 scenario="development", occurred=day + "T00:00:00.000000+00:00"))
        learn(self.store, at="2026-11-25T00:00:00.000000+00:00")
        rule, = self.rows("SELECT * FROM preference_rules")
        self.assertEqual(rule["status"], "active")
        grades = {row["evidence_grade"] for row in self.rows("SELECT * FROM rule_evidence")}
        self.assertEqual(grades, {"qualified"})

    def test_sensitive_and_quoted_content_never_becomes_evidence(self):
        for label, text in (("key", "以后 sk_live_abcdefghijklmnop1234 都用这个"),
                            ("mail", "以后发到 test@example.com"),
                            ("path", "以后改 C:\\Users\\o\\secret\\a.py")):
            self.assertFalse(self.message(label, text, "2026-11-12"), label)
        self.message("quote", "以下摘自文档：「以后先用表格」", "2026-11-13")
        row = self.rows("SELECT * FROM optimization_events WHERE optimization_group_id='quote'")[0]
        self.assertEqual(json.loads(row["features_json"]).get("excerpts"), [])
        learn(self.store, at="2026-11-25T00:00:00.000000+00:00")
        row = self.rows("SELECT * FROM optimization_events WHERE optimization_group_id='quote'")[0]
        self.assertEqual(row["skip_reason"], "insufficient_evidence")
        self.assertFalse(self.rows("SELECT * FROM preference_rules"))

    def test_attribution_only_travels_with_raw_only(self):
        with self.assertRaises(ValueError):
            Event("g", "optimizer:live", "g:x", signal="candidate_choice",
                  raw="x", draft_author="user_selected_draft")
        with self.assertRaises(ValueError):
            Event("g", "optimizer:live", "g:y", signal="raw_only", author="human_verified",
                  raw="x", draft_author="user_selected_draft")
