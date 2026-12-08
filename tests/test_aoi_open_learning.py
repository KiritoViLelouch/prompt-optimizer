"""Open-ended preference learning: rules outside the six curated topics."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest

from model_client import Usage
from aoi.evidence import Event, record
from aoi.learning import (forget, govern, learn, normalize, open_polarity, open_topic, overlaps,
                          put_rule, rule_identity, suppressed)
from aoi.semantic import authorize, authorize_source, claim, proposals, run
from aoi.store import Store, VERSION

START = "2026-11-12T00:00:00.000000+00:00"
MODEL = "opencode:gpt-6-luna"

# One per category, none of them part of the six curated topics.
NEW_PREFERENCES = [
    ("formatting", "用表格比较"),
    ("constraint", "控制在 200 字以内"),
    ("language", "优先使用中文"),
    ("tone", "不要用 emoji"),
    ("structure", "Always wrap SQL in a transaction"),
    ("constraint", "以后 code review 都先看 error handling"),
]


class OpenTopicTests(unittest.TestCase):
    def test_topic_is_stable_and_negation_is_polarity(self):
        self.assertEqual(open_topic("不要用 emoji"), open_topic("用 emoji"))
        self.assertEqual(open_polarity("不要用 emoji"), -1)
        self.assertEqual(open_polarity("用 emoji"), 1)
        self.assertNotEqual(open_topic("用表格比较"), open_topic("优先使用中文"))

    def test_normalization_merges_the_same_preference(self):
        self.assertEqual(open_topic("不要用emoji"), open_topic("不要用 emoji！"))
        self.assertEqual(open_topic("优先使用中文"), open_topic("优先使用中文。"))

    def test_open_rule_identity_requires_a_controlled_category(self):
        text, category = rule_identity(open_topic("用表格比较"), 1, "用表格比较", "formatting")
        self.assertEqual((text, category), ("用表格比较", "formatting"))
        self.assertEqual(rule_identity(open_topic("x"), 1, "x", "nonsense"), (None, None))
        self.assertEqual(rule_identity(open_topic("x"), 1, "", "tone"), (None, None))
        self.assertEqual(rule_identity("open:abc", 1, "x" * 200, "tone"), (None, None))

    def test_overlap_guard_rejects_an_unrelated_quote(self):
        self.assertTrue(overlaps("不要用 emoji", "以后不要用 emoji 就行"))
        self.assertFalse(overlaps("优先使用中文", "以后先给结论再给理由"))


class OpenProposalTests(unittest.TestCase):
    """semantic.proposals() must accept open rules and still reject fabricated ones."""

    def events(self):
        snapshot = {"quotes": [], "source_field": "user_raw_input",
                    "evidence_type": "user_selected_draft", "scope": ("global", "global", None, None, None)}
        row = {"id": 1, "author_kind": "unknown", "signal_type": "raw_only",
               "source_origin": "live_optimize", "provenance": "external_selection",
               "draft_author": "user_selected_draft"}
        return {1: (row, snapshot)}

    def proposal(self, text, category, quote, event_id=1, polarity="support"):
        return {"proposals": [{"operation": "propose_add", "rule_id": None, "scope_type": "global",
                               "scenario_id": None, "project_id": None, "target_ai": None,
                               "category": category, "rule_text": text, "reason": "fixture",
                               "evidence": [{"event_id": event_id, "evidence_type": "user_selected_draft",
                                             "source_field": "user_raw_input", "polarity": polarity,
                                             "source_excerpt": quote}]}]}

    def feed(self, text, category, quote, **kwargs):
        events = self.events()
        events[1][1]["quotes"] = [quote]
        return proposals(json.dumps(self.proposal(text, category, quote, **kwargs)), events, [])

    def test_every_new_preference_is_accepted(self):
        for category, text in NEW_PREFERENCES:
            with self.subTest(text=text):
                decision, = self.feed(text, category, text)
                _, target, topic, sign, quote, details, stored, stored_category = decision
                self.assertTrue(topic.startswith("open:"))
                self.assertEqual((stored, stored_category), (text, category))
                self.assertEqual(details[0], "user_selected_draft")
                self.assertEqual(target[0], "global")

    def test_negated_preference_gets_negative_polarity(self):
        decision, = self.feed("不要用 emoji", "tone", "不要用 emoji")
        self.assertEqual(decision[3], -1)

    def test_unknown_category_is_rejected(self):
        with self.assertRaises(ValueError):
            self.feed("用表格比较", "nonsense", "用表格比较")

    def test_invented_rule_without_matching_quote_is_rejected(self):
        with self.assertRaises(ValueError):
            self.feed("优先使用中文", "language", "以后先给结论再给理由")

    def test_unknown_event_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.feed("用表格比较", "formatting", "用表格比较", event_id=99)

    def test_quote_must_belong_to_the_event(self):
        events = self.events()
        events[1][1]["quotes"] = ["别的话"]
        with self.assertRaises(ValueError):
            proposals(json.dumps(self.proposal("用表格比较", "formatting", "用表格比较")), events, [])


class OpenSafetyTests(unittest.TestCase):
    """Word overlap alone must never be enough to accept a proposal."""

    def row(self):
        return {"id": 1, "author_kind": "unknown", "signal_type": "raw_only",
                "source_origin": "live_optimize", "provenance": "external_selection",
                "draft_author": "user_selected_draft"}

    def feed(self, rule_text, category, quote):
        snapshot = {"quotes": [quote], "source_field": "user_raw_input",
                    "evidence_type": "user_selected_draft",
                    "scope": ("global", "global", None, None, None)}
        payload = {"proposals": [{"operation": "propose_add", "rule_id": None, "scope_type": "global",
                                  "scenario_id": None, "project_id": None, "target_ai": None,
                                  "category": category, "rule_text": rule_text, "reason": "fixture",
                                  "evidence": [{"event_id": 1, "evidence_type": "user_selected_draft",
                                                "source_field": "user_raw_input", "polarity": "support",
                                                "source_excerpt": quote}]}]}
        return proposals(json.dumps(payload), {1: (self.row(), snapshot)}, [])

    def test_direction_must_match_the_quote(self):
        # Shared words, opposite meaning: the quote says "use emoji", the rule says "don't".
        with self.assertRaises(ValueError):
            self.feed("不要用 emoji", "tone", "以后都用 emoji")

    def test_negated_quote_cannot_support_a_positive_rule(self):
        with self.assertRaises(ValueError):
            self.feed("用 emoji", "tone", "以后不要用 emoji")

    def test_matching_direction_is_accepted(self):
        decision, = self.feed("不要用 emoji", "tone", "以后不要用 emoji 吧")
        self.assertEqual(decision[3], -1)

    def test_shared_words_but_different_requirement_is_rejected(self):
        # 表格 appears in both, but the rule is about layout length, not table usage.
        with self.assertRaises(ValueError):
            self.feed("表格宽度压到两列", "formatting", "用表格比较")

    def test_project_facts_are_not_rules(self):
        for text in ("升级到 1.3.0", "改 src/aoi/store.py", "把 build_id 换掉", "版本 20251209"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    self.feed(text, "constraint", text)

    def test_temporary_requirements_are_not_rules(self):
        with self.assertRaises(ValueError):
            self.feed("这次先用表格", "formatting", "这次先用表格")

    def test_sensitive_content_is_never_a_rule(self):
        with self.assertRaises(ValueError):
            self.feed("用 test@example.com 回复", "constraint", "用 test@example.com 回复")


class OpenCommitTests(unittest.TestCase):
    """Full cloud path: proposal -> evidence -> rule, with the shared governance."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "aoi.db")
        self.store.configure(enabled=True, cloud_selected=True)
        self.store.authorize("fixture", allow_generalize=True, allow_cloud=True)

    def seed(self, count=4, text="以后用表格比较", start_day=1):
        with self.store.write() as db:
            for index in range(count):
                record(db, Event("g%d" % index, "fixture", "e%d" % index, "raw_only", "imported_chat",
                                 "unknown", "external_selection",
                                 "2026-11-%02dT09:00:00+00:00" % (start_day + index),
                                 scenario="development", draft_author="user_selected_draft", raw=text))

    def allow(self):
        authorize(self.store, model=MODEL, requests=3, tokens=15000, cost_limit=20000,
                  input_price=100000, output_price=200000)
        authorize_source(self.store, "fixture", True)

    def body(self):
        lease = claim(self.store, at=START)
        self.assertIsNotNone(lease)
        return lease

    def respond(self, body, text="用表格比较", category="formatting", mutate=None):
        events = json.loads(body)["events"]
        evidence = [{"event_id": event["id"], "evidence_type": event["evidence_type"],
                     "source_field": event["source_field"], "polarity": "support",
                     "source_excerpt": event["quotes"][0]} for event in events]
        proposal = {"operation": "propose_add", "rule_id": None, "scope_type": "global",
                    "scenario_id": None, "project_id": None, "target_ai": None,
                    "category": category, "rule_text": text, "evidence": evidence, "reason": "fixture"}
        if mutate:
            mutate(proposal)
        return SimpleNamespace(text=json.dumps({"proposals": [proposal]}), usage=Usage(100, 60, 160))

    def rules(self):
        with self.store.read() as db:
            return db.execute("SELECT * FROM preference_rules").fetchall()

    def count(self, table="rule_evidence"):
        with self.store.read() as db:
            return db.execute("SELECT count(*) FROM %s" % table).fetchone()[0]

    def test_open_rule_is_created_as_candidate_with_auxiliary_evidence(self):
        self.seed()
        self.allow()
        lease = self.body()
        self.assertTrue(run(self.store, lease, lambda m, t, s, b, **k: self.respond(b), clock=lambda: START))
        rule, = self.rules()
        self.assertTrue(rule["topic"].startswith("open:"))
        self.assertEqual((rule["rule_text"], rule["category"]), ("用表格比较", "formatting"))
        self.assertEqual(rule["status"], "candidate")
        with self.store.read() as db:
            grades = {r["evidence_grade"] for r in db.execute("SELECT * FROM rule_evidence")}
        self.assertEqual(grades, {"auxiliary"})

    def test_open_rule_promotes_on_the_auxiliary_threshold(self):
        self.seed(count=5, start_day=1)
        self.allow()
        lease = self.body()
        self.assertTrue(run(self.store, lease, lambda m, t, s, b, **k: self.respond(b), clock=lambda: START))
        with self.store.write() as db:
            govern(db, at="2026-11-25T00:00:00.000000+00:00")
        rule, = self.rules()
        self.assertEqual(rule["status"], "active")

    def test_open_rule_below_threshold_stays_candidate(self):
        self.seed(count=2)
        self.allow()
        lease = self.body()
        run(self.store, lease, lambda m, t, s, b, **k: self.respond(b), clock=lambda: START)
        with self.store.write() as db:
            govern(db, at="2026-11-25T00:00:00.000000+00:00")
        rule, = self.rules()
        self.assertEqual(rule["status"], "candidate")

    def test_malformed_model_output_changes_nothing(self):
        self.seed()
        self.allow()
        lease = self.body()
        before = (self.count("preference_rules"), self.count())
        self.assertFalse(run(self.store, lease,
                             lambda m, t, s, b, **k: SimpleNamespace(text="{not json", usage=Usage(10, 5, 15)),
                             clock=lambda: START))
        self.assertEqual((self.count("preference_rules"), self.count()), before)

    def test_fabricated_quote_rolls_the_whole_batch_back(self):
        self.seed()
        self.allow()
        lease = self.body()
        before = (self.count("preference_rules"), self.count())
        self.assertFalse(run(self.store, lease,
                             lambda m, t, s, b, **k: self.respond(b, text="优先使用中文"),
                             clock=lambda: START))
        self.assertEqual((self.count("preference_rules"), self.count()), before)

    def test_opposite_open_rule_holds_the_pair(self):
        self.seed(count=4, text="用 emoji")
        self.allow()
        lease = self.body()

        def provider(model, task, system, body, **params):
            events = json.loads(body)["events"]
            def evidence(event, polarity):
                return {"event_id": event["id"], "evidence_type": event["evidence_type"],
                        "source_field": event["source_field"], "polarity": polarity,
                        "source_excerpt": event["quotes"][0]}
            positive = {"operation": "propose_add", "rule_id": None, "scope_type": "global",
                        "scenario_id": None, "project_id": None, "target_ai": None,
                        "category": "tone", "rule_text": "用 emoji",
                        "evidence": [evidence(e, "support") for e in events], "reason": "fixture"}
            proposals_list = [positive]
            for position, rule in enumerate(self.rules()):
                if rule["topic"] == open_topic("用 emoji"):
                    proposals_list.append({"operation": "propose_deprecation", "rule_id": rule["id"],
                                           "scope_type": "global", "scenario_id": None,
                                           "project_id": None, "target_ai": None, "category": "tone",
                                           "rule_text": None,
                                           "evidence": [evidence(e, "contradict") for e in events],
                                           "reason": "fixture"})
                    break
            return SimpleNamespace(text=json.dumps({"proposals": proposals_list}), usage=Usage(100, 60, 160))

        self.assertTrue(run(self.store, lease, provider, clock=lambda: START))
        with self.store.write() as db:
            govern(db, at="2026-11-25T00:00:00.000000+00:00")
        rules = self.rules()
        self.assertEqual(len({r["topic"] for r in rules}), 1)
        self.assertTrue(rules)

    def test_suppressed_open_rule_cannot_come_back(self):
        self.seed()
        self.allow()
        lease = self.body()
        run(self.store, lease, lambda m, t, s, b, **k: self.respond(b), clock=lambda: START)
        rules = self.rules()
        self.assertTrue(rules, "the open rule should have been created")
        rule = rules[0]
        forget(self.store, rule["id"])
        with self.store.write() as db:
            again = put_rule(db, ("global", "global", None, None, None),
                             rule["topic"], 1, START, "用表格比较", "formatting")
        self.assertIsNone(again)
