"""Offline RC gates through the real semantic and foreground provider paths."""

from contextlib import ExitStack
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.error import HTTPError

from test_aoi_integration import core
from aoi import semantic
from aoi.adaptation import add_example, compile_snapshot
from aoi.evidence import Event, record
from aoi.learning import attach, open_topic, put_rule, qualifying_groups
from aoi.store import Store, scope
from enhancement import Session, Settings
from model_client import Client, ModelError, Operation, Usage

OPEN_CODE = "opencode:gpt-6-luna"
GEMINI = "gemini:gemini-3.1-flash-lite"
DATE = "2026-11-16T00:00:00+00:00"
LATER = "2026-11-24T00:00:00+00:00"
GLOBAL = scope("global")
DRAFT = "请改写这段示例文字"
NEGATIVE = "不要使用 emoji"
PROSE = "使用自然段"
MARKERS = ("Bearer fixtureBearer", "sk-FAKE_TEST_ONLY", "Authorization",
           "?key=fake_query_fixture", "AIzaFAKE_TEST_ONLY", "x-goog-api-key", "synthetic customer memo")
HOSTILE = " ".join(MARKERS)


def document(events, text=NEGATIVE, *, operation="propose_add", rule_id=None, excerpt=0):
    evidence = [{"event_id": event["id"], "evidence_type": event["evidence_type"],
                 "source_field": event["source_field"], "source_excerpt": event["quotes"][excerpt],
                 "polarity": "contradict" if operation == "propose_deprecation" else "support"}
                for event in events]
    return {"proposals": [{"operation": operation, "rule_id": rule_id, "rule_text": text,
                           "scope_type": "global", "scenario_id": None, "project_id": None,
                           "target_ai": None, "category": "formatting", "reason": "fixture",
                           "evidence": evidence}]}


def reference_document(events, text=NEGATIVE):
    return {"proposals": [{"operation": "propose_add", "rule_id": None, "category": "formatting",
                           "rule_text": text, "evidence": [{"event_id": event["event_id"],
                                                           "quote_id": event["quotes"][0]["quote_id"]}
                                                          for event in events]}]}


def completion(text="rewritten example", *, stream=False, inputs=160, outputs=40):
    usage = {"prompt_tokens": inputs, "completion_tokens": outputs, "total_tokens": inputs + outputs}
    packet = {"choices": [{"delta" if stream else "message": {"content": text},
                           "finish_reason": "stop"}], "usage": usage}
    content = json.dumps(packet)
    return BytesIO((f"data: {content}\n\ndata: [DONE]\n\n" if stream else content).encode("utf-8"))


