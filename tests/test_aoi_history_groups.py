"""History import grouping, attribution counters and the open-vocabulary instruction."""

from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import unittest

from aoi.evidence import Event, record
from aoi.imports import preview
from aoi.learning import evidence_grade, learn
from aoi.semantic import SYSTEM, proposals
from aoi.store import Store

DRAFTS = ["草稿 %d：以后改写都先给结论" % index for index in range(66)]


def history_rows():
    return [{"ts": "2026-12-07T%02d:%02d:00" % (index // 60, index % 60),
             "draft": DRAFTS[index],
             "result": "结果 %d" % index} for index in range(66)]


class HistoryGroupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.history = self.root / "history.jsonl"
        with io.open(self.history, "w", encoding="utf-8", newline="\n") as handle:
            for row in history_rows():
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)

    def scalar(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchone()[0]

    def test_each_history_row_is_its_own_group(self):
        batch = preview(self.history, legacy=True, attested=True)
        self.assertEqual(len(batch.events), 66)
        groups = {event.group for event in batch.events}
        self.assertEqual(len(groups), 66)
        self.assertNotIn("legacy:unknown-group", groups)

    def test_reimport_adds_no_events_and_no_groups(self):
        batch = preview(self.history, legacy=True, attested=True)
        self.assertEqual(batch.commit(self.store), 66)
        events = self.scalar("SELECT count(*) FROM optimization_events")
        groups = self.scalar("SELECT count(DISTINCT optimization_group_id) FROM optimization_events")
        self.assertEqual((events, groups), (66, 66))

        again = preview(self.history, legacy=True, attested=True).commit(self.store)
        self.assertEqual(again, 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events"), events)
        self.assertEqual(self.scalar("SELECT count(DISTINCT optimization_group_id) FROM optimization_events"), groups)

    def test_one_conversation_stays_one_group(self):
        chat = self.root / "chat.json"
        messages = [{"schema_version": 1, "source_id": "fixture-chat", "conversation_id": "conv-1",
                     "event_id": "m%d" % index, "author": "human", "provenance": "human_message",
                     "occurred_at": "2026-12-07T0%d:00:00+00:00" % (index + 1),
                     "text": "以后改写都先给结论 %d" % index} for index in range(3)]
        chat.write_text(json.dumps(messages), encoding="utf-8")
        batch = preview(chat)
        self.assertEqual(len(batch.events), 3)
        self.assertEqual(len({event.group for event in batch.events}), 1)

    def test_attested_evidence_never_graduates_to_qualified(self):
        preview(self.history, legacy=True, attested=True).commit(self.store)
        learn(self.store, at="2026-12-20T00:00:00.000000+00:00")
        with self.store.read() as db:
            rows = db.execute("SELECT * FROM optimization_events").fetchall()
            grades = {row[0] for row in db.execute("SELECT DISTINCT evidence_grade FROM rule_evidence")}
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["author_kind"], "unknown")
            self.assertEqual(row["draft_author"], "user_attested")
            self.assertEqual(evidence_grade(row), "auxiliary")
        self.assertTrue(grades <= {"auxiliary"}, grades)

    def test_preview_counts_match_what_is_imported(self):
        batch = preview(self.history, legacy=True, attested=True, local_time=True)
        counts = batch.counts
        self.assertEqual(counts["seen"], 66)
        self.assertEqual(counts["human_verified"], 0)
        self.assertEqual(counts["user_attested"], 66)
        self.assertEqual(counts["user_selected_draft"], 0)
        self.assertEqual(counts["unknown"], 0)
        self.assertEqual(counts["non_human"], 0)
        self.assertEqual(counts["unknown_date"], 0)
        self.assertEqual(counts["trusted_date"], 66)
        self.assertEqual(counts["eligible"], 0, "attested rows must never count as verified")

        batch.commit(self.store)
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events"), counts["seen"] - counts["filtered"])

    def test_unattested_import_reports_unknown_not_attested(self):
        counts = preview(self.history, legacy=True).counts
        self.assertEqual(counts["user_attested"], 0)
        self.assertEqual(counts["unknown"], 66)
        self.assertEqual(counts["human_verified"], 0)


class SystemInstructionTests(unittest.TestCase):
    def test_instruction_no_longer_restricts_the_vocabulary(self):
        text = SYSTEM.lower()
        self.assertNotIn("approved vocabulary", text)
        for category in ("tone", "structure", "language", "constraint", "formatting"):
            self.assertIn(category, text)
        self.assertIn("open", text)

    def test_a_preference_outside_the_curated_topics_is_accepted(self):
        snapshot = {"quotes": ["以后都改用表格输出对比"], "source_field": "user_raw_input",
                    "evidence_type": "user_selected_draft",
                    "scope": ("global", "global", None, None, None)}
        row = {"id": 7, "author_kind": "unknown", "signal_type": "raw_only",
               "source_origin": "live_optimize", "provenance": "external_selection",
               "draft_author": "user_selected_draft"}
        payload = {"proposals": [{"operation": "propose_add", "rule_id": None, "scope_type": "global",
                                  "scenario_id": None, "project_id": None, "target_ai": None,
                                  "category": "formatting", "rule_text": "改用表格输出对比",
                                  "reason": "fixture",
                                  "evidence": [{"event_id": 7, "evidence_type": "user_selected_draft",
                                                "source_field": "user_raw_input", "polarity": "support",
                                                "source_excerpt": "以后都改用表格输出对比"}]}]}
        decision, = proposals(json.dumps(payload), {7: (row, snapshot)}, [])
        self.assertTrue(decision[2].startswith("open:"))
        self.assertEqual(decision[6], "改用表格输出对比")
