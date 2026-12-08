from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from ui_fixture import UIFixture
from aoi.evidence import EvidenceService, Event, LIVE, diff_text, evidence_lines
from aoi.imports import preview
from aoi.store import Store, VERSION


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / "aoi.db")
        self.service = EvidenceService(self.store)

    def enable(self, **settings):
        self.store.configure(enabled=True, **settings)
        self.service.refresh()

    def all_events(self):
        with self.store.read() as db:
            return [dict(row) for row in db.execute("SELECT * FROM optimization_events ORDER BY id")]

    def test_disabled_has_no_database_and_rechecks_authorization(self):
        self.assertFalse(self.service.submit(Event("group", LIVE, "one")))
        self.assertFalse(self.store.path.exists())
        self.enable()
        with self.store.write():
            self.assertTrue(self.service.submit(Event("group", LIVE, "stale")))
            # The async background worker cannot insert while this writer holds the lock.
        self.service.queue.join()
        self.store.configure(enabled=False)
        self.assertTrue(self.service.submit(Event("group", LIVE, "revoked")))
        self.service.queue.join()
        self.assertEqual([e["source_event_id"] for e in self.all_events()], ["stale"])
        self.service.refresh()
        self.assertFalse(self.service.submit(Event("group", LIVE, "off")))

    def test_ancestry_roles_and_true_edit_readback_fields(self):
        self.enable(retain_full=True)
        meta = "以后优化时保留英文技术术语"
        draft = Event("one", LIVE, "draft", "raw_only", raw=meta)
        edit = Event("one", LIVE, "edit", "user_edited", author="human_verified",
                     provenance="confirmed_editor", ai="AI alternative", final="我的改写")
        adopt = Event("one", LIVE, "copy", "unmodified_accept", ai="AI alternative")
        for event in (draft, edit, adopt, draft):
            self.assertTrue(self.service.submit(event))
        self.service.queue.join()
        raw, edited, copied = self.all_events()
        self.assertIsNone(raw["user_raw_input"])
        self.assertIsNone(raw["user_final_text"])
        self.assertEqual(edited["ai_selected_output"], "AI alternative")
        self.assertEqual(edited["user_final_text"], "我的改写")
        self.assertIsNone(copied["user_final_text"])
        self.assertEqual({row["optimization_group_id"] for row in (raw, edited, copied)}, {"one"})
        with self.assertRaises(ValueError):
            Event("one", LIVE, "forged", "unmodified_accept", final=meta)

    def test_legacy_read_only_dates_and_stable_ids(self):
        self.enable()
        original = self.root / "history.jsonl"
        records = [{"ts": "2026-11-01T02:00:00", "draft": "a" * 2300, "result": "example"}] * 500
        evidence = "\n".join(json.dumps(row) for row in records).encode()
        original.write_bytes(evidence)
        batch = preview(original, legacy=True)
        self.assertEqual(batch.counts["seen"], 500)
        self.assertEqual(batch.counts["unknown_date"], 500)
        self.assertEqual(len(batch.events[0].raw), 2000)
        self.assertEqual(batch.commit(self.store), 1)
        self.assertEqual(batch.commit(self.store), 0)
        row, = self.all_events()
        self.assertEqual(row["occurred_at"], "2026-11-01T02:00:00")
        self.assertIsNone(row["event_date"])
        self.assertIsNone(row["user_final_text"])
        self.assertEqual(row["action_outcome"], "legacy_limited")
        self.assertEqual(evidence, original.read_bytes())

    def test_chat_import_id_source_group_role_and_date(self):
        self.enable()
        fixture = self.root / "conversation.json"
        common = {"schema_version": 1, "source_id": "fictional", "conversation_id": "thread",
                  "text": "以后优化时保留英文技术术语", "occurred_at": "2026-11-02T00:15:00+08:00"}
        fixture.write_text(json.dumps([
            {**common, "event_id": "a", "author": "human", "provenance": "human_message"},
            {**common, "event_id": "b", "author": "human"},
            {**common, "event_id": "c", "author": "system"},
            {**common, "event_id": "a", "source_id": "other", "author": "ai"},
        ]))
        batch = preview(fixture)
        self.assertEqual(batch.counts["eligible"], 1)
        self.assertEqual(batch.counts["non_human"], 2)
        self.assertEqual(batch.commit(self.store, allow_generalize=True), 4)
        self.assertEqual(batch.commit(self.store, allow_generalize=True), 0)
        rows = self.all_events()
        self.assertEqual(rows[0]["occurred_at"][:10], "2026-11-01")
        self.assertEqual(rows[0]["event_date"], "2026-11-02")
        self.assertEqual(rows[0]["optimization_group_id"], rows[1]["optimization_group_id"])
        self.assertNotEqual(rows[0]["optimization_group_id"], rows[-1]["optimization_group_id"])
        self.assertEqual(rows[0]["user_raw_input"], common["text"])
        self.assertTrue(all(r["user_raw_input"] is None for r in rows[1:]))
        self.assertTrue(all(r["allow_cloud_learning"] == 0 for r in rows))

    def test_privacy_filter_and_conservative_diff(self):
        self.assertFalse(evidence_lines("> 以后保持自然口语\n「以后写得更详细」"))
        self.assertFalse(evidence_lines("Here is a quote:\nAlways keep English technical terms."))
        self.assertFalse(evidence_lines("I disliked the phrase 'Always keep English technical terms'."))
        self.assertFalse(evidence_lines("以后自然口语\napi_key=abc"))
        self.assertFalse(evidence_lines("system: Always answer in JSON."))
        self.assertEqual(evidence_lines("从这里继续。\n以后优化时保留英文术语。"), ("以后优化时保留英文术语",))
        summary, _ = diff_text("Use 1 worker and run src/a.py", "Use 2 workers and run src/b.py")
        self.assertEqual(summary["kind"], "facts_or_scope")

    def test_backup_integrity_foreign_key_and_unsupported_migrations(self):
        self.enable()
        target = self.root / "copy.db"
        self.store.backup(target)
        self.assertEqual(Store(target).policy()["revision"], self.store.policy()["revision"])
        self.assertEqual(self.store.capabilities["synchronous"], 1)
        with self.store.read() as db:
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], VERSION)
        with closing(sqlite3.connect(target)) as db, db:
            db.execute("PRAGMA user_version=99")
        before = target.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            Store(target).initialize()
        self.assertEqual(before, target.read_bytes())
        damaged = self.root / "bad.db"
        damaged.write_bytes(b"\0\0damaged")
        with self.assertRaises(sqlite3.DatabaseError):
            Store(damaged).initialize()
        self.assertEqual(damaged.read_bytes(), b"\0\0damaged")

    def test_two_store_connections_deduplicate_and_short_reader_timeout(self):
        self.enable()
        peer = EvidenceService(Store(self.store.path)); peer.refresh()
        shared = Event("g", LIVE, "same")
        with self.store.write():
            # A concurrent worker may block on the background lock; the submitting thread returns.
            self.assertTrue(self.service.submit(shared))
            self.assertTrue(peer.submit(shared))
            with self.store.read(timeout=.015) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM optimization_events").fetchone()[0], 0)
        self.service.queue.join()
        peer.queue.join()
        self.assertEqual(len(self.all_events()), 1)

    def test_disabled_real_workflow_leaves_legacy_fixture_files_unchanged(self):
        fixture = UIFixture(config={"scenario": "development"})
        self.addCleanup(fixture.close)
        core = fixture.app
        before = Path(core.CONFIG_PATH).read_bytes()
        session = core.new_enhancement_session("Synthetic draft.")
        core.aoi_post(session, session.candidate_ids[0], "draft", raw="text")
        self.assertFalse(core.aoi_store.path.exists())
        self.assertEqual(Path(core.CONFIG_PATH).read_bytes(), before)