class ClauseValidatorTests(TestCase):
    def validate(self, text, quote, *, other_quotes=()):
        event = {"id": 1, "quotes": [quote, *other_quotes], "scope": GLOBAL,
                 "evidence_type": "raw_input", "source_field": "user_raw_input"}
        row = {"id": 1, "author_kind": "human_verified", "signal_type": "raw_only",
               "source_origin": "live_optimize"}
        return semantic.proposals(json.dumps(document([event], text)), {1: (row, event)}, [])

    def test_baseline_mixed_quote_validates_only_the_bound_direction(self):
        quote = "不要使用 emoji，请使用自然段。"
        self.assertEqual(self.validate(NEGATIVE, quote)[0][3], -1)
        self.assertEqual(self.validate(PROSE, quote)[0][3], 1)
        with self.assertRaisesRegex(ValueError, "^evidence_attribution$"):
            self.validate("不要使用自然段", quote)

    def test_explicit_negatives_share_the_rule_identity(self):
        for quote in ("以后改写不要使用 emoji。", "请不要使用 emoji。", "改写时禁止使用 emoji。"):
            with self.subTest(quote=quote):
                decision, = self.validate(NEGATIVE, quote)
                self.assertEqual(decision[2:4], (open_topic("使用 emoji"), -1))
                with self.assertRaisesRegex(ValueError, "^evidence_attribution$"):
                    self.validate("使用 emoji", quote)

    def test_qualifiers_reminders_and_double_negation_are_never_prohibitions(self):
        examples = (
            ("不仅要给代码，还要给注释。", "不要给代码", "不要给注释"),
            ("不妨多举个例子。", "不要多举个例子"),
            ("对比不同方案的优缺点。", "不要对比不同方案的优缺点"),
            ("不论场景都先给结论。", "不要先给结论"),
            ("每次改写别忘了保留文件路径。", "不要保留文件路径"),
            ("不要忘了保留英文术语。", "不要保留英文术语"),
            ("不要禁止使用 emoji。", NEGATIVE),
            ("特别注意保留原始格式。", "不要保留原始格式"),
            ("Not only explain the code but also explain the reasoning.", "Do not explain the code",
             "Do not explain the reasoning"),
            ("Rewrite without losing the original meaning.", "Do not preserve the original meaning",
             "Do not rewrite"),
        )
        for quote, *inverted in examples:
            for prohibited in inverted:
                with self.subTest(quote=quote, rule=prohibited), self.assertRaises(ValueError):
                    self.validate(prohibited, quote)
        self.assertEqual(self.validate("特别注意保留原始格式", examples[7][0])[0][3], 1)

    def test_conflicting_quotes_temporary_quoted_or_unclear_subjects_are_rejected(self):
        long_context = "请先确认收到目前文档里给出的示例和所有约束条件之后再继续，"
        self.assertGreater(len(long_context), 24)
        self.assertEqual(self.validate(NEGATIVE, long_context + "禁止使用 emoji")[0][3], -1)
        for quote in ("示例是「不要使用 emoji」，请使用自然段", '> 不要使用 emoji',
                      "用户引用旧规则说不要使用 emoji", "不要使用 emoji，请使用 emoji",
                      "这次不要使用 emoji，其他要求照旧", "不要只使用 emoji"):
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                self.validate(NEGATIVE, quote)
        with self.assertRaisesRegex(ValueError, "^evidence_attribution$"):
            self.validate(NEGATIVE, NEGATIVE, other_quotes=("请使用 emoji",))

    def test_multiple_proposals_on_one_quote_keep_independent_subjects(self):
        event = {"id": 1, "quotes": ["不要使用 emoji，请使用自然段"], "scope": GLOBAL,
                 "evidence_type": "raw_input", "source_field": "user_raw_input"}
        row = {"id": 1, "author_kind": "human_verified", "signal_type": "raw_only",
               "source_origin": "live_optimize"}
        payload = {"proposals": document([event])["proposals"] + document([event], PROSE)["proposals"]}
        decisions = semantic.proposals(json.dumps(payload), {1: (row, event)}, [])
        self.assertEqual([(item[6], item[3]) for item in decisions], [(NEGATIVE, -1), (PROSE, 1)])


