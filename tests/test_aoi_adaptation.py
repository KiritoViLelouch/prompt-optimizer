from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ui_fixture import UIFixture
from aoi.adaptation import add_example, compile_snapshot, respect_feedback, valid_snapshot
from aoi.evidence import Event, EvidenceService, record
from aoi.imports import preview
from aoi.learning import learn, remove_source
from aoi.manage import Memory
from aoi.store import Store, scope
from enhancement import rewrite_input
from model_client import Operation, Result, Usage


DRAFT = "Explain how the API uses technical terms."
LEARNED = "Keep English technical terms in English."


def train(store, path, *, project=None):
    base = datetime.now(timezone.utc)-timedelta(days=4)
    samples = [{"schema_version":1,"source_id":"raw-only-synthetic","event_id":f"e{i}","conversation_id":f"g{i}",
                "author":"human","provenance":"human_message","text":"以后优化时保留英文技术术语",
                "occurred_at":(base+timedelta(days=i%3)).isoformat(),"scenario":"development"} for i in range(20)]
    path.write_text(json.dumps(samples,ensure_ascii=False),encoding="utf-8")
    batch = preview(path)
    assert batch.commit(store,allow_generalize=project is None,project_id=project)==20
    assert learn(store)==20


class AdaptationTests(unittest.TestCase):
    def setUp(self):
        fixture = UIFixture(config={"scenario":"development","candidates":1})
        self.addCleanup(fixture.close)
        self.core = fixture.app
        self.store = self.core.aoi_store
        self.path = Path(fixture.profile.name)/"samples.json"
        self.store.configure(enabled=True,apply=True)
        self.core.aoi_evidence.refresh()

    def core_request(self):
        core = self.core
        session = core.new_enhancement_session(DRAFT)
        pending = session.start_initial(session.candidate_ids[0])
        return session,pending

    def test_raw_only_changes_actual_request_with_no_added_call_and_legacy_key(self):
        c = self.core
        original,pending = self.core_request()
        before, message = rewrite_input(DRAFT,pending.settings)
        oldkey = c.result_cache_key(DRAFT,"","quick",pending.settings.model)
        with patch.object(c,"cache_get",return_value=None), patch.object(c,"cache_put") as saved:
            train(self.store,self.path)
            learned,pending = self.core_request()
            self.assertIsNotNone(pending.settings.aoi)
            result=Result("Synthetic answer",Usage(80,12,92),80,.001,.004,1)
            with patch.object(c,"_call_model_stream",return_value=result) as provider:
                self.assertEqual(c.run_enhancement(learned,pending,Operation(2,1)),result.text)
            provider.assert_called_once()
            self.assertIn(LEARNED,provider.call_args.args[0])
            self.assertEqual(provider.call_args.args[1],message)
            self.assertNotEqual(oldkey,saved.call_args.args[0])
        c.aoi_evidence.queue.join()
        self.store.configure(enabled=False)
        c.aoi_evidence.refresh()
        _, status = self.core_request()
        self.assertIsNone(status.settings.aoi)
        self.assertEqual(rewrite_input(DRAFT,status.settings),(before,message))
        self.assertEqual(oldkey,c.result_cache_key(DRAFT,"","quick",status.settings.model))

    def test_scope_priority_and_unrelated_or_explicit_opposite_draft(self):
        train(self.store,self.path,project="only-project")
        self.assertIsNone(compile_snapshot(self.store,DRAFT,"development","elsewhere"))
        restricted = compile_snapshot(self.store,DRAFT,"development","only-project")
        self.assertEqual(restricted.rules[0].text,LEARNED)
        self.assertIsNone(compile_snapshot(self.store,"Buy groceries.","development","only-project"))
        self.assertIsNone(compile_snapshot(self.store,"This time translate English technical terms.","development","only-project"))
        self.core.aoi_memory.rule_edit("Use a distinct target brand voice.",scope("target_ai","fixture-agent"))
        self.core.aoi_memory.rule_edit("Use a narrow scenario instruction.",scope("scenario","writing"))
        self.assertIsNone(compile_snapshot(self.store,DRAFT,"development"))
        target=compile_snapshot(self.store,DRAFT,"writing",target="fixture-agent")
        self.assertEqual(len(target.rules),2)
        self.assertIn("target",target.rules[0].text)
        self.assertTrue(valid_snapshot(self.store,target))
        self.store.configure(target_ai="different-target")
        self.assertFalse(valid_snapshot(self.store,target))

    def test_inflight_revocation_and_more_complete_preserve_existing_gate(self):
        c=self.core
        train(self.store,self.path)
        session,pending=self.core_request()
        def provider(*_args,**options):
            self.assertFalse(options["cancelled"]())
            self.store.configure(apply=False)
            self.assertTrue(options["cancelled"]())
            return Result("must not be accepted",Usage(),10,.001,.002,1)
        with patch.object(c,"cache_get",return_value=None), patch.object(c,"cache_put") as save, \
                patch.object(c,"_call_model_stream",side_effect=provider):
            self.assertIsNone(c.run_enhancement(session,pending,Operation(2,1)))
        save.assert_not_called()
        self.assertIsNone(session.selected(pending.ids.candidate_id))

    def test_revocation_after_cache_lookup_prevents_acceptance(self):
        c=self.core
        train(self.store,self.path)
        session,pending=self.core_request()
        def revoked(_):
            self.store.configure(apply=False)
            return "Stale cached answer"
        with patch.object(c,"cache_get",side_effect=revoked),patch.object(c,"_call_model_stream") as provider:
            self.assertIsNone(c.run_enhancement(session,pending,Operation(2,1)))
        provider.assert_not_called()

    def test_examples_authorization_and_fts_and_source_cascades(self):
        # A personal example needs the real paired text, so this fixture keeps it.
        self.store.configure(external_examples=True, retain_full=True)
        self.store.authorize("editor",project_id="p")
        with self.store.write() as db:
            record(db,Event("g","editor","confirmed","user_edited",author="human_verified",
                           provenance="confirmed_editor",project="p",final="用户确认的修改",ai="A sample."))
            ids = db.execute("SELECT id FROM optimization_events").fetchone()
        example = add_example(self.store,"terms",scope("project","p"),permit=True,event_id=ids[0])
        with self.assertRaises(ValueError):
            add_example(self.store,"terms",scope("global"),permit=True,event_id=ids[0])
        self.assertIsNone(compile_snapshot(self.store,"术语", "development","different"))
        selected=compile_snapshot(self.store,"术语","development","p")
        self.assertEqual(len(selected.examples),1)
        self.assertIsNone(compile_snapshot(self.store,"Translate English technical terms.","development","p"))
        self.assertIsNone(respect_feedback(selected,"This time translate English technical terms."))
        with self.store.read() as db:
            if self.store.capabilities["trigram"]:
                self.assertEqual(db.execute("SELECT count(*) FROM few_shot_fts WHERE few_shot_fts MATCH ?",
                                           ("terms",)).fetchone()[0],1)
        self.assertEqual(compile_snapshot(Store(self.store.path,fts=False),"术语","development","p").identity,
                         selected.identity)
        self.store.configure(external_examples=False)
        self.assertFalse(valid_snapshot(self.store,selected))
        remove_source(self.store,"editor")
        with self.store.read() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM few_shot_examples WHERE example_uid=?",(example,)).fetchone())
            if self.store.capabilities["trigram"]:
                self.assertEqual(db.execute("SELECT count(*) FROM few_shot_fts WHERE few_shot_fts MATCH 'terms'").fetchone()[0],0)

    def test_disabled_fts_rebuild_and_budget(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path=Path(directory.name)/"aoi.db"
        store=Store(path,fts=False)
        store.configure(enabled=True,apply=True,external_examples=True)
        for i in range(3):
            add_example(store,"conclusion",scope("scenario","development"),permit=True)
        with store.read() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='few_shot_fts'").fetchone())
        compatible=Store(path);compatible.initialize()
        if compatible.capabilities["trigram"]:
            with compatible.read() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM few_shot_fts WHERE few_shot_fts MATCH 'explain'").fetchone()[0],3)
        with compatible.write() as db:
            db.execute("UPDATE few_shot_examples SET search_text='demo' WHERE id=1")
            if compatible.capabilities["trigram"]:
                self.assertEqual(db.execute("SELECT count(*) FROM few_shot_fts WHERE few_shot_fts MATCH 'demo'").fetchone()[0],1)
        memory=Memory(compatible,EvidenceService(compatible),lambda *_:None)
        for ident in range(8):
            memory.rule_edit("Use a compact formatting style "+str(ident)+" " +"x"*100,scope("global"))
        snap=compile_snapshot(compatible,"explain 结论","development")
        self.assertLessEqual(len(snap.examples),2)
        self.assertLessEqual(len(snap.rules),5)
        self.assertLessEqual(len(snap.content.encode("utf-8")),1900)

    def test_clear_removes_memory_and_only_owned_data(self):
        fixture=self.core
        before=Path(fixture.CONFIG_PATH).read_bytes()
        train(self.store,self.path)
        self.core.aoi_memory.clear()
        self.assertIsNone(compile_snapshot(self.store,DRAFT,"development"))
        with self.store.read() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM optimization_events").fetchone()[0],0)
        self.assertEqual(before,Path(fixture.CONFIG_PATH).read_bytes())
