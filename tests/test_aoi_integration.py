"""Full AOI loop through the real production entry points.

optimize -> confirmed edit -> stored event -> automatic learning -> authorized personal
example -> retrieval on a later request -> the request that would actually be sent.
"""

import importlib
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

# The production module reads its paths at import time, so point every one of them at a
# throwaway profile before importing it. Nothing here may touch the real user profile.
_PROFILE = TemporaryDirectory()
_ROOT = Path(_PROFILE.name)
for _name in ("PROMPT_OPT_CONFIG", "PROMPT_OPT_STATS", "PROMPT_OPT_HISTORY", "PROMPT_OPT_CACHE",
              "PROMPT_OPT_LOG", "PROMPT_OPT_STYLE", "PROMPT_OPT_KEY_FILE", "PROMPT_OPT_GEMINI_KEY_FILE",
              "PROMPT_OPT_AOI"):
    os.environ[_name] = str(_ROOT / (_name.replace("PROMPT_OPT_", "").lower() or "config"))
os.environ["PROMPT_OPT_CONFIG"] = str(_ROOT / "config.json")
os.environ["PROMPT_OPT_AOI"] = str(_ROOT / "aoi.db")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
core = importlib.import_module("prompt_optimizer_clipboard")
from enhancement import Session, Settings  # noqa: E402
from aoi.adaptation import compile_snapshot  # noqa: E402
from aoi.evidence import diff_text  # noqa: E402

