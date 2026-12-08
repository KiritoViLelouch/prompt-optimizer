"""Fixed, synthetic AOI ablation through the ordinary optimizer request path."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import sqlite3
from statistics import mean
from time import perf_counter_ns
from unittest.mock import patch

from ui_fixture import UIFixture
from aoi.adaptation import compile_snapshot, valid_snapshot, add_example
from aoi.imports import preview
from aoi.learning import learn, qualifying_groups
from aoi.store import Store, scope
from enhancement import rewrite_input
from model_client import Operation, Result, Usage


ARMS = {"A":"2.2-compatible payload", "B":"related rules", "C":"related rules and allowed examples"}


def normalized(text):
    return " ".join(text.casefold().split())


def disjoint_split(rows, cutoff):
    """Exclude boundary-crossing sessions and near-duplicate connected components."""
    cutoff = datetime.fromisoformat(cutoff)
    if cutoff.utcoffset() is None:
        raise ValueError("missing_evaluation_timezone")
    def date(row):
        try:
            value = datetime.fromisoformat(row.get("at") or "")
        except (ValueError, TypeError):
            return None
        return value if value.utcoffset() is not None else None
    dates = {row["id"]: date(row) for row in rows}
    if len(dates) != len(rows):
        raise ValueError("duplicate_fixture_id")
    candidates = sorted((r for r in rows if dates[r["id"]]),key=lambda r:dates[r["id"]])
    parents = list(range(len(candidates)))

    def root(index):
        while index != parents[index]:
            index = parents[index]
        return index

    for index, left in enumerate(candidates):
        a = normalized(left["draft"])
        for other in range(index):
            right = candidates[other]
            b = normalized(right["draft"])
            similar = a == b or (min(len(a),len(b))>=20 and
                                  SequenceMatcher(None,a,b,autojunk=False).ratio()>=.88)
            if left["group"]==right["group"] or similar:
                parents[root(index)]=root(other)
    clusters = {}
    for index, row in enumerate(candidates):
        clusters.setdefault(root(index),[]).append(row)
    train, test, excluded = [], [], []
    for group in clusters.values():
        if max(dates[row["id"]] for row in group)<cutoff:
            train.extend(group)
        elif min(dates[row["id"]] for row in group)>=cutoff:
            test.extend(group)
        else:
            excluded.extend(group)
    excluded.extend(row for row in rows if not dates[row["id"]])
    return train,test,excluded


def edit_distance(left,right):
    """Unit-cost character-level Levenshtein, measured in Python code points."""
    if len(left)<len(right):
        left,right=right,left
    previous=list(range(len(right)+1))
    for i,character in enumerate(left,1):
        line=[i]
        for j,other in enumerate(right,1):
            line.append(min(line[-1]+1,previous[j]+1,previous[j-1]+(character!=other)))
        previous=line
    return previous[-1]


def percentile(samples, fraction=.95):
    return round(sorted(samples)[max(0,math.ceil(fraction*len(samples))-1)],3)


def measurements(core, draft, at):
    def timed(callback):
        started=perf_counter_ns()
        callback()
        return (perf_counter_ns()-started)/1_000_000

    def select():
        return compile_snapshot(core.aoi_store,draft,"development",at=at)

    def front():
        session=core.new_enhancement_session(draft,single=True)
        settings=session.settings(session.candidate_ids[0])
        snap=settings.aoi
        assert snap and valid_snapshot(core.aoi_store,snap,at=at)
        rewrite_input(draft,settings)
        core.result_cache_key(draft,"",settings.depth,settings.model,settings.style,aoi=snap)

    warmed=select()
    assert warmed, "Performance case requires eligible memory"
    retrieval=[timed(select) for _ in range(120)]
    frontend=[timed(front) for _ in range(60)]
    available = core.aoi_evidence.active
    core.aoi_evidence.active=False
    def base():
        session=core.new_enhancement_session(draft,single=True)
        settings=session.settings(session.candidate_ids[0])
        rewrite_input(draft,settings)
        core.result_cache_key(draft,"",settings.depth,settings.model,settings.style)
    try:
        baseline=[timed(base) for _ in range(60)]
    finally:
        core.aoi_evidence.active=available
    def reopen():
        compile_snapshot(Store(core.aoi_store.path),draft,"development",at=at)
    cold=[timed(reopen) for _ in range(30)]
    with ThreadPoolExecutor(4) as pool:
        concurrent=list(pool.map(lambda _:timed(select),range(96)))
    broken=core.aoi_store.path.with_name("broken-fixture.db")
    broken.write_bytes(b"synthetic corrupt db")
    assert compile_snapshot(Store(broken),draft,"development",at=at) is None
    with core.aoi_store.write():
        locked_ms=timed(select)
    warm=percentile(retrieval)
    overhead=round(max(0,percentile(frontend)-percentile(baseline)),3)
    return {"warm_retrieval_p95_ms":warm,"fresh_connection_p95_ms":percentile(cold),
            "concurrent_four_worker_p95_ms":percentile(concurrent),"baseline_build_p95_ms":percentile(baseline),
            "aoi_build_and_verify_p95_ms":percentile(frontend),"estimated_front_p95_delta_ms":overhead,
            "repetitions":{"warm":120,"fresh":30,"concurrent":96,"build":60},
            "retrieval_15ms":"PASS" if warm<=15 else "FAIL",
            "local_front_50ms":"PASS" if overhead<=50 else "FAIL",
            "corrupt_rollback":"PASS","writer_lock_wal_read_ms":round(locked_ms,3),
            "writer_lock_wal_read":"PASS" if locked_ms<50 else "FAIL"}


def replay(path):
    raw=path.read_bytes()
    document=json.loads(raw)
    evaluation=document["evaluation_at"]
    learning,holdout,excluded=disjoint_split(document["events"],evaluation)
    if not learning or not holdout or any("responses" in event for event in learning):
        raise ValueError("invalid_synthetic_split")
    source=UIFixture(config={"scenario":"development","candidates":1})
    core=source.app
    output=[]
    expected_calls=0
    try:
        source_dir=Path(source.profile.name)
        source_path=source_dir/"training.json"
        messages=[{"schema_version":1,"source_id":"synthetic-aoi-benchmark","conversation_id":group["group"],
                   "event_id":group["id"],"occurred_at":group["at"],"author":"human","provenance":"human_message",
                   "text":group["draft"],"scenario":"development"} for group in learning]
        source_path.write_text(json.dumps(messages,ensure_ascii=False),encoding="utf-8")
        core.aoi_store.configure(enabled=True)
        core.aoi_evidence.refresh()
        imported=preview(source_path)
        count=imported.commit(core.aoi_store,allow_generalize=True)
        learned=learn(core.aoi_store,at=evaluation)
        assert count==learned==len(learning)
        assert imported.commit(core.aoi_store,allow_generalize=True)==0
        ineffective_leak = "Fixture other project private instructions"
        core.aoi_memory.rule_edit(ineffective_leak,scope("project","other-project"))
        add_example(core.aoi_store,"terms",scope("scenario","development"),permit=True)
        add_example(core.aoi_store,"conclusion",scope("scenario","development"),permit=True)
        with core.aoi_store.read() as db:
            rows=db.execute("SELECT id,topic,status,scope_key FROM preference_rules WHERE source='auto'").fetchall()
            rules={row["topic"]:dict(row) for row in rows}
            assert set(rules)=={"english_terms","conclusion_first"}
            assert all(row["status"]=="active" and row["scope_key"]=="global" for row in rules.values())
            assert db.execute("SELECT count(*) FROM optimization_events WHERE user_final_text IS NOT NULL").fetchone()[0]==0
            trace = {}
            for topic,rule in rules.items():
                groups = qualifying_groups(db,rule["id"],evaluation)
                trace[topic] = {**rule,"independent_groups":len(groups),
                                "trusted_days":sorted({row["day"] for row in groups}),
                                "support_groups":[row["optimization_group_id"] for row in groups
                                                  if row["polarity"]=="support"]}
        def fixed_select(store,draft,scenario,project=None,target=None):
            return compile_snapshot(store,draft,scenario,project,target,at=evaluation)
        with patch.object(core,"compile_snapshot",side_effect=fixed_select), \
                patch.object(core,"valid_snapshot",side_effect=lambda store,snapshot:valid_snapshot(store,snapshot,at=evaluation)), \
                patch.object(core,"cache_get",return_value=None), patch.object(core,"cache_put"):
            for arm in ARMS:
                core.aoi_store.configure(apply=arm!="A",external_examples=arm=="C")
                core.aoi_evidence.refresh()
                for case in holdout:
                    session=core.new_enhancement_session(case["draft"],single=True)
                    pending=session.start_initial(session.candidate_ids[0])
                    captured=[]
                    def fake(system,draft,**options):
                        captured.append((system,draft,options["model"],options["depth"]))
                        assert not options["cancelled"]()
                        return Result(case["responses"][arm],Usage(),0,None,0.0,1)
                    with patch.object(core,"_call_model_stream",side_effect=fake):
                        text=core.run_enhancement(session,pending,Operation(2,1))
                    assert text and len(captured)==1
                    expected_calls += 1
                    system,draft,model,depth=captured[0]
                    snapshot=pending.settings.aoi
                    seen=sorted(item.topic for item in snapshot.rules) if snapshot else []
                    examples=len(snapshot.examples) if snapshot else 0
                    assert ineffective_leak not in system and draft==case["draft"]
                    assert seen==sorted(case["topics"] if arm!="A" else []),(case["id"],arm,seen)
                    assert examples==(case["examples"] if arm=="C" else 0),(case["id"],arm,examples)
                    assert ("Optional local writing preferences" in system)==bool(snapshot)
                    failure=[item for item in case["required"] if item.casefold() not in text.casefold()]
                    failure.extend(item for item in case["forbidden"] if item.casefold() in text.casefold())
                    gold=case["synthetic_target"]
                    distance=edit_distance(text,gold)
                    output.append({"case":case["id"],"arm":arm,"model":model,"depth":depth,"rule_topics":seen,
                                   "examples":examples,"checks_failed":failure,"edit_distance":distance,
                                   "normalized_edit_distance":distance/max(len(text),len(gold),1),
                                   "request_count":len(captured)})
        assert expected_calls==len(holdout)*3 and not any(row["checks_failed"] for row in output)
        performance=measurements(core,holdout[0]["draft"],evaluation)
        core._model_client.open_request.assert_not_called()
        aggregates={}
        for arm in ARMS:
            trials=[row for row in output if row["arm"]==arm]
            aggregates[arm]={"synthetic_cases":len(trials),"fixture_intent_pass":sum(not row["checks_failed"] for row in trials),
                             "mean_synthetic_edit_distance":round(mean(row["normalized_edit_distance"] for row in trials),4),
                             "fake_requests":sum(row["request_count"] for row in trials)}
        passed = all(performance[key]=="PASS" for key in
                     ("retrieval_15ms","local_front_50ms","corrupt_rollback","writer_lock_wal_read"))
        return {"status":"PASS" if passed else "FAIL","data":"synthetic_only","fixture_sha256":sha256(raw).hexdigest(),
                "raw_only_trace":trace,
                "environment":{"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                               "journal_mode":core.aoi_store.capabilities["journal_mode"],
                               "fts_trigram":core.aoi_store.capabilities["trigram"]},
                "split":{"evaluation_at":evaluation,"training":count,"holdout":len(holdout),"excluded":len(excluded),
                         "training_ids":[row["id"] for row in learning],"holdout_ids":[row["id"] for row in holdout],
                         "excluded_ids":[row["id"] for row in excluded]},
                "arms":ARMS,"aggregates":aggregates,"trials":output,"performance":performance,
                "unexpected_memory_injections":0,"scope_leaks":0,"extra_foreground_requests":0,"real_model_requests":0,
                "actual_user_benefit":"NOT RUN","user_blind_preference":"NOT RUN","real_no_edit_adoption":"NOT RUN",
                "real_semantic_cost":"NOT RUN","live_ttft":"NOT RUN","windows_native":"NOT RUN"}
    finally:
        core.aoi_evidence.queue.join()
        core.aoi_memory.stop()
        source.close()


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--corpus",type=Path,default=Path(__file__).with_name("fixtures")/"aoi_personalization.json")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=replay(args.corpus)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"{result['status']}: {result['split']['training']} training messages, "
          f"{result['split']['holdout']} held-out tasks, {len(result['trials'])} synthetic requests. "
          "Real-user benefit: NOT RUN.")
    raise SystemExit(0 if result["status"] == "PASS" else 1)