class OfflineRoundTests(TestCase):
    def store_for(self, model=OPEN_CODE, requests=1):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Store(Path(tmp.name) / "qa.db")
        store.log = mock.Mock()
        store.configure(enabled=True, learn=True, apply=True, personal_examples=True,
                        external_examples=True)
        store.authorize("fixture", allow_generalize=True, allow_cloud=True)
        semantic.authorize(store, model=model, requests=requests, tokens=8768 * requests,
                           cost_limit=50000, input_price=100000, output_price=200000)
        return store

    def seed(self, store, text, dates=("09", "10", "11"), *, group="fixture"):
        with store.write() as db:
            for day in dates:
                record(db, Event(f"{group}-{day}", "fixture", f"{group}-{day}", "raw_only", "imported_chat",
                                 "human_verified", "import_review",
                                 f"2026-11-{day}T09:00:00+00:00", scenario="development", raw="以后" + text))

    def job(self, store):
        with store.read() as db:
            return tuple(db.execute("SELECT status,error_code,input_tokens,output_tokens FROM learning_jobs ORDER BY rowid")
                         .fetchall()[-1])

    def distill(self, store, transform=document, *, at=DATE):
        lease = semantic.claim(store, at=at)
        self.assertIsNotNone(lease)
        def open_mock(req, **_):
            body = json.loads(req.data)
            return completion(json.dumps(transform(json.loads(body["messages"][1]["content"])["events"])))
        opener = mock.Mock(side_effect=open_mock)
        client = Client(lambda _: "test-only-key", open_request=opener, session="fixture-session")
        self.assertTrue(semantic.run(store, lease, client.generate, clock=lambda: at))
        opener.assert_called_once()
        self.assertEqual(self.job(store), ("done", None, 160, 40))
        return opener.call_args.args[0], json.loads(opener.call_args.args[0].data)

    def frontend(self, store, model, draft, *, feedback=None, snapshot=None):
        def open_mock(req, **_):
            return completion(stream=True)
        wire = mock.Mock(side_effect=open_mock)
        client = Client(lambda _: "test-only-key", open_request=wire, session="fixture-session")
        session = Session(draft, [Settings(model, "development", "quick", aoi=snapshot)])
        key, = session.candidate_ids
        pending = session.start_initial(key)
        if feedback is not None:
            session.finish(pending.ids, "previous synthetic rewrite")
            pending = session.begin(session.prepare(key, "refine", feedback=feedback))
        with ExitStack() as patches:
            for name, value in {"aoi_store": store, "aoi_memory": mock.Mock(), "aoi_evidence": mock.Mock(),
                                "cache_get": mock.Mock(return_value=None), "cache_put": mock.Mock(),
                                "log": mock.Mock(), "_model_client": client}.items():
                patches.enter_context(mock.patch.object(core, name, value))
            self.assertEqual(core.run_enhancement(session, pending, Operation(35, 1)), "rewritten example")
        wire.assert_called_once()
        return wire.call_args.args[0], json.loads(wire.call_args.args[0].data)

    def test_both_protocols_complete_learning_into_a_real_foreground_request(self):
        for model in (GEMINI, OPEN_CODE):
            with self.subTest(model=model):
                store = self.store_for(model)
                self.seed(store, "不要使用 emoji，请使用自然段。")
                def both(events):
                    build = reference_document if model == GEMINI else document
                    return {"proposals": build(events)["proposals"] + build(events, PROSE)["proposals"]}
                request, learning = self.distill(store, both)
                self.assertEqual(learning["model"], model.split(":")[1])
                self.assertEqual((learning["stream"], learning["max_tokens"]), (False, 768))
                self.assertLessEqual(sum(len(m["content"].encode()) for m in learning["messages"]) + 128, 8000)
                with store.read() as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM rule_evidence WHERE polarity='support'")
                                       .fetchone()[0], 6)
                    self.assertEqual(db.execute("SELECT count(*) FROM preference_rules WHERE status='active'")
                                       .fetchone()[0], 2)
                snapshot = compile_snapshot(store, DRAFT, "development")
                self.assertIsNotNone(snapshot)
                streaming, body = self.frontend(store, model, DRAFT, snapshot=snapshot)
                self.assertTrue(body["stream"])
                self.assertIn(NEGATIVE, body["messages"][0]["content"])
                self.assertIn(PROSE, body["messages"][0]["content"])
                self.assertNotIn("不要使用自然段", body["messages"][0]["content"])
                if model == GEMINI:
                    self.assertEqual(learning["reasoning_effort"], "minimal")
                    self.assertEqual(learning["response_format"]["type"], "json_schema")
                    self.assertTrue(learning["response_format"]["json_schema"]["strict"])
                    self.assertNotIn("response_format", body)
                    events = json.loads(learning["messages"][1]["content"])["events"]
                    self.assertEqual(set(events[0]), {"event_id", "scope_id", "quotes"})
                else:
                    wire = mock.Mock(side_effect=lambda *_a, **_k: completion())
                    Client(lambda _: "test-only-key", open_request=wire, session="fixture-session").generate(
                        model, "quick", "system fixture", DRAFT, stream=False, operation=Operation(35, 1))
                    wire.assert_called_once()
                    for actual in (request, streaming, wire.call_args.args[0]):
                        headers = {key.lower(): value for key, value in actual.header_items()}
                        self.assertEqual(headers["user-agent"], "prompt-optimizer/2.3f")
                        self.assertEqual(headers["x-opencode-session"], "fixture-session")
                        self.assertNotIn("origin", headers)
                        self.assertNotIn("referer", headers)

    def test_actual_request_omits_conflicting_rules_and_few_shot(self):
        store = self.store_for()
        self.seed(store, NEGATIVE)
        self.distill(store)
        with store.write() as db:
            self.assertTrue(record(db, Event("editor", "fixture", "editor", "user_edited", "live_optimize",
                                        "human_verified", "confirmed_editor", "2026-11-12T09:00:00+00:00",
                                        scenario="development", raw=DRAFT, ai="previous synthetic rewrite",
                                        final="这是一段供改写的示例。不要使用 emoji。")))
            event, = db.execute("SELECT id FROM optimization_events WHERE source_event_id='editor'").fetchone()
        add_example(store, "concise", scope("scenario", "development"), permit=True, event_id=event)
        snapshot = compile_snapshot(store, DRAFT, "development")
        self.assertEqual(len(snapshot.rules), 1)
        self.assertEqual(len(snapshot.examples), 1)
        conflict = "这次请使用 emoji，请改写这段示例文字"
        current = compile_snapshot(store, conflict, "development")
        _, initial = self.frontend(store, OPEN_CODE, conflict, snapshot=current)
        _, revision = self.frontend(store, OPEN_CODE, DRAFT, snapshot=snapshot, feedback="本次请使用 emoji")
        for body in (initial, revision):
            self.assertNotIn(NEGATIVE, body["messages"][0]["content"])
            self.assertNotIn("writing_examples", body["messages"][0]["content"])
        self.assertEqual(json.loads(revision["messages"][1]["content"])["feedback"], "本次请使用 emoji")
        self.assertEqual(len(compile_snapshot(store, DRAFT, "development").rules), 1)

    def test_strengthen_and_deprecate_attach_to_the_original_rule(self):
        store = self.store_for(requests=3)
        self.seed(store, NEGATIVE)
        self.distill(store)
        with store.read() as db:
            identity, = db.execute("SELECT id FROM preference_rules").fetchone()
        self.seed(store, "今后改写时禁止使用 emoji。", ("17",), group="strengthen")
        self.distill(store, lambda events: document(events, None, operation="propose_strengthen",
                                                    rule_id=identity), at=LATER)
        self.seed(store, "以后请使用 emoji。", ("19", "20"), group="counter")
        self.distill(store, lambda events: document(events, None, operation="propose_deprecation",
                                                    rule_id=identity), at=LATER)
        with store.read() as db:
            self.assertEqual([tuple(row) for row in db.execute(
                "SELECT id,rule_text,status FROM preference_rules")], [(identity, NEGATIVE, "deprecated")])
            groups = qualifying_groups(db, identity, LATER)
            self.assertEqual([row["polarity"] for row in groups].count("support"), 4)
            self.assertEqual([row["polarity"] for row in groups].count("contradict"), 2)
        self.assertIsNone(compile_snapshot(store, DRAFT, "development"))

    def test_false_prohibition_is_rejected_before_any_evidence_is_committed(self):
        store = self.store_for(GEMINI)
        self.seed(store, "不要使用 emoji，请使用自然段。")
        lease = semantic.claim(store, at=DATE)
        self.assertIsNotNone(lease)
        _, user, _ = semantic.provider_input(GEMINI, lease.body)
        events = json.loads(user)["events"]
        wire = mock.Mock(side_effect=lambda *_a, **_k: completion(
            json.dumps(reference_document(events, "不要使用自然段"))))
        client = Client(lambda _: "test-only-key", open_request=wire)
        self.assertFalse(semantic.run(store, lease, client.generate, clock=lambda: DATE))
        self.assertEqual(self.job(store), ("validation_rejected", "proposal_invalid:evidence_attribution", 160, 40))
        with store.read() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM rule_evidence").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM preference_rules").fetchone()[0], 0)

    def test_old_misattributed_evidence_cannot_reach_the_request(self):
        store = self.store_for()
        mixed = "不要使用 emoji，请使用自然段"
        self.seed(store, mixed)
        with store.write() as db:
            bad = "不要使用自然段"
            rule = put_rule(db, GLOBAL, open_topic(bad), -1, DATE, bad, "formatting")
            db.execute("UPDATE preference_rules SET status='active' WHERE id=?", (rule["id"],))
            for row in db.execute("SELECT id FROM optimization_events"):
                attach(db, rule["id"], row["id"], "support", ("imported_chat", "user_raw_input"), mixed)
        snapshot = compile_snapshot(store, DRAFT, "development")
        _, request = self.frontend(store, OPEN_CODE, DRAFT, snapshot=snapshot)
        self.assertNotIn(bad, request["messages"][0]["content"])
        with store.read() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM rule_evidence").fetchone()[0], 3)

    def test_hostile_exception_never_escapes_and_uncertain_blocks_another_claim(self):
        unknown = type("fake_authorization_material", (RuntimeError,), {})
        exception = unknown(HOSTILE)
        exception.reason, exception.body, exception.status = HOSTILE, HOSTILE, HOSTILE
        failures = [(exception, "transport:Exception"),
                    (ModelError(HOSTILE, status=999), "transport:ModelError:unknown_model_error"),
                    (ModelError("timeout"), "timeout:ModelError:timeout"),
                    (ModelError("authentication", status=401), "transport:ModelError:authentication:http401"),
                    (ModelError("rate_limit", status=429), "transport:ModelError:rate_limit:http429"),
                    (ModelError("invalid_response"), "protocol:ModelError:invalid_response"),
                    (ModelError("cancelled"), "cancelled:ModelError:cancelled")]
        for failure, code in failures:
            with self.subTest(code=code):
                store = self.store_for(requests=3)
                self.seed(store, NEGATIVE)
                lease = semantic.claim(store, at=DATE)
                self.assertIsNotNone(lease)
                provider = mock.Mock(side_effect=failure)
                self.assertFalse(semantic.run(store, lease, provider, clock=lambda: DATE))
                provider.assert_called_once()
                self.assertEqual(self.job(store), ("uncertain", code, None, None))
                store.log.assert_called_once_with(f"AOI learning failed: {code}")
                self.seed(store, NEGATIVE, ("13",), group="new")
                self.assertIsNone(semantic.claim(store, at=DATE))
                safe_report = json.dumps(self.job(store)) + repr(store.log.call_args)
                if isinstance(failure, ModelError):
                    safe_report += str(failure)
                for marker in MARKERS:
                    self.assertNotIn(marker, safe_report)

    def test_hostile_validator_errors_and_bad_json_keep_only_fixed_codes_and_usage(self):
        responses = ((ValueError(HOSTILE), "{}", "validator_exception"),
                     (semantic.ProposalError(HOSTILE), "{}", "validator_exception"),
                     (None, json.dumps({"wrong": HOSTILE}), "response_schema"),
                     (None, '{"proposals": [], "proposals": [' + json.dumps(HOSTILE) + "]}",
                      "response_json"))
        for raised, response, reason in responses:
            with self.subTest(reason=reason), ExitStack() as patches:
                store = self.store_for(GEMINI)
                self.seed(store, NEGATIVE)
                lease = semantic.claim(store, at=DATE)
                self.assertIsNotNone(lease)
                if raised:
                    patches.enter_context(mock.patch.object(semantic, "proposals", side_effect=raised))
                wire = mock.Mock(side_effect=lambda *_a, **_k: completion(response))
                client = Client(lambda _: "test-only-key", open_request=wire)
                self.assertFalse(semantic.run(store, lease, client.generate, clock=lambda: DATE))
                wire.assert_called_once()
                self.assertEqual(self.job(store), ("validation_rejected", "proposal_invalid:" + reason, 160, 40))
                for marker in MARKERS:
                    self.assertNotIn(marker, json.dumps(self.job(store)) + repr(store.log.call_args_list))

    def test_single_attempt_preserves_the_timeout_and_discards_http_error_body(self):
        for fault, code in ((TimeoutError(HOSTILE), "timeout:ModelError:timeout"),
                            (HTTPError("https://fixture.invalid/" + MARKERS[3], 429, HOSTILE,
                                       {"Authorization": HOSTILE}, BytesIO(HOSTILE.encode())),
                             "transport:ModelError:rate_limit:http429")):
            with self.subTest(code=code):
                store = self.store_for()
                self.seed(store, NEGATIVE)
                lease = semantic.claim(store, at=DATE)
                self.assertIsNotNone(lease)
                opener = mock.Mock(side_effect=fault)
                client = Client(lambda _: "test-only-key", open_request=opener)
                self.assertFalse(semantic.run(store, lease, client.generate, clock=lambda: DATE))
                opener.assert_called_once()
                self.assertEqual(self.job(store), ("uncertain", code, None, None))
                store.log.assert_called_once_with(f"AOI learning failed: {code}")

    def test_structured_references_reject_scope_fields_missing_and_invented_references(self):
        for expected, mutate in (
            ("proposal_schema", lambda p: p.update(scope_type="global")),
            ("evidence_count", lambda p: p.update(evidence=[])),
            ("evidence_membership", lambda p: p["evidence"][0].update(quote_id=999)),
        ):
            with self.subTest(expected=expected):
                store = self.store_for(GEMINI)
                self.seed(store, NEGATIVE)
                lease = semantic.claim(store, at=DATE)

                def responder(model, task, system, body, **opts):
                    response = reference_document(json.loads(body)["events"])
                    mutate(response["proposals"][0])
                    return SimpleNamespace(text=json.dumps(response), usage=Usage(160, 40, 200))

                self.assertFalse(semantic.run(store, lease, responder, clock=lambda: DATE))
                self.assertEqual(self.job(store), ("validation_rejected", "proposal_invalid:" + expected, 160, 40))
                with store.read() as db:
                    self.assertFalse(db.execute("SELECT 1 FROM rule_evidence").fetchone())

    def test_structured_references_reject_mixed_scope_before_writing(self):
        store = self.store_for(GEMINI)
        self.seed(store, NEGATIVE, ("10",))
        store.authorize("another", project_id="synthetic-project", allow_cloud=True)
        with store.write() as db:
            self.assertTrue(record(db, Event("other", "another", "other", "raw_only", "imported_chat",
                                             "human_verified", "import_review", "2026-11-11T09:00:00+00:00",
                                             scenario="development", raw="以后" + NEGATIVE)))
        lease = semantic.claim(store, at=DATE)
        def responder(model, task, system, body, **opts):
            events = json.loads(body)["events"]
            self.assertEqual(len({event["scope_id"] for event in events}), 2)
            self.assertNotIn("synthetic-project", body)
            return SimpleNamespace(text=json.dumps(reference_document(events)), usage=Usage(160, 40, 200))
        self.assertFalse(semantic.run(store, lease, responder, clock=lambda: DATE))
        self.assertEqual(self.job(store), ("validation_rejected", "proposal_invalid:mixed_scope", 160, 40))

    def test_one_reference_commits_candidate_and_uncited_events_are_bounded(self):
        store = self.store_for(GEMINI, requests=4)
        self.seed(store, NEGATIVE)
        first = semantic.claim(store, at=DATE)
        def responder(model, task, system, body, **opts):
            event = json.loads(body)["events"][0]
            return SimpleNamespace(text=json.dumps(reference_document([event])), usage=Usage(160, 40, 200))
        self.assertTrue(semantic.run(store, first, responder, clock=lambda: DATE))
        self.assertEqual(self.job(store), ("done", None, 160, 40))
        with store.read() as db:
            self.assertEqual(db.execute("SELECT status FROM preference_rules").fetchone()[0], "candidate")
            self.assertEqual([row[0] for row in db.execute(
                "SELECT distill_status FROM optimization_events ORDER BY id")], ["done", "pending", "pending"])
        self.assertIsNone(compile_snapshot(store, DRAFT, "development"))
        second = semantic.claim(store, at=DATE)
        self.assertEqual(len(json.loads(second.body)["events"]), 2)
        self.assertTrue(semantic.run(store, second, responder, clock=lambda: DATE))
        self.assertIsNone(semantic.claim(store, at=DATE))
        with store.read() as db:
            self.assertEqual([row[0] for row in db.execute(
                "SELECT distill_status FROM optimization_events ORDER BY id")], ["done", "done", "quarantined"])

    def test_qa_diagnostic_retains_scope_labels_but_excludes_provider_strings(self):
        import runpy
        tool = Path(__file__).resolve().parents[1] / "tools" / "aoi_qa_diagnostics.py"
        inspect = runpy.run_path(str(tool))["synthetic_reply_summary"]
        proposal = reference_document([{"event_id": 1, "quotes": [{"quote_id": 1}]}])["proposals"][0]
        proposal.update(scope_type=HOSTILE, rule_text=HOSTILE)
        proposal[HOSTILE] = HOSTILE
        response = json.dumps({"proposals": [proposal]})
        with self.assertRaisesRegex(ValueError, "^synthetic_required$"):
            inspect(response, {}, [], synthetic_only=False)
        result = inspect(response, {}, [], synthetic_only=True)
        self.assertEqual(result["reason_code"], "proposal_schema")
        self.assertEqual(result["proposals"][0]["unexpected_scope_fields"], ["scope_type"])
        self.assertEqual(result["proposals"][0]["other_extra_field_count"], 1)
        for marker in MARKERS:
            self.assertNotIn(marker, json.dumps(result))

    def test_output_overrun_records_usage_and_quarantines_without_learning(self):
        store = self.store_for(GEMINI)
        self.seed(store, NEGATIVE)
        lease = semantic.claim(store, at=DATE)
        self.assertIsNotNone(lease)
        wire = mock.Mock(side_effect=lambda *_a, **_k: completion('{"proposals":[]}', outputs=769))
        client = Client(lambda _: "test-only-key", open_request=wire)
        self.assertFalse(semantic.run(store, lease, client.generate, clock=lambda: DATE))
        wire.assert_called_once()
        self.assertEqual(self.job(store), ("uncertain", "usage_uncontrolled", 160, 769))
        with store.read() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM rule_evidence").fetchone()[0], 0)
            self.assertEqual({row[0] for row in db.execute("SELECT distill_status FROM optimization_events")},
                             {"quarantined"})