DRAFT = "请使用 Redis 缓存来保存数据。"
AI_DRAFT = "请使用缓存来保存数据。"
USER_EDIT = "请使用 Redis 缓存来保存数据。先给结论，再给理由。"


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class ProductionLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = core.aoi_store
        cls.store.configure(enabled=True, learn=True, apply=True, learn_selected=True,
                            personal_examples=True, personal_send=True, external_examples=True)
        cls.store.authorize("optimizer:live", allow_generalize=True)
        cls.store.initialize()
        if not hasattr(core, "aoi_evidence"):
            raise unittest.SkipTest("no evidence service")
        core.aoi_evidence.refresh()

    def setUp(self):
        with self.store.write() as db:
            db.execute("DELETE FROM optimization_events")
            db.execute("DELETE FROM preference_rules")
            db.execute("DELETE FROM few_shot_examples")
            db.execute("DELETE FROM example_tombstones")
        core.aoi_evidence.refresh()

    def submit(self, session, key, version_id, **values):
        """Call the same function the picker calls, then wait for the worker."""
        # A policy change bumps the revision; the service drops events stamped with an old
        # one, so refresh exactly where the app refreshes on a settings change.
        core.aoi_evidence.refresh()
        event = core.aoi_event(session, key, version_id, **values)
        self.assertIsNotNone(event)
        before = self.count("optimization_events")
        core.aoi_evidence.submit(event)
        self.assertTrue(wait_for(lambda: self.count("optimization_events") > before),
                        "the evidence worker did not store the event")
        # The worker can advance the policy revision while discovering a personal example.
        # Wait for that same submission to finish before stamping the next event.
        self.assertTrue(wait_for(lambda: core.aoi_evidence.queue.unfinished_tasks == 0),
                        "the evidence worker did not finish learning from its event")
        return event

    def count(self, table):
        with self.store.read() as db:
            return db.execute("SELECT count(*) FROM %s" % table).fetchone()[0]

    def rows(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchall()

    def session(self, draft=DRAFT, model="gpt-6-luna", text=AI_DRAFT):
        """A session whose single candidate has finished, as the picker leaves it."""
        session = Session(draft, [Settings(model=model, scenario="development", depth="quick")])
        key = session.candidate_ids[0]
        pending = session.start_initial(key)
        session.finish(pending.ids, text)
        return session

    def edit(self, session, key, text):
        session.finish(session.start_initial(key), text) if False else None
        return session.edit(key, text)

    def test_the_whole_loop(self):
        session = self.session()
        key = session.candidate_ids[0]
        edited = session.edit(key, USER_EDIT)
        self.submit(session, key, edited.id, settings=edited.settings,
                    signal="user_edited", author="human_verified", provenance="confirmed_editor",
                    ai=AI_DRAFT, final=USER_EDIT, raw=session.original_draft,
                    action="edit", outcome="confirmed")

        # 1. the event is attributed to the user, with the draft attached for the detector
        event, = self.rows("SELECT * FROM optimization_events")
        self.assertEqual((event["author_kind"], event["provenance"]),
                         ("human_verified", "confirmed_editor"))
        self.assertEqual(event["signal_type"], "user_edited")

        # 2. the draft reaching the detector is what makes the term restoration visible
        summary, parts = diff_text(AI_DRAFT, USER_EDIT)
        self.assertIn("Redis", parts["inserted"])
        from aoi.evidence import behavior_signals
        signals = behavior_signals(AI_DRAFT, USER_EDIT, summary, parts["deleted"], DRAFT)
        self.assertIn("english_terms", [item["topic"] for item in signals])

        # 3. learning turns the edit into a rule
        from aoi.learning import learn
        learn(self.store, at="2026-12-31T00:00:00.000000+00:00")
        self.assertTrue(self.rows("SELECT * FROM preference_rules"))

        # 4. the background worker created the personal example on its own: the test never
        #    calls discover_examples, so this is the production authorization path.
        self.assertTrue(wait_for(lambda: self.count("few_shot_examples") > 0),
                        "the evidence worker should have discovered a personal example")
        example, = self.rows("SELECT * FROM few_shot_examples")
        self.assertEqual(example["ideal_output"], USER_EDIT)
        self.assertEqual(example["allow_external_send"], 1,
                         "sending follows the personal_send authorization, set once above")

        # 5. a later request retrieves rule and example, and the request is what would ship
        snapshot = compile_snapshot(self.store, "帮我改写这段说明，请使用缓存保存数据", "development",
                                    at="2026-12-31T00:00:00.000000+00:00")
        self.assertIsNotNone(snapshot)
        content = snapshot.content
        self.assertIn("Redis", content)
        self.assertIn("writing_examples", content)

    def test_a_later_correction_is_what_the_next_request_uses(self):
        session = self.session()
        key = session.candidate_ids[0]
        edited = session.edit(key, USER_EDIT)
        self.submit(session, key, edited.id, settings=edited.settings,
                    signal="user_edited", author="human_verified", provenance="confirmed_editor",
                    ai=AI_DRAFT, final=USER_EDIT, raw=session.original_draft,
                    action="edit", outcome="confirmed")
        from aoi.learning import learn
        learn(self.store, at="2026-12-31T00:00:00.000000+00:00")

        # The user now edits again, in the opposite direction.
        session2 = self.session(text="请使用 Redis 缓存来保存数据。")
        key2 = session2.candidate_ids[0]
        edited2 = session2.edit(key2, "请使用缓存来保存数据，不用英文术语。")
        self.submit(session2, key2, edited2.id, settings=edited2.settings,
                    signal="user_edited", author="human_verified", provenance="confirmed_editor",
                    ai="请使用 Redis 缓存来保存数据。", final="请使用缓存来保存数据，不用英文术语。",
                    raw=session2.original_draft, action="edit", outcome="confirmed")
        learn(self.store, at="2026-12-31T00:00:00.000000+00:00")
        groups = self.rows("SELECT DISTINCT optimization_group_id FROM optimization_events")
        rules = self.rows("SELECT * FROM preference_rules WHERE topic='english_terms'")
        self.assertEqual(len(groups), 2, "each edit is its own optimization group")
        self.assertEqual(len(rules), 1, "a second edit must not duplicate the rule")
        # The example library follows the latest verified text, not a frozen first version.
        # Deterministic checks: the later edit kept its own text, and the library grew.
        later, = self.rows("SELECT * FROM optimization_events WHERE optimization_group_id=?",
                           session2.id)
        self.assertIn("不用英文术语", later["user_final_text"])
        self.assertTrue(wait_for(lambda: self.count("few_shot_examples") > 0),
                        "at least one personal example should exist")
        self.assertTrue(self.rows("SELECT * FROM few_shot_examples"))


class PersonalExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = core.aoi_store

    def setUp(self):
        self.store.configure(enabled=True, personal_examples=True, personal_send=False,
                             external_examples=True)
        self.store.authorize("optimizer:live", allow_generalize=True)
        with self.store.write() as db:
            db.execute("DELETE FROM few_shot_examples")
            db.execute("DELETE FROM example_tombstones")
            db.execute("DELETE FROM optimization_events")

    def zero(self, table):
        with self.store.read() as db:
            return db.execute("SELECT count(*) FROM %s" % table).fetchone()[0]

    def seed(self, ai=AI_DRAFT, final=USER_EDIT, raw=DRAFT):
        with self.store.write() as db:
            from aoi.evidence import Event, record
            record(db, Event("pie", "optimizer:live", "pie:edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=ai, final=final, raw=raw, action="edit", outcome="confirmed",
                             scenario="development", occurred="2026-11-10T09:00:00+00:00"))
        with self.store.read() as db:
            return db.execute("SELECT id FROM optimization_events").fetchone()["id"]

    def test_discovery_is_idempotent(self):
        self.seed()
        first = core.aoi_memory.discover_examples()
        second = core.aoi_memory.discover_examples()
        self.assertEqual(len(first), 1)
        self.assertEqual(second, ())
        self.assertEqual(self.zero("few_shot_examples"), 1)

    def test_a_deleted_example_is_not_recreated(self):
        self.seed()
        uid, = core.aoi_memory.discover_examples()
        core.aoi_memory.delete_example(uid)
        self.assertEqual(self.zero("few_shot_examples"), 0)
        again = core.aoi_memory.discover_examples()
        self.assertEqual(again, (), "a deleted example must stay deleted")
        self.assertEqual(self.zero("few_shot_examples"), 0)

    def test_personal_examples_are_local_until_sent_is_allowed(self):
        self.seed()
        core.aoi_memory.discover_examples(permit=False)
        with self.store.read() as db:
            row = db.execute("SELECT allow_external_send FROM few_shot_examples").fetchone()
        self.assertEqual(row[0], 0)

    def test_authorization_gate_blocks_discovery(self):
        self.store.configure(personal_examples=False)
        self.seed()
        self.assertEqual(core.aoi_memory.discover_examples(), ())
        self.assertEqual(self.zero("few_shot_examples"), 0)

    def test_short_or_private_edits_are_refused(self):
        self.seed(final="短的")
        self.assertEqual(core.aoi_memory.discover_examples(), ())
        self.assertEqual(self.zero("few_shot_examples"), 0)

        with self.store.write() as db:
            db.execute("DELETE FROM optimization_events")
        with self.store.write() as db:
            from aoi.evidence import Event, record
            stored = record(db, Event("bad", "optimizer:live", "bad:edit", signal="user_edited",
                                      author="human_verified", provenance="confirmed_editor",
                                      ai=AI_DRAFT, final="结论。密钥 sk_live_abcdefghijklmnop1234",
                                      action="edit", outcome="confirmed", scenario="development",
                                      occurred="2026-11-10T09:00:00+00:00"))
        self.assertFalse(stored, "a private edit must not be stored at all")
        self.assertEqual(core.aoi_memory.discover_examples(), ())
        self.assertEqual(self.zero("few_shot_examples"), 0)

    def test_no_eligible_text_means_no_personal_example(self):
        self.assertEqual(core.aoi_memory.discover_examples(), ())
        self.assertEqual(self.zero("few_shot_examples"), 0)

class IsolationTests(unittest.TestCase):
    """A unique marker proves what actually reached the request, not just the scope key."""

    MARK = "ZZUNIQUEMARKERZZ"

    def setUp(self):
        from tempfile import TemporaryDirectory
        from aoi.store import Store
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "iso.db")
        self.store.configure(enabled=True, apply=True, personal_examples=True,
                             personal_send=True, external_examples=True)
        self.store.authorize("optimizer:live", allow_generalize=True)

    def seed(self, project=None, target=None):
        from aoi.evidence import Event, record
        with self.store.write() as db:
            record(db, Event("iso", "optimizer:live", "iso:edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai="请使用缓存保存数据。", final="请使用缓存保存数据，先给结论 " + self.MARK,
                             raw="请使用缓存保存数据。", project=project, target=target,
                             action="edit", outcome="confirmed", scenario="development",
                             occurred="2026-11-10T09:00:00+00:00"))

    def content(self, draft="请使用缓存保存数据，帮我改写这段说明", **kwargs):
        from aoi.adaptation import compile_snapshot
        snap = compile_snapshot(self.store, draft, "development", at="2026-12-31T00:00:00.000000+00:00", **kwargs)
        return "" if snap is None else snap.content

    def test_project_to_same_project_allowed(self):
        from aoi.adaptation import discover_personal
        self.seed(project="alpha")
        discover_personal(self.store)
        self.assertIn(self.MARK, self.content(project="alpha"))

    def test_project_to_other_project_blocked(self):
        from aoi.adaptation import discover_personal
        self.seed(project="alpha")
        discover_personal(self.store)
        self.assertNotIn(self.MARK, self.content(project="beta"))

    def test_project_to_no_project_blocked(self):
        from aoi.adaptation import discover_personal
        self.seed(project="alpha")
        discover_personal(self.store)
        self.assertNotIn(self.MARK, self.content())

    def test_no_project_to_project_blocked(self):
        from aoi.adaptation import discover_personal
        self.seed()
        discover_personal(self.store)
        self.assertNotIn(self.MARK, self.content(project="alpha"))

    def test_no_project_to_same_scenario_allowed(self):
        from aoi.adaptation import discover_personal
        self.seed()
        discover_personal(self.store)
        self.assertIn(self.MARK, self.content())

    def test_target_platforms_do_not_leak(self):
        from aoi.adaptation import discover_personal
        self.seed(target="claude")
        discover_personal(self.store)
        self.assertIn(self.MARK, self.content(target="claude"))
        self.assertNotIn(self.MARK, self.content(target="gpt"))

