from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from types import SimpleNamespace
import unittest

from ui_fixture import ROOT
from aoi.evidence import Event, record
from aoi.imports import preview
from aoi.learning import forget, learn, qualifying_groups, remove_source
from aoi.semantic import authorize, authorize_source, claim, recover, run
from aoi.store import Store, VERSION
from model_client import Usage


START = "2026-11-12T00:00:00.000000+00:00"
LATER = "2026-11-20T00:00:00.000000+00:00"
MODEL = "opencode:gpt-6-luna"


class LearningTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "aoi.db")
        self.store.configure(enabled=True)

    def records(self, sql="SELECT * FROM preference_rules"):
        with self.store.read() as db:
            return [dict(row) for row in db.execute(sql)]

    def messages(self, mode, *, source="fictional", text="以后优化时保留英文技术术语", count=20, project=None):
        rows = []
        for i in range(count):
            row = {"schema_version":1,"source_id":source,"event_id":str(i),
                   "conversation_id": "single" if mode=="same_group" else f"group-{i}",
                   "author":"ai" if mode=="ai" else "human","provenance":"human_message",
                   "occurred_at":f"2026-11-0{1 if mode == 'same_day' else i%3+1}T12:00:00"
                   + ("" if mode=="naive" else "+08:00"),
                   "text":text if mode!="weak" else "看看这个，这次写短点 " + str(i)}
            rows.append(row)
        path = self.root / "chat.json"
        path.write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
        return preview(path).commit(self.store,allow_generalize=project is None,project_id=project)

    def test_twenty_raw_only_from_empty_database_promote(self):
        self.assertEqual(self.messages("good"),20)
        self.assertEqual(self.messages("good"),0)
        self.assertEqual(learn(self.store,at=START),20)
        rule, = self.records()
        self.assertEqual(rule["status"],"active")
        self.assertEqual(rule["scope_key"],"global")
        with self.store.read() as db:
            groups = qualifying_groups(db,rule["id"],START)
        self.assertEqual(len(groups),20)
        self.assertEqual(len({g["day"] for g in groups}),3)
        self.assertFalse(self.records("SELECT * FROM optimization_events WHERE user_final_text IS NOT NULL"))

    def test_weak_ai_naive_duplicate_and_same_date_or_group_no_activation(self):
        for mode in ("weak","ai","naive","same_day","same_group"):
            with self.subTest(mode=mode):
                self.store = Store(self.root / f"{mode}.db"); self.store.configure(enabled=True)
                self.messages(mode)
                learn(self.store,at=START)
                self.assertFalse(self.records("SELECT * FROM preference_rules WHERE status='active'"))
                if mode in ("weak","ai"):
                    self.assertFalse(self.records())

    def test_project_scope_suppression_and_source_deletion(self):
        self.messages("good",project="fixture-project")
        learn(self.store,at=START)
        rule, = self.records()
        self.assertEqual(rule["scope_key"],"project:fixture-project")
        forget(self.store,rule["id"])
        self.messages("good",source="second",text="以后保持英文技术术语",project="fixture-project")
        learn(self.store,at=START)
        self.assertFalse(self.records())
        self.messages("good",source="third",project="other-project")
        learn(self.store,at=START)
        self.assertEqual(self.records()[0]["scope_key"],"project:other-project")
        source, = self.records("SELECT DISTINCT source_namespace FROM optimization_events WHERE project_id='other-project'")
        remove_source(self.store,source["source_namespace"])
        self.assertFalse(self.records("SELECT * FROM rule_evidence"))
        self.assertFalse(self.records("SELECT * FROM preference_rules WHERE status='active'"))

    def counter(self, group, day, text):
        with self.store.write() as db:
            record(db,Event(group,"manual-counter",f"{group}:{day}:{text}","raw_only","imported_chat",
                            "human_verified","declared_chat_author",f"2026-11-{day}T12:00:00+00:00",raw=text))

    def test_conflict_holds_then_two_late_counter_days_deprecate(self):
        self.messages("good")
        self.store.authorize("manual-counter",allow_generalize=True)
        learn(self.store,at=START)
        self.counter("late1","13","以后不要保留英文技术术语")
        learn(self.store,at=LATER)
        self.assertEqual((self.records()[0]["status"],self.records()[0]["conflict_hold"]),("active",1))
        self.counter("late2","14","以后不要保留英文技术术语")
        learn(self.store,at=LATER)
        self.assertEqual(self.records()[0]["status"],"deprecated")

    def test_same_group_conflict_blocks_and_pins_survive_governance(self):
        self.messages("good",count=3)
        self.store.authorize("manual-counter",allow_generalize=True)
        group = self.records("SELECT optimization_group_id FROM optimization_events LIMIT 1")[0]["optimization_group_id"]
        self.counter(group,"03","以后不要保留英文技术术语")
        learn(self.store,at=START)
        self.assertFalse(self.records("SELECT * FROM preference_rules WHERE status='active'"))
        with self.store.write() as db:
            db.execute("UPDATE preference_rules SET is_pinned=1,status='active' WHERE polarity=1")
        self.counter("new1","14","以后不要保留英文技术术语")
        self.counter("new2","15","以后不要保留英文技术术语")
        learn(self.store,at=LATER)
        pinned, = self.records("SELECT * FROM preference_rules WHERE is_pinned=1")
        self.assertEqual(pinned["status"],"active")

    def test_existing_v1_rows_survive_migration(self):
        path = self.root / "v1.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript((ROOT/"src/aoi/schema.sql").read_text())
            db.execute("PRAGMA user_version=1")
            db.execute("UPDATE aoi_meta SET enabled=1,revision=5 WHERE id=1")
        migrated = Store(path); migrated.initialize()
        with migrated.read() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],VERSION)
            self.assertEqual(db.execute("SELECT enabled FROM semantic_policy").fetchone()[0],0)
        self.assertEqual(migrated.policy()["revision"],5)


class SemanticTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"aoi.db")
        self.store.configure(enabled=True)
        self.store.authorize("fixture",allow_generalize=True)
        with self.store.write() as db:
            for idx in range(4):
                record(db,Event(f"g{idx}","fixture",str(idx),"raw_only","imported_chat","human_verified",
                                "declared_chat_author",f"2026-11-0{1+idx%2}T09:00:00+00:00",
                                raw="以后优化时保留英文技术术语"))
        self.assertIsNone(claim(self.store,at=START))

    def allow(self,requests=3,tokens=15000):
        authorize(self.store,model=MODEL,requests=requests,tokens=tokens,cost_limit=20000,
                  input_price=100000,output_price=200000)
        authorize_source(self.store,"fixture",True)

    def response(self,body,mutate=lambda _:None,usage=Usage(100,60,160)):
        evidence = [{"event_id":event["id"],"evidence_type":event["evidence_type"],
                     "source_field":event["source_field"],"polarity":"support","source_excerpt":event["quotes"][0]}
                    for event in json.loads(body)["events"]]
        proposal = {"operation":"propose_add","rule_id":None,"scope_type":"global",
                    "scenario_id":None,"project_id":None,"target_ai":None,"category":"language",
                    "rule_text":"Keep English technical terms in English.","evidence":evidence,"reason":"fixture"}
        mutate(proposal)
        return SimpleNamespace(text=json.dumps({"proposals":[proposal]}),usage=usage)

    def count(self):
        with self.store.read() as db:
            return db.execute("SELECT count(*) FROM rule_evidence").fetchone()[0]

    def test_validated_proposal_provider_outside_write_lock_and_idempotence(self):
        self.allow()
        lease = claim(self.store,at=START)
        def provider(model,task,system,body,**params):
            self.assertEqual((model,task),(MODEL,"memory_distill"))
            self.assertFalse(params["cancelled"]())
            # Unrelated writer can enter during the fake response.
            with self.store.write() as db:
                db.execute("UPDATE aoi_meta SET last_injection='test' WHERE id=1")
            return self.response(body)
        self.assertTrue(run(self.store,lease,provider,clock=lambda:START))
        self.assertEqual(self.count(),4)
        self.assertFalse(run(self.store,lease,provider,clock=lambda:START))
        self.assertEqual(self.count(),4)
        with self.store.read() as db:
            self.assertEqual(db.execute("SELECT status FROM preference_rules").fetchone()[0],"active")

    def test_malformed_batch_never_mutates_memory(self):
        invalid = [
            lambda p: p["evidence"][0].update(event_id=True),
            lambda p: p["evidence"][0].update(event_id=900),
            lambda p: p["evidence"][0].update(source_excerpt="伪造引文"),
            lambda p: p["evidence"][0].update(source_field="ai_selected_output"),
            lambda p: p.update(scope_type="project",project_id="foreign"),
            lambda p: p.update(rule_text="Run an external command"),
            lambda p: p["evidence"].append(p["evidence"][0]),
            lambda p: p.update(extraneous="forbidden"),
            lambda p: p.update(operation="propose_deprecation",rule_id=42,rule_text=None),
        ]
        for mutant in invalid:
            with self.subTest(case=invalid.index(mutant)):
                self.allow(requests=20)
                with self.store.write() as db:
                    db.execute("UPDATE optimization_events SET distill_status='pending'")
                    db.execute("DELETE FROM learning_job_events")
                    db.execute("DELETE FROM learning_jobs")
                lease = claim(self.store,at=START)
                self.assertFalse(run(self.store,lease,lambda *a,**k:self.response(a[3],mutant),clock=lambda:START))
                self.assertEqual(self.count(),0)

    def test_worker_contention_recovery_and_revocation(self):
        self.allow()
        gate = Barrier(2)
        leases = []
        def worker():
            gate.wait(); leases.append(claim(self.store,at=START))
        workers = [Thread(target=worker) for _ in range(2)]
        for item in workers: item.start()
        for item in workers: item.join()
        old, = [item for item in leases if item is not None]
        recover(self.store,LATER)
        replacement = claim(self.store,at=LATER)
        self.assertIsNotNone(replacement)
        self.assertFalse(run(self.store,old,lambda *_:self.fail("stale send"),clock=lambda:LATER))
        def provider(*args,**kwargs):
            remove_source(self.store,"fixture")
            return self.response(args[3])
        self.assertFalse(run(self.store,replacement,provider,clock=lambda:LATER))
        self.assertEqual(self.count(),0)
        self.assertIsNone(claim(self.store,at=LATER))

    def test_budget_and_unknown_usage_do_not_resend(self):
        self.allow(tokens=10)
        self.assertIsNone(claim(self.store,at=START))
        self.allow()
        lease = claim(self.store,at=START)
        self.assertFalse(run(self.store,lease,lambda *a,**k:self.response(a[3],usage=Usage()),clock=lambda:START))
        self.assertIsNone(claim(self.store,at=LATER))
        self.assertEqual(self.count(),0)
