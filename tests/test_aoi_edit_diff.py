"""F5 edit-diff learning: a repeated edit becomes a governed preference."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from aoi.adaptation import compile_snapshot
from aoi.evidence import Event, behavior_signals, diff_text, record
from aoi.learning import behavior_evidence, event_details, evidence_grade, forget, govern, learn
from aoi.store import Store

START = "2026-11-25T00:00:00.000000+00:00"
DAYS = ["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-14",
        "2026-11-15", "2026-11-16"]


class EditDiffTests(unittest.TestCase):
    """The classifier itself: names what changed, never why."""

    def kinds(self, before, after):
        summary, parts = diff_text(before, after)
        return summary, parts

    def test_pure_insertion_and_deletion(self):
        summary, parts = self.kinds("先给结论。", "先给结论。再给理由。")
        self.assertIn("insertion", summary["edits"])
        self.assertIn("再给理由。", parts["inserted"])

        summary, parts = self.kinds("当然可以！先给结论。", "先给结论。")
        self.assertIn("deletion", summary["edits"])
        self.assertIn("当然可以", parts["deleted"])

    def test_replacement_and_reorder(self):
        summary, _ = self.kinds("先给结论，再给理由。", "先给理由，再给结论。")
        self.assertTrue({"replacement", "reorder", "formatting"} & set(summary["edits"]))

        summary, _ = self.kinds("A 步骤\nB 步骤", "B 步骤\nA 步骤")
        self.assertIn("reorder", summary["edits"])

    def test_formatting_and_flattening(self):
        summary, _ = self.kinds("- 甲\n- 乙\n- 丙", "甲、乙、丙三点。")
        self.assertIn("formatting", summary["edits"])
        self.assertLess(summary["after"]["lists"], summary["before"]["lists"])

    def test_compression_and_expansion(self):
        summary, _ = self.kinds("这是一段很长的说明文字，用来描述同一件事的很多细节。", "简述。")
        self.assertIn("compression", summary["edits"])
        summary, _ = self.kinds("简述。", "这是一段很长的说明文字，用来展开同一件事的很多细节。")
        self.assertIn("expansion", summary["edits"])

    def test_facts_and_scope_win_over_style(self):
        summary, _ = self.kinds("版本 1.2.3 保持不变", "版本 1.3.0 已升级")
        self.assertEqual(summary["kind"], "facts_or_scope")
        self.assertIn("facts_or_scope", summary["edits"])

    def test_code_and_logs_are_marked_technical(self):
        summary, _ = self.kinds("def f(x):\n    return x", "def f(x):\n    return x + 1")
        self.assertTrue(summary["technical"])

    def test_identical_text_is_uncertain_not_a_signal(self):
        summary, parts = self.kinds("一样的文本", "一样的文本")
        self.assertEqual(parts["inserted"], "")
        self.assertEqual(parts["deleted"], "")


class BehaviorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace,allow_generalize) VALUES('optimizer:live',1)")

    def edit(self, group, day, before, after, *, scenario="development", raw=None):
        """Exactly what the candidate editor posts at src/ui/qt/runtime.py:384."""
        with self.store.write() as db:
            return record(db, Event(group, "optimizer:live", "%s:edit" % group,
                                    signal="user_edited", author="human_verified",
                                    provenance="confirmed_editor", ai=before, final=after,
                                    raw=raw, action="edit", outcome="confirmed", scenario=scenario,
                                    occurred=day + "T09:00:00.000000+00:00"))

    def repeat(self, before, after, count=5, name="g"):
        for index in range(count):
            self.edit("%s%d" % (name, index), DAYS[index % len(DAYS)], before, after)

    def rules(self):
        with self.store.read() as db:
            return db.execute("SELECT * FROM preference_rules").fetchall()

    def by_topic(self, topic):
        return [rule for rule in self.rules() if rule["topic"] == topic]

    # --- positive path -------------------------------------------------

    def test_repeated_opening_removal_becomes_a_preference(self):
        self.repeat("当然可以！以下是改写后的文本。\n\n先给结论。", "先给结论。")
        learn(self.store, at=START)
        rule, = self.by_topic("no_opening_filler")
        self.assertEqual(rule["status"], "active")
        self.assertEqual(rule["category"], "tone")
        with self.store.read() as db:
            grades = {row[0] for row in db.execute("SELECT DISTINCT evidence_grade FROM rule_evidence")}
        self.assertEqual(grades, {"auxiliary"})

    def test_repeated_heading_removal_becomes_a_preference(self):
        self.repeat("# 改写结果\n\n先给结论，再给理由。", "先给结论，再给理由。")
        learn(self.store, at=START)
        rule, = self.by_topic("no_headings")
        self.assertEqual(rule["status"], "active")

    def test_list_flattened_to_prose_yields_a_structure_rule(self):
        self.repeat("- 甲\n- 乙\n- 丙", "甲、乙、丙三点。")
        learn(self.store, at=START)
        rule, = self.by_topic("no_lists")
        self.assertEqual(rule["status"], "active")
        self.assertEqual(rule["category"], "formatting")

    def test_restored_english_terms_yield_a_language_rule(self):
        # The draft already said Redis; the AI translated it away and the user put it back.
        for index in range(5):
            self.edit("t%d" % index, DAYS[index], "请使用缓存来保存数据。",
                      "请使用 Redis 缓存来保存数据。", raw="请使用 Redis 缓存来保存数据。")
        learn(self.store, at=START)
        rule, = self.by_topic("english_terms")
        self.assertEqual(rule["status"], "active")
        self.assertEqual(rule["category"], "language")

    def test_a_new_english_word_is_not_a_restored_term(self):
        # Nothing in the draft mentions Redis, so this is new content, not a correction.
        self.repeat("请使用缓存来保存数据。", "请使用 Redis 缓存来保存数据。", name="n")
        learn(self.store, at=START)
        self.assertFalse(self.by_topic("english_terms"))

    def test_deleting_list_items_is_not_a_paragraph_preference(self):
        self.repeat("- 甲项内容\n- 乙项内容\n- 丙项内容", "甲项内容。", name="d")
        learn(self.store, at=START)
        self.assertFalse(self.by_topic("no_lists"))

    def test_promoted_rule_reaches_the_next_rewrite_request(self):
        self.store.configure(apply=True)
        self.repeat("当然可以！以下是改写后的文本。\n\n先给结论。", "先给结论。")
        learn(self.store, at=START)
        snapshot = compile_snapshot(self.store, "先给结论。", "development", at=START)
        self.assertIsNotNone(snapshot)
        self.assertIn("Skip the opening pleasantry", snapshot.content)

    # --- negative path -------------------------------------------------

    def test_deleting_task_content_makes_no_style_rule(self):
        self.repeat("请运行 pytest 并把结果贴给我。", "请把结果贴给我。")
        learn(self.store, at=START)
        self.assertFalse(self.rules(), [(rule["topic"], rule["rule_text"]) for rule in self.rules()])

    def test_a_single_edit_never_promotes(self):
        self.edit("one", DAYS[0], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        learn(self.store, at=START)
        rule, = self.by_topic("no_opening_filler")
        self.assertEqual(rule["status"], "candidate")

    def test_untouched_ai_text_is_not_user_style(self):
        text = "以后不要用 emoji。保持简洁。"
        # An unchanged draft is not an edit at all; the event model refuses it outright.
        with self.assertRaises(ValueError):
            self.edit("same", DAYS[0], text, text)
        learn(self.store, at=START)
        self.assertFalse(self.rules())

    def test_repeated_edits_in_one_group_count_once(self):
        for index in range(4):
            self.edit("same-group", DAYS[index], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        learn(self.store, at=START)
        rule, = self.by_topic("no_opening_filler")
        self.assertEqual(rule["status"], "candidate")

    def test_truncated_diffs_are_not_mined(self):
        long_ai = "当然可以！" + ("内容。" * 800)
        long_final = ("内容。" * 800)
        self.edit("trunc", DAYS[0], long_ai, long_final)
        summary, parts = diff_text(long_ai, long_final)
        self.assertTrue(summary["truncated"])
        self.assertEqual(behavior_signals(long_ai, long_final, summary, parts["deleted"]), ())
        learn(self.store, at=START)
        self.assertFalse(self.rules())

    def test_revoked_source_stops_learning(self):
        self.repeat("当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        with self.store.read() as db:
            self.assertEqual(len(db.execute("SELECT * FROM optimization_events").fetchall()), 5)
        with self.store.write() as db:
            db.execute("DELETE FROM source_grants WHERE namespace='optimizer:live'")
        # Revocation cascades: the events of a revoked source are gone, not merely skipped.
        with self.store.read() as db:
            self.assertFalse(db.execute("SELECT * FROM optimization_events").fetchall())
        learn(self.store, at=START)
        self.assertFalse(self.rules())

    def test_secrets_are_never_stored_for_learning(self):
        stored = self.edit("secret", DAYS[0], "当然可以！结果如下。\n\n结论。",
                           "结论。密钥 sk_live_abcdefghijklmnop1234")
        self.assertFalse(stored)
        learn(self.store, at=START)
        self.assertFalse(self.rules())

    def test_grade_of_an_edit_is_qualified_but_behaviour_is_auxiliary(self):
        self.edit("one", DAYS[0], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        with self.store.read() as db:
            row = db.execute("SELECT * FROM optimization_events").fetchone()
        self.assertEqual(evidence_grade(row), "qualified")
        self.assertEqual(event_details(row), ("user_edit", "validated_diff"))
        self.assertTrue(behavior_evidence(row))
        learn(self.store, at=START)
        with self.store.read() as db:
            grades = {r[0] for r in db.execute("SELECT DISTINCT evidence_grade FROM rule_evidence")}
        self.assertEqual(grades, {"auxiliary"})


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "aoi.db")
        self.store.configure(enabled=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace,allow_generalize) VALUES('optimizer:live',1)")

    def edit(self, group, day, before, after):
        with self.store.write() as db:
            record(db, Event(group, "optimizer:live", "%s:e" % group, signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=before, final=after, action="edit", outcome="confirmed",
                             scenario="development", occurred=day + "T09:00:00.000000+00:00"))

    def rules(self):
        with self.store.read() as db:
            return db.execute("SELECT * FROM preference_rules").fetchall()

    def test_auxiliary_counter_evidence_blocks_promotion(self):
        for index in range(5):
            self.edit("g%d" % index, DAYS[index], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        learn(self.store, at=START)
        rule, = [r for r in self.rules() if r["topic"] == "no_opening_filler"]
        self.assertEqual(rule["status"], "active")

        # Two later days of auxiliary contradiction, attached directly so the governance
        # rule itself is under test rather than the edit detector.
        for index, day in enumerate((DAYS[5], DAYS[6])):
            with self.store.write() as db:
                record(db, Event("c%d" % index, "optimizer:live", "c%d:draft" % index,
                                 signal="raw_only", raw="结论先行。再加一句客套。",
                                 scenario="development", draft_author="user_selected_draft",
                                 occurred=day + "T09:00:00.000000+00:00"))
                event_id = db.execute(
                    "SELECT id FROM optimization_events WHERE optimization_group_id=?",
                    ("c%d" % index,)).fetchone()[0]
                db.execute("""INSERT INTO rule_evidence(rule_id,event_id,polarity,evidence_type,
                              source_field,source_excerpt,evidence_grade)
                              VALUES(?,?,'contradict','user_edit','user_raw_input',?, 'auxiliary')""",
                           (rule["id"], event_id, "结论先行。再加一句客套。"))
        with self.store.write() as db:
            from aoi.learning import govern as run_govern
            run_govern(db, at=START)
        rule, = [r for r in self.rules() if r["topic"] == "no_opening_filler"]
        self.assertTrue(rule["conflict_hold"], "auxiliary contradiction must not be ignored")
        self.assertEqual(rule["status"], "active", "auxiliary contradiction must not deprecate")

    def test_forget_suppresses_the_rule(self):
        for index in range(5):
            self.edit("g%d" % index, DAYS[index], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        learn(self.store, at=START)
        rule, = [r for r in self.rules() if r["topic"] == "no_opening_filler"]
        forget(self.store, rule["id"])
        self.edit("after", DAYS[6], "当然可以！以下是改写。\n\n结论先行。", "结论先行。")
        learn(self.store, at=START)
        remaining = [r for r in self.rules() if r["topic"] == "no_opening_filler" and r["status"] != "deprecated"]
        self.assertLessEqual(len(remaining), 1)