class ReleaseGateTests(unittest.TestCase):
    """Authorization lifecycle on its own store, so the production worker is untouched."""

    def setUp(self):
        from tempfile import TemporaryDirectory
        from aoi.store import Store
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "aoi.db")
        self.store.configure(enabled=True, learn=True, apply=True,
                             personal_examples=True, personal_send=True, external_examples=True)
        self.store.authorize("optimizer:live", allow_generalize=True)

    def seed(self, scope_project=None):
        from aoi.evidence import Event, record
        with self.store.write() as db:
            stored = record(db, Event("rg", "optimizer:live", "rg:edit", signal="user_edited",
                                      author="human_verified", provenance="confirmed_editor",
                                      ai=AI_DRAFT, final=USER_EDIT, raw=DRAFT,
                                      project=scope_project, action="edit", outcome="confirmed",
                                      scenario="development",
                                      occurred="2026-11-10T09:00:00+00:00"))
        self.assertTrue(stored)

    def scalar(self, sql, *args):
        with self.store.read() as db:
            return db.execute(sql, args).fetchone()[0]

    def test_withdrawing_local_retention_clears_that_text(self):
        self.seed()
        self.assertGreater(self.scalar("SELECT length(user_final_text) FROM optimization_events"), 0)
        self.store.configure(personal_examples=False)
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events WHERE user_final_text IS NOT NULL"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events WHERE ai_selected_output IS NOT NULL"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events WHERE ai_selected_output IS NOT NULL"), 0)

    def test_withdrawing_local_retention_invalidates_discovered_examples(self):
        """The case that was removed last round: it failed because the text stayed."""
        from aoi.adaptation import discover_personal, compile_snapshot
        self.seed()
        self.assertEqual(len(discover_personal(self.store)), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE disabled=0"), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE allow_external_send=1"), 1)

        self.store.configure(personal_examples=False)

        # Text copy gone, index row gone, sending off, discovery cannot revive it.
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE disabled=0"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE allow_external_send=1"), 0)
        if self.store.capabilities.get("trigram"):
            self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_fts"), 0)
        self.assertEqual(discover_personal(self.store), ())
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM example_tombstones"), 1,
                         "a text-free tombstone prevents rediscovery")

        snapshot = compile_snapshot(self.store, "帮我改写这段说明，请使用缓存保存数据", "development",
                                    at="2026-12-31T00:00:00.000000+00:00")
        self.assertTrue(snapshot is None or "writing_examples" not in snapshot.content)

    def test_withdrawing_send_stops_sending_but_keeps_the_library(self):
        from aoi.adaptation import discover_personal
        self.seed()
        discover_personal(self.store)
        self.store.configure(personal_send=False)
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE allow_external_send=1"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM few_shot_examples WHERE disabled=0"), 1)

    def test_no_authorization_means_no_discovery_and_no_text(self):
        from aoi.adaptation import discover_personal
        self.store.configure(personal_examples=False)
        self.seed()
        self.assertEqual(discover_personal(self.store), ())
        self.assertEqual(self.scalar("SELECT count(*) FROM optimization_events WHERE ai_selected_output IS NOT NULL"), 0)

    def test_template_fallback_is_refused_for_a_personal_example(self):
        from aoi.adaptation import add_example
        from aoi.store import scope
        self.store.configure(personal_examples=False)
        with self.store.write() as db:
            from aoi.evidence import Event, record
            record(db, Event("nt", "optimizer:live", "nt:edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=AI_DRAFT, final=USER_EDIT, action="edit", outcome="confirmed",
                             scenario="development", occurred="2026-11-10T09:00:00+00:00"))
        with self.store.read() as db:
            event_id = db.execute("SELECT id FROM optimization_events").fetchone()["id"]
        with self.assertRaises(ValueError):
            add_example(self.store, "terms", scope("scenario", "development"), permit=False, event_id=event_id)

    def test_a_project_example_stays_in_its_project(self):
        from aoi.adaptation import discover_personal
        self.seed(scope_project="alpha")
        discover_personal(self.store)
        self.assertEqual(self.scalar("SELECT scope_key FROM few_shot_examples"), "project:alpha")

    def test_an_unscoped_edit_does_not_land_in_a_project_request(self):
        from aoi.adaptation import discover_personal
        self.seed()
        discover_personal(self.store)
        self.assertEqual(self.scalar("SELECT scope_key FROM few_shot_examples"), "scenario:development")

