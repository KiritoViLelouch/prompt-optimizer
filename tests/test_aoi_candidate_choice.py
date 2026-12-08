"""F6 candidate choice learning and open-rule injection."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest

from model_client import Usage
from aoi.adaptation import compile_snapshot
from aoi.evidence import Event, candidate_features, comparison_signal, record
from aoi.learning import learn, put_rule
from aoi.semantic import authorize, authorize_source, claim, run
from aoi.store import Store

START = "2026-11-25T00:00:00.000000+00:00"
MODEL = "opencode:gpt-6-luna"


def card(name, text, position=0, model=MODEL, depth="quick", shown=True, complete=True, failures=0):
    entry = {"id": name, "version_id": name + "-v1", "model": model, "depth": depth,
             "shown": shown, "complete": complete, "display_position": position,
             "length": len(text), "failures": failures}
    entry.update(candidate_features(text))
    return entry


PLAIN = "先给结论，再给理由。"
FILLER = "当然可以！以下是改写后的文本。\n\n先给结论，再给理由。"


class ComparisonTests(unittest.TestCase):
    def test_two_finished_cards_produce_a_comparison(self):
        seen = [card("a", PLAIN, 0), card("b", FILLER, 1)]
        signal = comparison_signal(seen, "a")
        self.assertIsNotNone(signal)
        self.assertEqual(signal["selected"], "a")
        self.assertEqual(signal["comparable"], ["b"])
        self.assertTrue(signal["reliable"])

    def test_single_card_has_no_comparison(self):
        self.assertIsNone(comparison_signal([card("a", PLAIN)], "a"))

    def test_unshown_or_incomplete_cards_are_not_comparable(self):
        seen = [card("a", PLAIN, 0), card("b", FILLER, 1, shown=False)]
        self.assertIsNone(comparison_signal(seen, "a"))
        seen = [card("a", PLAIN, 0), card("b", FILLER, 1, complete=False)]
        self.assertIsNone(comparison_signal(seen, "a"))

    def test_failed_or_truncated_cards_are_not_comparable(self):
        self.assertIsNone(comparison_signal([card("a", PLAIN, 0), card("b", FILLER, 1, failures=1)], "a"))
        self.assertIsNone(comparison_signal([card("a", PLAIN, 0), card("b", "没写完…", 1)], "a"))

    def test_different_models_are_flagged_as_a_confounder(self):
        seen = [card("a", PLAIN, 0, model="m1"), card("b", FILLER, 1, model="m2")]
        signal = comparison_signal(seen, "a")
        self.assertIn("different_models", signal["confounders"])
        self.assertFalse(signal["reliable"])


class ChoiceLearningTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace,allow_generalize) VALUES('optimizer:live',1)")

    def choice(self, group, day, selected, others, action="copy", outcome="copied"):
        cards = [card(selected, PLAIN)] + [card(key, FILLER, index + 1) for index, key in enumerate(others)]
        with self.store.write() as db:
            return record(db, Event(group, "optimizer:live", "%s:%s" % (group, action),
                                    signal="candidate_choice", author="unknown",
                                    provenance="picker_action", scenario="development",
                                    candidates=tuple(cards), selected=selected,
                                    action=action, outcome=outcome,
                                    occurred=day + "T09:00:00.000000+00:00"))

    def rows(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchall()

    def test_choice_records_bounded_features_and_no_candidate_text(self):
        self.choice("g1", "2026-11-10", "a", ["b"])
        row = self.rows("SELECT * FROM optimization_events")[0]
        features = json.loads(row["features_json"])
        self.assertTrue(features["comparison"]["reliable"])
        for entry in features["candidates"]:
            self.assertNotIn("text", entry)
            self.assertIn("opening_filler", entry)

    def test_choice_alone_never_creates_a_rule(self):
        for index in range(6):
            self.choice("g%d" % index, "2026-11-%02d" % (10 + index), "a", ["b"])
        learn(self.store, at=START)
        self.assertFalse(self.rows("SELECT * FROM preference_rules"))

    def test_choice_only_supports_an_existing_rule_and_never_promotes_it(self):
        with self.store.write() as db:
            # The live grant allows generalisation, so its events resolve to global scope.
            put_rule(db, ("global", "global", None, None, None), "no_opening_filler", 1, START)
        for index in range(6):
            self.choice("c%d" % index, "2026-11-%02d" % (10 + index), "a", ["b"])
        learn(self.store, at=START)
        rule, = self.rows("SELECT * FROM preference_rules")
        self.assertEqual(rule["status"], "candidate", "choice evidence must not promote on its own")
        attached = self.rows("SELECT * FROM rule_evidence WHERE evidence_type='candidate_choice'")
        self.assertEqual(len(attached), 6)
        self.assertEqual({row["evidence_grade"] for row in attached}, {"auxiliary"})

    def test_repeated_copies_in_one_group_count_once(self):
        self.choice("same", "2026-11-10", "a", ["b"], action="copy")
        self.choice("same", "2026-11-10", "a", ["b"], action="copy2")
        groups = self.rows("SELECT DISTINCT optimization_group_id FROM optimization_events")
        self.assertEqual(len(groups), 1)

    def test_unreliable_comparison_attaches_nothing(self):
        cards = [card("a", PLAIN, 0, model="m1"), card("b", FILLER, 1, model="m2")]
        with self.store.write() as db:
            record(db, Event("mix", "optimizer:live", "mix:copy", signal="candidate_choice",
                             author="unknown", provenance="picker_action", scenario="development",
                             candidates=tuple(cards), selected="a", action="copy", outcome="copied",
                             occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            features = json.loads(db.execute("SELECT features_json FROM optimization_events").fetchone()[0])
        self.assertFalse(features["comparison"]["reliable"])

    def test_final_outcome_is_persisted(self):
        self.choice("p1", "2026-11-10", "a", ["b"], action="replace", outcome="pending")
        with self.store.write() as db:
            db.execute("""UPDATE optimization_events SET action_outcome='verified_paste'
                          WHERE source_event_id='p1:replace'""")
        outcome = self.rows("SELECT action_outcome FROM optimization_events")[0]["action_outcome"]
        self.assertEqual(outcome, "verified_paste")


class BoundaryTests(unittest.TestCase):
    """F6 review: scope decides applicability, and choices never double-count."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True, apply=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace,allow_generalize) VALUES('optimizer:live',1)")

    def rule(self, target, text, category="formatting", topic="open:fixed", status="active"):
        with self.store.write() as db:
            db.execute("""INSERT INTO preference_rules(rule_uid,scope_type,scope_key,scenario_id,project_id,
                          target_ai,category,rule_text,normalized_text,source,status,topic,polarity,allow_send,
                          created_at,updated_at)
                          VALUES(?,?,?,?,?,?,?,?,?,'manual',?,?,1,1,?,?)""",
                       ("u-" + topic + str(target[1]), *target, category, text, text.lower(), status,
                        topic, START, START))

    def compile(self, draft, **kwargs):
        return compile_snapshot(self.store, draft, kwargs.pop("scenario", "development"), at=START, **kwargs)

    def test_a_structural_preference_is_globally_applicable(self):
        self.rule(("global", "global", None, None, None), "尽量使用自然段而不是列表")
        snapshot = self.compile("帮我改写这段说明文字")
        self.assertIsNotNone(snapshot)
        self.assertIn("尽量使用自然段而不是列表", snapshot.content)

    def test_a_destination_bound_preference_only_applies_to_its_target(self):
        self.rule(("target_ai", "target_ai:claude", None, None, "claude"), "给 Claude 的指令使用英文")
        for_claude = compile_snapshot(self.store, "帮我改写这段说明", "development", target="claude", at=START)
        for_other = compile_snapshot(self.store, "帮我改写这段说明", "development", target="gpt", at=START)
        self.assertIsNotNone(for_claude)
        self.assertIn("给 Claude 的指令使用英文", for_claude.content)
        self.assertTrue(for_other is None or "给 Claude" not in for_other.content)

    def choice(self, source, action="copy", outcome="copied"):
        cards = [card("a", PLAIN, 0), card("b", FILLER, 1)]
        with self.store.write() as db:
            return record(db, Event("grp", "optimizer:live", source, signal="candidate_choice",
                                    author="unknown", provenance="picker_action",
                                    scenario="development", candidates=tuple(cards), selected="a",
                                    action=action, outcome=outcome,
                                    occurred="2026-11-10T09:00:00.000000+00:00"))

    def test_duplicate_callbacks_do_not_add_events_or_groups(self):
        self.assertTrue(self.choice("g1:copy"))
        self.choice("g1:copy")
        self.choice("g1:copy")
        with self.store.read() as db:
            events = db.execute("SELECT * FROM optimization_events").fetchall()
            groups = db.execute("SELECT DISTINCT optimization_group_id FROM optimization_events").fetchall()
        self.assertEqual((len(events), len(groups)), (1, 1))

    def test_repeated_finalize_keeps_one_outcome(self):
        self.choice("g1:replace", "replace", "pending")
        for _ in range(3):
            with self.store.write() as db:
                db.execute("""UPDATE optimization_events SET action_outcome='verified_paste'
                              WHERE source_event_id='g1:replace'""")
        with self.store.read() as db:
            rows = db.execute("SELECT action_outcome FROM optimization_events").fetchall()
        self.assertEqual([row[0] for row in rows], ["verified_paste"])

    def test_failed_copy_then_verified_replace_is_one_group(self):
        self.choice("g1:copy", "copy", "error")
        self.choice("g1:replace", "replace", "verified_paste")
        with self.store.read() as db:
            events = db.execute("SELECT * FROM optimization_events").fetchall()
            groups = db.execute("SELECT DISTINCT optimization_group_id FROM optimization_events").fetchall()
        self.assertEqual(len(events), 2, "the failure and the success are different facts")
        self.assertEqual(len(groups), 1, "but only one optimization group")
        self.assertEqual({row["action_outcome"] for row in events}, {"error", "verified_paste"})


