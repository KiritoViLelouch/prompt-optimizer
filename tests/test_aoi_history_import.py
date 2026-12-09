"""History import with the user's own attestation statement."""

from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import unittest

from aoi.evidence import timestamp
from aoi.imports import preview
from aoi.store import Store, VERSION

ROWS = [
    {"ts": "2026-12-07T01:39:18", "draft": "帮我看看这个脚本 然后", "result": "请阅读并检查这个脚本。"},
    {"ts": "2026-12-07T02:13:25", "draft": "以后改写都先给结论", "result": "先给结论，再给理由。"},
    {"ts": "not-a-date", "draft": "把表格列出来对比", "result": "用表格比较。"},
    {"ts": "2026-12-07T03:00:00", "draft": "密钥 sk_live_abcdefghijklmnop1234 放哪", "result": "x"},
]


class HistoryImportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "history.jsonl"
        with io.open(self.file, "w", encoding="utf-8", newline="\n") as handle:
            for row in ROWS:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)

    def batch(self, **kwargs):
        return preview(self.file, legacy=True, **kwargs)

    def rows(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchall()

    def test_default_import_attributes_nothing(self):
        batch = self.batch()
        self.assertEqual(batch.counts["attested"], 0)
        self.assertEqual(batch.counts["eligible"], 0)
        self.assertEqual(batch.counts["unknown_author"], 3)
        self.assertTrue(all(event.author == "unknown" for event in batch.events))
        self.assertTrue(all(event.draft_author is None for event in batch.events))

    def test_attested_import_uses_user_attested_not_human_verified(self):
        batch = self.batch(attested=True)
        self.assertTrue(all(event.author == "unknown" for event in batch.events))
        self.assertTrue(all(event.draft_author == "user_attested" for event in batch.events))
        self.assertTrue(all(event.provenance == "user_attested_history" for event in batch.events))
        self.assertEqual(batch.counts["eligible"], 0)

    def test_ai_result_stays_on_its_own_column(self):
        batch = self.batch(attested=True)
        adoption = [event for event in batch.events if event.raw.startswith("帮我看看")]
        self.assertEqual(adoption[0].ai, "请阅读并检查这个脚本。")
        self.assertNotEqual(adoption[0].ai, adoption[0].raw)

    def test_local_time_assumption_marks_the_timestamp_trusted(self):
        plain = [event for event in self.batch(attested=True).events if event.occurred == "2026-12-07T01:39:18"]
        self.assertEqual(timestamp(plain[0].occurred)[2], "unknown")

        batch = self.batch(attested=True, local_time=True)
        self.assertEqual(batch.counts["local_time_assumed"], 1)
        assumed = [event for event in batch.events if event.provenance == "user_attested_local"]
        self.assertTrue(assumed)
        occurred, day, quality = timestamp(assumed[0].occurred)
        self.assertEqual(quality, "trusted")
        self.assertEqual(day, "2026-12-07")

    def test_unknown_date_stays_unknown(self):
        batch = self.batch(attested=True, local_time=True)
        broken = [event for event in batch.events if event.raw.startswith("把表格")]
        self.assertIsNone(timestamp(broken[0].occurred)[1])
        batch.commit(self.store)
        row = self.rows("SELECT * FROM optimization_events WHERE user_raw_input LIKE '%表格%'")
        self.assertTrue(row)
        for record_row in row:
            self.assertEqual(record_row["timestamp_quality"], "unknown")
            self.assertIsNone(record_row["event_date"])

    def test_sensitive_rows_are_filtered(self):
        batch = self.batch(attested=True)
        self.assertEqual(batch.counts["seen"], 4)
        self.assertEqual(len(batch.events), 3)
        self.assertEqual(batch.counts["filtered"], 1)
        self.assertFalse(any("sk_live" in (event.raw or "") for event in batch.events))

    def test_commit_is_idempotent(self):
        batch = self.batch(attested=True)
        first = batch.commit(self.store)
        second = batch.commit(self.store)
        self.assertEqual(first, 3)
        self.assertEqual(second, 0)
        self.assertEqual(len(self.rows("SELECT * FROM optimization_events")), 3)

    def test_cloud_learning_needs_its_own_authorization(self):
        batch = self.batch(attested=True)
        batch.commit(self.store)
        for row in self.rows("SELECT * FROM optimization_events"):
            self.assertEqual(row["allow_cloud_learning"], 0)
        self.assertEqual(VERSION, 6)

    def test_dry_run_reports_attribution_and_date_quality(self):
        batch = self.batch(attested=True, local_time=True)
        self.assertEqual(batch.counts["seen"], 4)
        self.assertEqual(batch.counts["filtered"], 1)
        self.assertEqual(batch.counts["unknown_date"], 1)
        self.assertEqual(len(batch.dates), 1)