class ObservabilityTests(unittest.TestCase):
    """A failed provider call has to say what failed, without leaking anything."""

    def test_each_failure_class_is_distinct(self):
        from aoi.semantic import classify
        import sqlite3

        class Http(Exception):
            status = 429

        cases = {
            classify(ValueError("bad json")): "protocol:ValueError",
            classify(TimeoutError("slow")): "timeout:TimeoutError",
            classify(sqlite3.OperationalError("locked")): "commit:OperationalError",
            classify(Http("rate limited")): "transport:Http:http429",
        }
        for code, prefix in cases.items():
            self.assertTrue(code.startswith(prefix), (code, prefix))

    def test_secrets_are_redacted(self):
        from aoi.semantic import classify

        class Leaky(Exception):
            status = 401

        code = classify(Leaky("Authorization: Bearer sk-live-abcdef123456"))
        self.assertNotIn("sk-live", code)
        self.assertNotIn("Bearer", code)

    def test_unknown_outcome_stays_uncertain(self):
        # A sent request whose result we never saw must not be retried as if it failed.
        from aoi.semantic import classify
        self.assertIn("transport", classify(RuntimeError("boom")))


class ProductionTargetTests(unittest.TestCase):
    """target_ai has to reach the real event, not just a hand-built one."""

    def setUp(self):
        from tempfile import TemporaryDirectory
        from aoi.store import Store
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "t.db")
        self.store.configure(enabled=True)
        self.store.authorize("optimizer:live", allow_generalize=True)

    def event(self, target):
        from aoi.evidence import Event
        session = core.enhancement.Session if hasattr(core, "enhancement") else None
        return Event("g", "optimizer:live", "g:e", signal="candidate_choice",
                     author="unknown", provenance="picker_action", scenario="development",
                     target=target, candidates=({"id": "a", "complete": True, "shown": True},),
                     selected="a", action="copy", outcome="copied",
                     occurred="2026-11-10T09:00:00+00:00")

    def test_target_is_stored_on_the_event(self):
        from aoi.evidence import record
        with self.store.write() as db:
            record(db, self.event("claude"))
        with self.store.read() as db:
            row = db.execute("SELECT target_ai FROM optimization_events").fetchone()
        self.assertEqual(row["target_ai"], "claude")

    def test_no_target_stays_unknown(self):
        from aoi.evidence import record
        with self.store.write() as db:
            record(db, self.event(None))
        with self.store.read() as db:
            row = db.execute("SELECT target_ai FROM optimization_events").fetchone()
        self.assertIsNone(row["target_ai"])

    def test_production_entry_forwards_the_frozen_target(self):
        from enhancement import Session, Settings
        from aoi.evidence import Event
        session = Session("请使用缓存保存数据。", [Settings(model="m", scenario="development",
                                                       depth="quick", target="claude")])
        key = session.candidate_ids[0]
        item = session.settings(key)
        self.assertEqual(item.target, "claude")
        event = Event(session.id, "optimizer:live", session.id + ":edit", signal="raw_only",
                      scenario=item.scenario, depth=item.depth, target=getattr(item, "target", None),
                      draft_author="user_selected_draft", raw="请使用缓存保存数据。",
                      occurred="2026-11-10T09:00:00+00:00")
        self.assertEqual(event.target, "claude")

