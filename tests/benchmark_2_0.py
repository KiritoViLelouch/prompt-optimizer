"""Replay Benchmark 2.0 without sending credentials or contacting a model."""
from argparse import ArgumentParser
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from test_prompt_optimizer_21 import LUNA, compatible_stream
from ui_fixture import ROOT, UIFixture
from model_client import ADAPTERS, ModelError, Operation

BASELINE = "4f5c0f9b8ac1c533743367dfbb1982db1a126dc5"
DATASET = ROOT / "tests/fixtures/benchmark_2_0.json"


def quality_review(*, intent_changed=False, missing_constraints=(), invented_tasks=()):
    """Apply hard-fail rules to explicit reviewer judgments without matching words."""
    reasons = []
    if intent_changed:
        reasons.append({"reason": "changed_intent"})
    if missing_constraints:
        reasons.append({"reason": "missing_constraints", "details": list(missing_constraints)})
    if invented_tasks:
        reasons.append({"reason": "invented_tasks", "details": list(invented_tasks)})
    return {"status": "FAIL" if reasons else "PASS", "hard_failures": reasons}


def hard_failure_controls():
    controls = {
        "missed_constraint": quality_review(missing_constraints=["no added dependencies"]),
        "changed_intent": quality_review(intent_changed=True),
        "invented_task": quality_review(invented_tasks=["refactor the migration"]),
        "semantic_equivalence": quality_review(),
    }
    assert [value["status"] for value in controls.values()] == ["FAIL", "FAIL", "FAIL", "PASS"]
    return controls


def baseline_case(app, case):
    app.cache_clear()
    app.CANDIDATES = 1
    calls = 0
    first = None
    start = monotonic()

    def replay(_system, _message, *, on_delta, **_):
        nonlocal calls, first
        calls += 1
        first = monotonic() - start
        on_delta(case["example"])
        return case["example"]

    app._call_model_stream = replay
    result = app.generate_candidates_streaming(case["draft"], None)
    elapsed = monotonic() - start
    assert result == [case["example"]] and calls == 1
    cache_start = monotonic()
    assert app.generate_candidates_streaming(case["draft"], None) == result and calls == 1
    return {
        "model": LUNA, "scenario": None, "depth": "legacy_terse", "attempts": calls,
        "first_token_sec": first, "total_sec": elapsed, "status": "PASS",
        "provider_usage": None, "estimated_cost": None,
        "cache_hit": {"attempts": 0, "first_token_sec": None, "total_sec": monotonic() - cache_start},
        "iteration_status": "NOT RUN" if case["steps"] else None,
    }


def core_case(app, case):
    app.cache_clear()
    app.set_scenario(case["scenario"])
    session = app.new_enhancement_session(case["draft"])
    candidate = session.candidate_ids[0]
    pending = session.start_initial(candidate)
    assert pending.settings.depth == case["depth"]
    assert pending.settings.scenario == case["scenario"]
    calls = []
    metrics = []
    operation = None
    started = None
    previews = []
    replay_text = case["example"]

    def replay(req, **_):
        calls.append({"url": req.full_url, "payload": json.loads(req.data)})
        return compatible_stream(replay_text, usage={"prompt_tokens": 40, "completion_tokens": 20,
                                                     "total_tokens": 60})

    def event(_ids, state, _text):
        if state == "streaming":
            previews.append(monotonic() - started)

    def run(job, expected_attempts):
        nonlocal operation, started
        operation = Operation(max_attempts=2)
        previews.clear()
        started = monotonic()
        result = app.run_enhancement(session, job, operation, on_event=event)
        elapsed = monotonic() - started
        assert result == replay_text
        assert operation.attempts == expected_attempts
        metrics.append({
            "action": job.action, "model": job.settings.model, "scenario": job.settings.scenario,
            "depth": job.settings.depth, "status": "PASS", "logical_requests": operation.logical_requests,
            "attempts": operation.attempts, "first_token_sec": previews[0] if previews else None,
            "total_sec": elapsed, "provider_usage": None,
            "simulated_usage": {"input_tokens": 40, "output_tokens": 20, "total_tokens": 60}
            if expected_attempts else None, "estimated_cost": None,
            "timeout": False, "truncation": False, "empty": False,
            "retries": max(operation.attempts - operation.logical_requests, 0),
        })

    app._model_client.open_request = replay
    run(pending, 1)
    first = session.selected(candidate)
    assert first and first.text == replay_text
    initial = session
    session = app.new_enhancement_session(case["draft"])
    cache_id = session.candidate_ids[0]
    run(session.start_initial(cache_id), 0)
    metrics[-1]["action"] = "cache_hit"
    session = initial

    for step in case["steps"]:
        action = step["action"]
        before = len(calls)
        if action == "manual_edit":
            session.edit(candidate, step["example"])
            assert session.selected(candidate).action == "manual_edit"
        elif action == "select_first":
            session.select(candidate, first.id)
            assert session.selected(candidate) == first
        else:
            previous = session.selected(candidate)
            iteration = session.prepare(candidate, action, feedback=step.get("feedback", ""),
                                        model=step.get("model"))
            assert len(calls) == before
            replay_text = step["example"]
            confirmation = None
            if iteration.requires_confirmation:
                assert iteration.target_provider == "gemini"
                assert iteration.content_categories == ("original_draft", "selected_version", "feedback")
                try:
                    session.begin(iteration)
                except ModelError as error:
                    assert error.code == "provider_confirmation_required"
                else:
                    raise AssertionError("Provider change accepted without confirmation")
                assert len(calls) == before
                confirmation = iteration.target_provider
            run(session.begin(iteration, confirm_provider=confirmation), 1)
            record = calls[-1]
            assert record["url"] == ADAPTERS[iteration.target_provider].endpoint
            content = record["payload"]["messages"][1]["content"]
            if action in ("refine", "more_complete"):
                sent = json.loads(content)
                assert sent["original_draft"] == case["draft"]
                assert sent["selected_version"] == previous.text
                assert sent.get("feedback") == step.get("feedback")
            else:
                assert content == case["draft"]
            assert len(calls) == before + 1
            continue
        assert len(calls) == before
        metrics.append({"action": action, "status": "PASS", "attempts": 0})
    assert session.original_draft == case["draft"]
    return metrics


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    root = str(ROOT)

    with TemporaryDirectory() as directory:
        source = Path(directory) / "baseline.py"
        source.write_bytes(subprocess.check_output(
            ["git", "show", f"{BASELINE}:src/prompt_optimizer_clipboard.py"], cwd=root))
        core = UIFixture()
        baseline = UIFixture(source)
        core.app._model_client.credential = lambda _provider: "fixture-only"
        try:
            results = [{
                "id": case["id"], "baseline": baseline_case(baseline.app, case),
                "core": core_case(core.app, case),
                "review_key": {"preserve": case["preserve"], "avoid": case["avoid"]},
                "live_quality": "NOT RUN",
            } for case in dataset["cases"]]
        finally:
            baseline.close()
            core.close()

    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    report = {
        "dataset": dataset["fixture_version"], "environment": platform.platform(),
        "python": platform.python_version(), "runs_per_case": 1, "baseline_sha": BASELINE,
        "core_head": revision, "fixture": "synthetic outputs, usage, timing and provider responses",
        "live_status": "NOT RUN", "pricing_status": "NOT RUN", "results": results,
        "hard_failure_controls": hard_failure_controls(),
    }
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(results)} fixture cases and 4 review controls passed. Live API: NOT RUN.")


if __name__ == "__main__":
    main()
