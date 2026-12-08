"""F7 dynamic few-shot: what actually leaves in the request."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from aoi.adaptation import add_example, compile_snapshot
from aoi.evidence import Event, record
from aoi.store import Store

START = "2026-11-25T00:00:00.000000+00:00"
AI_DRAFT = "当然可以！以下是我为您准备的改写版本，希望对您有帮助。"
USER_EDIT = "先给结论，再给两条理由。"


class FewShotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True, apply=True, external_examples=True, retain_full=True)
        with self.store.write() as db:
            db.execute("INSERT OR IGNORE INTO source_grants(namespace,allow_generalize) VALUES('optimizer:live',1)")

    def edited(self, group="g1", ai=AI_DRAFT, final=USER_EDIT, raw=None):
        with self.store.write() as db:
            record(db, Event(group, "optimizer:live", group + ":edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=ai, final=final, raw=raw, action="edit", outcome="confirmed",
                             scenario="development", occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            return db.execute("SELECT id FROM optimization_events WHERE optimization_group_id=?",
                              (group,)).fetchone()["id"]

    def example(self, event_id, scope=("scenario", "scenario:development", "development", None, None),
                template="concise"):
        add_example(self.store, template, scope, permit=True, event_id=event_id)

    def rule(self, text, scope=("global", "global", None, None, None), topic="open:fixed"):
        with self.store.write() as db:
            db.execute("""INSERT INTO preference_rules(rule_uid,scope_type,scope_key,scenario_id,project_id,
                          target_ai,category,rule_text,normalized_text,source,status,topic,polarity,allow_send,
                          created_at,updated_at)
                          VALUES(?,?,?,?,?,?,?,?,?,'manual','active',?,1,1,?,?)""",
                       ("u" + topic + str(scope[1]), *scope, "tone", text, text.lower(), topic, START, START))

    def compile(self, draft, **kwargs):
        return compile_snapshot(self.store, draft, "development", at=START, **kwargs)

    def examples_in(self, snapshot):
        if snapshot is None:
            return []
        return json.loads(snapshot.content).get("writing_examples", [])

    # --- eligibility ---------------------------------------------------

    def test_a_verified_edit_becomes_a_real_style_example(self):
        self.example(self.edited())
        snapshot = self.compile("帮我改写这段说明文字")
        found = self.examples_in(snapshot)
        self.assertEqual(len(found), 1)
        self.assertIn("先给结论", found[0]["rewrite"])
        self.assertEqual(found[0]["draft"], AI_DRAFT)

    def test_an_unedited_ai_draft_is_never_an_example(self):
        with self.store.write() as db:
            record(db, Event("v1", "optimizer:live", "v1:draft", signal="raw_only", raw="帮我改写这段",
                             scenario="development", draft_author="user_selected_draft",
                             occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            event_id = db.execute("SELECT id FROM optimization_events").fetchone()["id"]
        with self.assertRaises(ValueError):
            self.example(event_id)
        self.assertEqual(self.examples_in(self.compile("帮我改写这段说明文字")), [])

    def test_a_candidate_choice_never_becomes_an_example(self):
        cards = [{"id": "a", "complete": True, "shown": True}]
        with self.store.write() as db:
            record(db, Event("c1", "optimizer:live", "c1:copy", signal="candidate_choice",
                             author="unknown", provenance="picker_action", scenario="development",
                             candidates=tuple(cards), selected="a", action="copy", outcome="copied",
                             occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            event_id = db.execute("SELECT id FROM optimization_events").fetchone()["id"]
        with self.assertRaises(ValueError):
            self.example(event_id)

    def test_a_private_edit_is_refused(self):
        # The event is refused at capture time, so it can never become an example.
        with self.assertRaises(Exception):
            self.edited("g2", final="结论。密钥 sk_live_abcdefghijklmnop1234")
        with self.store.read() as db:
            self.assertFalse(db.execute("SELECT * FROM optimization_events").fetchall())
        self.assertEqual(self.examples_in(self.compile("帮我改写这段说明文字")), [])

    # --- relevance -----------------------------------------------------

    def test_an_unrelated_example_is_not_selected(self):
        self.example(self.edited())
        snapshot = self.compile("把 Kubernetes 的探针配置解释一下")
        self.assertEqual(self.examples_in(snapshot), [])

    def test_an_explicit_instruction_suppresses_a_conflicting_example(self):
        self.example(self.edited(), template="terms")
        # The example is tagged with the english_terms topic; the user now asks for the
        # opposite, so it must not be offered.
        snapshot = self.compile("帮我改写这段说明文字，翻译一下英文术语")
        self.assertEqual(self.examples_in(snapshot), [])

    def test_a_revoked_example_disappears(self):
        self.example(self.edited())
        with self.store.write() as db:
            db.execute("UPDATE few_shot_examples SET allow_external_send=0")
        self.assertEqual(self.examples_in(self.compile("帮我改写这段说明文字")), [])

    def test_a_deleted_source_removes_the_example(self):
        self.example(self.edited())
        with self.store.write() as db:
            db.execute("DELETE FROM source_grants WHERE namespace='optimizer:live'")
        self.assertEqual(self.examples_in(self.compile("帮我改写这段说明文字")), [])

    def test_project_isolation_holds(self):
        with self.store.write() as db:
            record(db, Event("gp", "optimizer:live", "gp:edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=AI_DRAFT, final=USER_EDIT, project="alpha", action="edit",
                             outcome="confirmed", scenario="development",
                             occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            event_id = db.execute("SELECT id FROM optimization_events").fetchone()["id"]
        self.example(event_id, scope=("project", "project:alpha", None, "alpha", None))
        mine = self.compile("帮我改写这段说明文字", project="alpha")
        other = self.compile("帮我改写这段说明文字", project="beta")
        self.assertEqual(len(self.examples_in(mine)), 1)
        self.assertEqual(self.examples_in(other), [])

    # --- bounds --------------------------------------------------------

    def test_a_scenario_example_does_not_carry_one_project_into_another(self):
        with self.store.write() as db:
            record(db, Event("gs", "optimizer:live", "gs:edit", signal="user_edited",
                             author="human_verified", provenance="confirmed_editor",
                             ai=AI_DRAFT, final=USER_EDIT, project="alpha", action="edit",
                             outcome="confirmed", scenario="development",
                             occurred="2026-11-10T09:00:00.000000+00:00"))
        with self.store.read() as db:
            event_id = db.execute("SELECT id FROM optimization_events").fetchone()["id"]
        # Written straight in: add_example correctly refuses to widen a project event to a
        # scenario scope, so this exercises the retrieval guard itself.
        with self.store.write() as db:
            db.execute("""INSERT INTO few_shot_examples(example_uid,event_id,scope_type,scope_key,scenario_id,
                          author_kind,user_raw_input,ideal_output,edited_delta_summary,search_text,content_hash,
                          allow_external_send,auth_revision,expires_at)
                          VALUES('cross',?,'scenario','scenario:development','development','human_verified',
                          ?,?,'conclusion',?,?,1,1,'2027-01-01T00:00:00+00:00')""",
                       (event_id, AI_DRAFT, USER_EDIT, AI_DRAFT + " 改写 说明 文字",
                        "hash-cross"))
        beta = self.compile("帮我改写这段说明文字", project="beta")
        self.assertEqual(self.examples_in(beta), [])

    def test_examples_are_bounded_and_deduplicated(self):
        first = self.edited("g1")
        self.example(first)
        with self.store.write() as db:
            row = db.execute("SELECT * FROM few_shot_examples").fetchone()
            db.execute("""INSERT INTO few_shot_examples(example_uid,curated_source,scope_type,scope_key,
                          category_placeholder) SELECT 'dup','curated:dup','scenario','scenario:development',
                          NULL""") if False else None
            db.execute("""INSERT INTO few_shot_examples(example_uid,event_id,curated_source,scope_type,scope_key,
                          scenario_id,author_kind,user_raw_input,ideal_output,edited_delta_summary,search_text,
                          content_hash,allow_external_send,auth_revision,expires_at)
                          SELECT 'dup',event_id,curated_source,'global','global',NULL,'human_verified',
                          user_raw_input,ideal_output,edited_delta_summary,search_text,content_hash,
                          allow_external_send,auth_revision,expires_at FROM few_shot_examples WHERE id=?""",
                       (row["id"],))
        snapshot = self.compile("帮我改写这段说明文字")
        found = self.examples_in(snapshot)
        self.assertEqual(len(found), 1, "the same remembered pair must not be injected twice")

    def test_a_request_with_no_examples_still_works(self):
        self.rule("不要用 emoji")
        snapshot = self.compile("帮我改写这段说明文字")
        self.assertIsNotNone(snapshot)
        self.assertEqual(self.examples_in(snapshot), [])
        self.assertIn("不要用 emoji", snapshot.content)

    def test_no_example_path_is_taken_without_authorization(self):
        self.store.configure(external_examples=False)
        self.example(self.edited())
        self.assertEqual(self.examples_in(self.compile("帮我改写这段说明文字")), [])