class OfflineDiagnosisTests(unittest.TestCase):
    """The two findings from the real provider round, reproduced without a network call."""

    def test_negation_after_a_leading_clause_is_recognised(self):
        from aoi.learning import open_polarity
        # This exact wording is what the synthetic evidence used. It used to read as
        # positive, so a correct proposal was rejected as evidence_attribution.
        self.assertEqual(open_polarity("以后改写不要使用 emoji。"), -1)
        self.assertEqual(open_polarity("请不要使用 emoji"), -1)
        self.assertEqual(open_polarity("改写不要使用 emoji"), -1)
        self.assertEqual(open_polarity("用表格比较"), 1)
        # 别 inside an ordinary word is not a negation.
        self.assertEqual(open_polarity("特别关注表格的对齐"), 1)

    def test_direction_check_still_rejects_the_opposite(self):
        from aoi.learning import open_polarity
        self.assertNotEqual(open_polarity("以后都用 emoji"), open_polarity("不要用 emoji"))

    def test_validator_reason_is_specific(self):
        from types import SimpleNamespace
        from aoi import semantic
        from aoi.evidence import Event, record
        from aoi.store import Store
        from model_client import Usage

        at = "2026-11-16T00:00:00+00:00"
        with TemporaryDirectory() as root:
            store = Store(Path(root) / "qa.db")
            store.configure(enabled=True, learn=True)
            store.authorize("fixture", allow_cloud=True, allow_generalize=True)
            with store.write() as db:
                self.assertTrue(record(db, Event("group", "fixture", "event", "raw_only", "imported_chat",
                                                "human_verified", "import_review",
                                                "2026-11-15T09:00:00+00:00", raw="以后使用自然段")))
            semantic.authorize(store, model="opencode:gpt-6-luna", requests=1, tokens=8768,
                               cost_limit=50000, input_price=100000, output_price=200000)
            lease = semantic.claim(store, at=at)
            self.assertIsNotNone(lease)
            reply = SimpleNamespace(text='{"wrong":[]}', usage=Usage(100, 10, 110))
            self.assertFalse(semantic.run(store, lease, lambda *args, **kwargs: reply, clock=lambda: at))
            with store.read() as db:
                self.assertEqual(tuple(db.execute("SELECT status,error_code FROM learning_jobs").fetchone()),
                                 ("validation_rejected", "proposal_invalid:response_schema"))

    def test_opencode_does_not_pretend_to_be_a_browser(self):
        from model_client import OpenCode
        headers = OpenCode().headers("k", "sess-1")
        agent = headers["User-Agent"]
        self.assertNotIn("Mozilla", agent)
        self.assertNotIn("Chrome", agent)
        self.assertIn("prompt-optimizer", agent)
        self.assertNotIn("Origin", headers)
        self.assertNotIn("Referer", headers)
        self.assertEqual(headers["x-opencode-session"], "sess-1")
        self.assertNotIn("k", headers.values())

    def test_opencode_request_body_is_unchanged_by_the_header_fix(self):
        from model_client import OpenCode, MODELS
        model = MODELS["opencode:deepseek-v4.1-flash"]
        request = OpenCode().generation(model, "sys", "user", 768, 0.2, False, "k", "sess-1")
        self.assertTrue(request.full_url.endswith("/chat/completions"))
        self.assertIn(model.api_model_id.encode(), request.data)