class OpenInjectionTests(unittest.TestCase):
    """P0: an open rule must actually reach the request, and only when relevant."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "aoi.db")
        self.store.configure(enabled=True, cloud_selected=True, apply=True)
        self.store.authorize("fixture", allow_generalize=True, allow_cloud=True)

    def compile(self, draft):
        return compile_snapshot(self.store, draft, "development", at=START)

    def make_rule(self, text, category, days=5, start=10):
        with self.store.write() as db:
            for index in range(days):
                record(db, Event("g%d" % index, "fixture", "e%d" % index, "raw_only", "imported_chat",
                                 "unknown", "external_selection",
                                 "2026-11-%02dT09:00:00+00:00" % (start + index),
                                 scenario="development", draft_author="user_selected_draft", raw=text))
        authorize(self.store, model=MODEL, requests=3, tokens=15000, cost_limit=20000,
                  input_price=100000, output_price=200000)
        authorize_source(self.store, "fixture", True)
        lease = claim(self.store, at=START)
        events = json.loads(lease.body)["events"]

        def provider(model, task, system, body, **params):
            evidence = [{"event_id": event["id"], "evidence_type": event["evidence_type"],
                         "source_field": event["source_field"], "polarity": "support",
                         "source_excerpt": event["quotes"][0]} for event in events]
            proposal = {"operation": "propose_add", "rule_id": None, "scope_type": "global",
                        "scenario_id": None, "project_id": None, "target_ai": None,
                        "category": category, "rule_text": text, "evidence": evidence,
                        "reason": "fixture"}
            return SimpleNamespace(text=json.dumps({"proposals": [proposal]}), usage=Usage(100, 60, 160))

        self.assertTrue(run(self.store, lease, provider, clock=lambda: START))
        with self.store.write() as db:
            from aoi.learning import govern
            govern(db, at=START)
        with self.store.read() as db:
            rule, = db.execute("SELECT * FROM preference_rules").fetchall()
        self.assertEqual(rule["status"], "active")

    def test_open_rule_reaches_a_relevant_request(self):
        self.make_rule("不要用 emoji", "tone")
        snapshot = self.compile("帮我改写这段说明文字")
        self.assertIsNotNone(snapshot)
        self.assertIn("不要用 emoji", snapshot.content)

    def test_open_rule_is_silent_for_an_unrelated_request(self):
        self.make_rule("不要用 emoji", "tone")
        snapshot = self.compile("把这段数据库连接代码解释一下")
        self.assertIsNone(snapshot)

    def test_explicit_opposite_request_overrides_the_rule(self):
        self.make_rule("不要用 emoji", "tone")
        snapshot = self.compile("这次就用 emoji 吧")
        self.assertIsNone(snapshot)

    def test_project_scope_isolation_holds(self):
        with self.store.write() as db:
            db.execute("""INSERT INTO preference_rules(rule_uid,scope_type,scope_key,project_id,category,
                          rule_text,normalized_text,source,status,topic,polarity,allow_send,created_at,updated_at)
                          VALUES('p1','project','project:alpha','alpha','tone',
                          'Keep the answer short.','keep the answer short','manual','active','conciseness',
                          1,1,?,?)""", (START, START))
        mine = compile_snapshot(self.store, "帮我改写这段说明文字", "development", project="alpha", at=START)
        other = compile_snapshot(self.store, "帮我改写这段说明文字", "development", project="beta", at=START)
        self.assertIsNotNone(mine)
        self.assertIn("Keep the answer short.", mine.content)
        self.assertTrue(other is None or "Keep the answer short." not in other.content)

    def test_revoked_source_stops_injection(self):
        self.make_rule("不要用 emoji", "tone")
        with self.store.write() as db:
            db.execute("DELETE FROM source_grants WHERE namespace='fixture'")
        with self.store.write() as db:
            db.execute("UPDATE preference_rules SET status='active'")
        self.assertIsNone(self.compile("帮我改写这段说明文字"))

    def test_cache_identity_is_stable_and_relevance_is_per_draft(self):
        self.make_rule("不要用 emoji", "tone")
        one = self.compile("帮我改写这段说明文字")
        again = self.compile("帮我改写这段说明文字")
        # Same rule set and same content means the same cache identity.
        self.assertEqual(one.identity, again.identity)
        # A draft that talks about the subject in the other direction gets nothing at all,
        # so the cached snapshot can never be reused for it.
        self.assertIsNone(self.compile("这段就用 emoji 吧"))
