# -*- coding: utf-8 -*-
"""Phase B: one real provider request through the production semantic learning path.

Exactly one inference request per provider. No retry, no fallback model, synthetic
evidence only, isolated throw-away database.
"""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

PROFILE = TemporaryDirectory()
ROOT = Path(PROFILE.name)
for _name, _file in (("PROMPT_OPT_CONFIG", "config.json"), ("PROMPT_OPT_STATS", "stats.json"),
                     ("PROMPT_OPT_HISTORY", "history.jsonl"), ("PROMPT_OPT_CACHE", "cache.json"),
                     ("PROMPT_OPT_LOG", "runs.log"), ("PROMPT_OPT_STYLE", "style.md"),
                     ("PROMPT_OPT_AOI", "aoi.db")):
    os.environ[_name] = str(ROOT / _file)
sys.path.insert(0, r"C:\Users\o\Documents\deepseek-harness\default-workspace\prompt-optimizer\src")

import prompt_optimizer_clipboard as core  # noqa: E402
from aoi.evidence import Event, record  # noqa: E402
from aoi.learning import learn  # noqa: E402
from aoi.adaptation import compile_snapshot  # noqa: E402
from aoi.semantic import authorize, authorize_source, claim, run  # noqa: E402
from aoi.store import Store  # noqa: E402

TEXT = "以后改写不要使用 emoji。"
DAYS = ["2026-11-%02d" % (10 + i) for i in range(6)]

PROVIDERS = {
    "opencode": dict(model="opencode:deepseek-v4.1-flash", input_price=300000, output_price=1200000),
    "gemini": dict(model="gemini:gemini-3.1-flash-lite", input_price=250000, output_price=1500000),
}


def phase(name):
    spec = PROVIDERS[name]
    store = Store(ROOT / ("aoi-%s.db" % name))
    store.configure(enabled=True, apply=True, cloud_selected=True, external_examples=False)
    store.authorize("fixture", allow_generalize=True, allow_cloud=True)
    with store.write() as db:
        for index, day in enumerate(DAYS):
            record(db, Event("g%d" % index, "fixture", "e%d" % index, "raw_only", "imported_chat",
                             "unknown", "external_selection", day + "T09:00:00+00:00",
                             scenario="development", draft_author="user_selected_draft", raw=TEXT))
    learn(store, at="2026-12-31T00:00:00.000000+00:00")

    authorize(store, model=spec["model"], requests=1, tokens=12000, cost_limit=10000,
              input_price=spec["input_price"], output_price=spec["output_price"])
    authorize_source(store, "fixture", True)
    lease = claim(store, at="2026-12-31T00:00:00.000000+00:00")
    if lease is None:
        return {"provider": name, "status": "no_lease"}
    body = json.loads(lease.body)
    calls = {"n": 0}

    def provider(model, task, system, user, **params):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("second call blocked by test harness")
        return core._model_client.generate(model, task, system, user, **params)

    ok = run(store, lease, provider, clock=lambda: "2026-12-31T00:00:00.000000+00:00")
    with store.read() as db:
        job = db.execute("SELECT * FROM learning_jobs ORDER BY rowid DESC LIMIT 1").fetchone()
        rules = db.execute("SELECT topic,rule_text,status,category FROM preference_rules").fetchall()
        evidence = db.execute("SELECT count(*), count(DISTINCT event_id) FROM rule_evidence").fetchone()
    snapshot = compile_snapshot(store, "帮我改写这段说明文字", "development",
                                at="2026-12-31T00:00:00.000000+00:00")
    return {
        "provider": name, "model": spec["model"], "run": ok, "calls": calls["n"],
        "events_in_batch": len(body.get("events", [])),
        "job_status": job["status"], "error_code": job["error_code"],
        "in_tokens": job["input_tokens"], "out_tokens": job["output_tokens"],
        "cost_micros": job["cost_micros"],
        "cost_usd": (job["cost_micros"] or 0) / 1e6,
        "rules": [(r["topic"], r["rule_text"], r["status"], r["category"]) for r in rules],
        "evidence": {"rows": evidence[0], "events": evidence[1]},
        "injected": None if snapshot is None else snapshot.content[:300],
    }


def main():
    name = sys.argv[1]
    result = phase(name)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
