import io
import json
import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from ui_fixture import UIFixture
from enhancement import RequestId, split_depth
from model_client import ADAPTERS, MODELS, Client, Model, ModelError, NoRedirect, Operation, Usage
from provider_credentials import Credentials, WindowsCredentials


LUNA = "opencode:gpt-6-luna"
GEMINI = "gemini:gemini-3.1-flash-lite"
DRAFT = "  Fix app.py. Add no dependencies and output a patch only.  "


def sse(*entries):
    return io.BytesIO("".join(f"data: {json.dumps(entry) if entry != '[DONE]' else entry}\n\n"
                              for entry in entries).encode())


def compatible_stream(text="Complete rewrite", finish="stop", *, terminal=True, usage=None):
    records = [{"choices": [{"delta": {"content": text}, "finish_reason": finish}]}]
    if usage is not None:
        records.append({"choices": [], "usage": usage})
    if terminal:
        records.append("[DONE]")
    return sse(*records)


class ProviderTests(TestCase):
    def setUp(self):
        self.wire = Mock()
        self.secret = Mock(side_effect=lambda provider: f"fixture-{provider}")
        self.client = Client(self.secret, open_request=self.wire)

    def test_chat_provider_requests_and_usage(self):
        for provider, model_name in (
            ("opencode", "gpt-6-luna"), ("gemini", "gemini-3.1-flash-lite"),
            ("openai", "fixture-mini"), ("deepseek", "fixture-flash"),
        ):
            model = Model(provider, model_name, f"api-{model_name}", (10000,) * 3, (2500, 3200, 2500), "none")
            with self.subTest(provider=provider), patch.dict(MODELS, {model.identity: model}):
                self.wire.return_value = compatible_stream(
                    usage={"prompt_tokens": 19, "completion_tokens": 6, "total_tokens": 25})
                emit = Mock()
                result = self.client.generate(model.identity, "quick", "instructions", "draft", on_delta=emit)
                req = self.wire.call_args.args[0]
                payload = json.loads(req.data)
                self.assertEqual(req.full_url, ADAPTERS[provider].endpoint)
                self.assertEqual(req.get_header("Authorization"), f"Bearer fixture-{provider}")
                self.assertEqual(payload["model"], f"api-{model_name}")
                self.assertEqual(payload["messages"][1]["content"], "draft")
                self.assertEqual(payload["max_completion_tokens" if provider == "openai" else "max_tokens"], 2500)
                self.assertEqual(payload.get("reasoning_effort"), "none" if provider == "gemini" else None)
                self.assertEqual(result.usage, Usage(19, 6, 25))
                self.assertIsNotNone(result.first_token_sec)
                emit.assert_called_once_with(result.text)

    def test_anthropic_messages_stream_and_usage(self):
        model = Model("anthropic", "fixture-haiku", "fixture-api-haiku", (10000,) * 3, (1000, 2000, 500))
        self.wire.return_value = sse(
            {"type": "message_start", "message": {"usage": {"input_tokens": 18, "output_tokens": 1}}},
            {"type": "content_block_start", "content_block": {"type": "text", "text": "Keep "}},
            {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "ignored"}},
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "the constraints."}},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 9}},
            {"type": "message_stop"},
        )
        with patch.dict(MODELS, {model.identity: model}):
            result = self.client.generate(model.identity, "more_complete", "instructions", "context")
        req = self.wire.call_args.args[0]
        body = json.loads(req.data)
        self.assertEqual(req.get_header("X-api-key"), "fixture-anthropic")
        self.assertEqual(req.get_header("Anthropic-version"), "2023-06-01")
        self.assertEqual(body["system"], "instructions")
        self.assertEqual(body["max_tokens"], 2000)
        self.assertEqual(result.text, "Keep the constraints.")
        self.assertEqual(result.usage, Usage(18, 9))

    def test_all_adapter_http_errors_and_timeout(self):
        for provider in ADAPTERS:
            model = Model(provider, "offline-error", "offline-error", (10000,) * 3, (1000, 2000, 500))
            with patch.dict(MODELS, {model.identity: model}):
                for status, code in ((401, "authentication"), (404, "not_found"), (429, "rate_limit")):
                    with self.subTest(provider=provider, status=status):
                        self.wire.reset_mock()
                        self.wire.side_effect = HTTPError(ADAPTERS[provider].endpoint, status, "", {}, None)
                        with self.assertRaisesRegex(ModelError, code):
                            self.client.generate(model.identity, "quick", "instructions", "draft")
                        self.wire.assert_called_once()
                self.wire.reset_mock()
                self.wire.side_effect = TimeoutError("synthetic timeout")
                with self.assertRaisesRegex(ModelError, "timeout"):
                    self.client.generate(model.identity, "quick", "instructions", "draft")
                self.assertEqual(self.wire.call_count, 2)

    def test_admission_and_budgets_precede_credentials_and_network(self):
        for value in ("gpt-6-luna", "opencode:Sol", "opencode:Astra", "anthropic:claude-opus",
                      "openai:gpt-6-luna", "deepseek:deepseek-chat", "gemini:unknown"):
            for task in ("quick", "predict", "refine", "more_complete", "regenerate", "switch_model"):
                with self.subTest(value=value, task=task), self.assertRaisesRegex(ModelError, "model_not_admitted"):
                    self.client.generate(value, task, "instructions", "draft")
        for task, draft, options, error in (
            ("benchmark", "x", {}, "model_not_admitted"),
            ("quick", "甲" * 20000, {}, "input_budget"),
            ("quick", "x", {"output_limit": 901}, "output_budget"),
            ("quick", "x", {"cancelled": lambda: True}, "cancelled"),
        ):
            with self.assertRaisesRegex(ModelError, error):
                self.client.generate(LUNA, task, "instructions", draft, **options)
        self.secret.assert_not_called()
        self.wire.assert_not_called()
        self.assertIsNone(NoRedirect().redirect_request(None, None, 307, "", {}, "https://example.invalid"))

    def test_bounded_same_provider_retry_and_incomplete_result(self):
        self.wire.side_effect = [TimeoutError(), compatible_stream()]
        op = Operation(max_attempts=2)
        result = self.client.generate(GEMINI, "quick", "instructions", "draft", operation=op)
        self.assertEqual((op.logical_requests, op.attempts, result.attempts), (1, 2, 2))
        self.assertEqual(result.usage, Usage())
        for call in self.wire.call_args_list:
            req = call.args[0]
            self.assertEqual(req.full_url, ADAPTERS["gemini"].endpoint)
            self.assertEqual(json.loads(req.data)["max_tokens"], 2500)
        with self.assertRaisesRegex(ModelError, "attempt_budget"):
            self.client.generate(GEMINI, "quick", "instructions", "draft", operation=op)
        for stream, error in ((compatible_stream(finish="length"), "truncated"),
                              (compatible_stream(terminal=False), "incomplete_stream"),
                              (compatible_stream(text="  "), "empty_response")):
            self.wire.side_effect = [stream]
            with self.assertRaisesRegex(ModelError, error):
                self.client.generate(GEMINI, "quick", "instructions", "draft")

    def test_connection_is_get_only_and_uses_explicit_pending_value(self):
        self.assertEqual(self.client.connection("opencode"), "not_run")
        self.wire.assert_not_called()
        self.secret.assert_not_called()
        for provider in ("gemini", "openai", "anthropic", "deepseek"):
            self.wire.return_value = io.BytesIO(b'{"data": []}')
            self.assertEqual(self.client.connection(provider, pending="fixture-pending"), "ok")
            req = self.wire.call_args.args[0]
            self.assertEqual(req.full_url, ADAPTERS[provider].models_endpoint)
            self.assertEqual(req.get_method(), "GET")
            self.assertNotIn("fixture-pending", req.full_url)
            self.assertIn("fixture-pending", str(dict(req.header_items())))
        self.secret.assert_not_called()


class CredentialTests(TestCase):
    def setUp(self):
        self.store = {}
        self.state = {}
        self.settings = {"api_key": "fixture-config-fallback"}
        self.secure = Mock()
        self.secure.read.side_effect = self.store.get
        self.secure.write.side_effect = self.store.__setitem__

        def save_state(provider, value):
            self.state[provider] = value
            return True

        self.credentials = Credentials(self.secure, lambda: self.settings, legacy_state=self.state.get,
                                       save_state=save_state)

    def test_credentials_are_provider_scoped_and_replacement_failure_preserves_old(self):
        for provider in ADAPTERS:
            self.assertTrue(self.credentials.save(provider, "fixture-" + provider))
        self.assertEqual(self.credentials.get("gemini"), "fixture-gemini")
        self.secure.write.side_effect = ModelError("secure_storage_write_failed")
        with self.assertRaisesRegex(ModelError, "secure_storage_write_failed"):
            self.credentials.save("gemini", "fixture-new-value")
        self.assertEqual(self.credentials.get("gemini"), "fixture-gemini")
        self.assertEqual(self.settings, {"api_key": "fixture-config-fallback"})

    def test_legacy_precedence_and_deletion_tombstone_survives_config_failure(self):
        with TemporaryDirectory() as directory:
            location = Path(directory)
            go, gemini = location / ".gokey", location / ".gemini_key"
            go.write_text("fixture-go-file")
            gemini.write_text("fixture-gemini-file")
            self.credentials.legacy_paths = {"opencode": go, "gemini": gemini}
            with patch.dict(os.environ, {"PROMPT_OPT_API_KEY": "fixture-env"}, clear=True):
                self.assertEqual(self.credentials.get("opencode"), "fixture-env")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(self.credentials.get("opencode"), "fixture-config-fallback")
                self.assertEqual(self.credentials.get("gemini"), "fixture-gemini-file")
                self.credentials.save("gemini", "fixture-managed")
                self.assertEqual(self.credentials.get("gemini"), "fixture-managed")
                save = self.credentials.save_state
                self.credentials.save_state = lambda *_: False
                self.assertFalse(self.credentials.delete("gemini"))
                self.assertEqual(self.credentials.get("gemini"), "")
                self.assertEqual(self.credentials.status("gemini"), "legacy_available_disabled")
                self.credentials.save_state = save
                self.credentials.enable_legacy("gemini")
                self.assertEqual(self.credentials.get("gemini"), "fixture-gemini-file")

    def test_secure_storage_unavailable_supports_legacy_read_and_rejects_write(self):
        with patch("provider_credentials.sys.platform", "linux"), patch.dict(os.environ, {}, clear=True):
            credentials = Credentials(WindowsCredentials("config.json"), lambda: self.settings)
            self.assertEqual(credentials.get("opencode"), "fixture-config-fallback")
            with self.assertRaisesRegex(ModelError, "secure_storage_unavailable"):
                credentials.save("opencode", "fixture-new")


class CoreTests(TestCase):
    def setUp(self):
        self.fixture = UIFixture(mock_legacy_actions=False)
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app
        self.app._model_client.credential = Mock(return_value="fixture-key")
        self.wire = self.app._model_client.open_request
        self.sent = []

        def open_request(req, **options):
            self.sent.append((req.full_url, json.loads(req.data)))
            return compatible_stream("Preserve app.py and return a dependency-free patch.")

        self.wire.side_effect = open_request

    def test_default_one_request_scenario_switch_and_cache_boundaries(self):
        app = self.app
        self.assertEqual(app.active_slots(), 1)
        self.assertIsNone(app.get_scenario())
        ready = Mock()
        self.assertTrue(app.set_scenario("everyday"))
        self.assertEqual(json.loads(Path(app.CONFIG_PATH).read_text())["candidates"], 1)
        self.wire.assert_not_called()
        app.generate_candidates_streaming(DRAFT, ready)
        self.assertEqual(self.wire.call_count, 1)
        self.assertEqual(self.sent[-1][1]["messages"][1]["content"], DRAFT)
        self.assertIn("natural conversational tone", self.sent[-1][1]["messages"][0]["content"])
        app.generate_candidates_streaming(DRAFT, ready)
        ready.assert_called_with(0, "Preserve app.py and return a dependency-free patch.", True)
        self.assertEqual(self.wire.call_count, 1)
        app.set_scenario("work")
        self.assertEqual(self.wire.call_count, 1)
        app.generate_candidates_streaming(DRAFT, ready)
        self.assertEqual(self.wire.call_count, 2)
        first = app.result_cache_key(DRAFT, "", "quick", LUNA, scenario_id="work", prompt_version="previous")
        second = app.result_cache_key(DRAFT, "", "quick", LUNA, scenario_id="work", prompt_version="next")
        self.assertNotEqual(first, second)
        keys = {app.result_cache_key(DRAFT, "", depth, model)
                for depth in ("quick", "deep") for model in (LUNA, "openai:gpt-6-luna")}
        self.assertEqual(len(keys), 4)

    def test_legacy_slots_settings_restart_and_failed_write(self):
        config = {"candidates": 6, "slot_models": ["gpt-6-luna", "gemini-3.1-flash-lite",
                  "unverified", "", "", "glm-5.3-flash"], "slot_verbosity": ["简要", "详细"],
                  "unknown_setting": "keep"}
        fixture = UIFixture(config=config)
        self.addCleanup(fixture.close)
        app = fixture.app
        self.assertEqual(app.active_slots(), 6)
        self.assertEqual(app.slot_models()[1:3], [GEMINI, "unverified"])
        self.assertEqual([app.slot_verbosity(i) for i in range(2)], ["简要", "详细"])
        self.assertTrue(app.set_scenario("writing"))
        path = Path(app.CONFIG_PATH)
        saved = json.loads(path.read_text())
        self.assertEqual(saved["slot_models"][0], LUNA)
        self.assertEqual(saved["unknown_setting"], "keep")
        self.assertEqual(saved["scenario"], "writing")
        with patch.object(app.os, "replace", side_effect=OSError):
            self.assertFalse(app.set_scenario("work"))
        self.assertEqual(app.get_scenario(), "writing")
        self.assertEqual(json.loads(path.read_text()), saved)
        reopened = UIFixture(config=saved)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.app.active_slots(), 6)
        self.assertEqual(reopened.app.get_scenario(), "writing")

    def test_explicit_depth_is_distinct_from_task_wording(self):
        for text in ("详细解释 PID。", "Give a detailed explanation of recursion.",
                     '"Do a full rewrite of this prompt: sample."',
                     "Example: Do a full rewrite of this prompt: sample.",
                     "请引用“请对这段提示词做完整改写：样例”。"):
            with self.subTest(text=text):
                self.assertEqual(split_depth(text), ("quick", text))
        for text, expected in (
            ("请对这段提示词做完整改写，梳理边界：检查设置页的错字，只报位置和建议。", "检查设置页的错字，只报位置和建议。"),
            ("Do a full rewrite of this prompt: list the duplicate entries only.", "list the duplicate entries only."),
        ):
            self.assertEqual(split_depth(text), ("deep", expected))
            self.app.generate_candidates_streaming(text, Mock())
            self.assertEqual(self.sent[-1][1]["messages"][1]["content"], expected)
            self.assertIn("Organize the existing context", self.sent[-1][1]["messages"][0]["content"])

    def test_version_selection_context_and_iterating_only_one_of_six_cards(self):
        app = self.app
        app.CANDIDATES = 6
        session = app.new_enhancement_session(DRAFT)
        ids = session.candidate_ids
        candidate = ids[2]
        for i, candidate_id in enumerate(ids):
            pending = session.start_initial(candidate_id)
            session.finish(pending.ids, f"Original result {i}")
        v1 = session.selected(candidate)
        v2 = session.edit(candidate, "Manual selection")
        self.wire.assert_not_called()
        with patch.object(app, "cache_get") as read_cache, patch.object(app, "cache_put") as write_cache:
            pending = session.begin(session.prepare(candidate, "refine", feedback="Use plain English."))
            self.assertEqual(pending.previous, "Manual selection")
            session.select(candidate, v1.id)
            app.run_enhancement(session, pending, Operation(max_attempts=2))
            self.assertEqual(session.selected(candidate), v1)
            self.assertEqual(len(session.versions(candidate)), 3)
            self.assertEqual(session.versions(candidate)[1], v2)
            body = json.loads(self.sent[-1][1]["messages"][1]["content"])
            self.assertEqual(body, {"original_draft": DRAFT, "selected_version": "Manual selection",
                                    "feedback": "Use plain English."})
            app.set_scenario("work")
            regenerate = session.begin(session.prepare(candidate, "regenerate", scenario_override=app.get_scenario()))
            app.run_enhancement(session, regenerate, Operation(max_attempts=2))
            self.assertEqual(session.selected(candidate).settings.scenario, "work")
            self.assertEqual(self.sent[-1][1]["messages"][1]["content"], DRAFT)
            complete = session.begin(session.prepare(candidate, "more_complete"))
            app.run_enhancement(session, complete, Operation(max_attempts=2))
            self.assertEqual(session.selected(candidate).settings.depth, "deep")
            read_cache.assert_not_called()
            write_cache.assert_not_called()
        self.assertEqual(self.wire.call_count, 3)
        self.assertEqual(sum(len(session.versions(other)) for other in ids if other != candidate), 5)

    def test_cancellation_stale_stream_final_and_cross_provider_confirmation(self):
        app = self.app
        session = app.new_enhancement_session(DRAFT)
        candidate = session.candidate_ids[0]
        first = session.start_initial(candidate)
        bogus = RequestId(first.ids.session_id, candidate, first.ids.version_id, "bogus")
        self.assertIsNone(session.progress(bogus, "ignored"))
        self.assertEqual(session.progress(first.ids, "preview"), "preview")
        self.assertIsNone(session.selected(candidate))
        committed = session.finish(first.ids, "complete text")
        self.assertIsNone(session.finish(first.ids, "duplicate final"))
        iteration = session.prepare(candidate, "refine", model=GEMINI, feedback="Use plain English.")
        self.assertEqual(iteration.content_categories, ("original_draft", "selected_version", "feedback"))
        self.assertTrue(iteration.requires_confirmation)
        with self.assertRaisesRegex(ModelError, "provider_confirmation_required"):
            session.begin(iteration)
        self.wire.assert_not_called()
        pending = session.begin(iteration, confirm_provider="gemini")
        superseding = session.begin(iteration, confirm_provider="gemini")
        self.assertIsNone(session.finish(pending.ids, "stale"))
        self.assertFalse(session.claim(replace(superseding, feedback="changed")))
        session.cancel(superseding.ids)
        self.assertIsNone(app.run_enhancement(session, superseding, Operation()))
        self.wire.assert_not_called()
        confirmed = session.begin(iteration, confirm_provider="gemini")
        self.wire.side_effect = None
        self.wire.return_value = compatible_stream(finish="length")
        self.assertIsNone(app.run_enhancement(session, confirmed, Operation()))
        self.assertEqual(session.selected(candidate), committed)
        self.assertEqual(len(session.versions(candidate)), 1)
        self.assertEqual(session.status(candidate), (False, "", "truncated"))
        self.assertEqual(self.wire.call_args.args[0].full_url, ADAPTERS["gemini"].endpoint)
        session.close()
        newer = app.new_enhancement_session(DRAFT)
        self.assertIsNone(newer.finish(confirmed.ids, "closed"))
        self.assertFalse(session.is_active(confirmed.ids))

    def test_cache_preserves_legacy_entries_and_never_caches_partial_text(self):
        app = self.app
        path = Path(app.CACHE_PATH)
        old = {"version": 1, "entries": {"old": {"text": "legacy", "ts": 4102444800}}}
        path.write_text(json.dumps(old))
        self.wire.side_effect = None
        self.wire.return_value = compatible_stream(terminal=False)
        ready, failed = Mock(), Mock()
        self.assertEqual(app.generate_candidates_streaming(DRAFT, ready, on_failure=failed), [])
        failed.assert_called_once()
        ready.assert_not_called()
        self.assertEqual(json.loads(path.read_text()), old)
        self.assertIsNone(app.cache_get("unknown"))

    def test_all_six_slots_fail_without_extra_request_or_route_fallback(self):
        app = self.app
        app.CANDIDATES = 6
        self.wire.side_effect = TimeoutError("synthetic")
        ready, failed = Mock(), Mock()
        self.assertEqual(app.generate_candidates_streaming(DRAFT, ready, on_failure=failed), [])
        self.assertEqual(failed.call_count, 6)
        ready.assert_not_called()
        self.assertEqual(self.wire.call_count, 12)
        self.assertTrue(all(call.args[0].full_url == ADAPTERS["opencode"].endpoint
                            for call in self.wire.call_args_list))

    def test_predictor_normal_entry_reaches_policy_and_rejects_unknown_route(self):
        app = self.app
        predictor = app.ensure_predictor()
        predictor.open_session()
        app.MODEL = "opencode:astra"
        self.assertEqual(predictor.predict(context="Fictional local context"), "")
        self.wire.assert_not_called()
        app.MODEL = LUNA
        predictor.min_interval = 0
        self.wire.side_effect = None
        self.wire.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"Preview?"},"finish_reason":"stop"}]}')
        self.assertEqual(predictor.predict(context="Fictional local context"), "Preview?")
        payload = json.loads(self.wire.call_args.args[0].data)
        self.assertEqual(payload["max_tokens"], 600)
        self.assertFalse(payload["stream"])

    def test_legacy_implicit_count_and_fixed_pair_survive(self):
        fixture = UIFixture(config={"theme": "dark"})
        self.addCleanup(fixture.close)
        app = fixture.app
        self.assertEqual(app.active_slots(), 3)
        self.assertTrue(app.set_candidate_count(1))
        self.assertEqual(app.active_slots(), 1)
        self.assertTrue(app.set_same_model_mode(True))
        self.assertEqual(app.active_slots(), 2)
        self.assertEqual([app.slot_verbosity(i) for i in range(2)], ["简要", "详细"])
        self.assertEqual(app.slot_model(0), app.slot_model(1))

    def test_previous_compact_choice_keeps_its_configured_count(self):
        fixture = UIFixture(config={"scenario": "writing", "overlay_mode": "compact", "candidates": 3})
        self.addCleanup(fixture.close)
        app = fixture.app
        self.assertTrue(app.set_overlay_mode("adjust"))
        self.assertTrue(app.set_overlay_mode("compact"))
        self.assertEqual(app.active_slots(), 3)

    def test_startup_and_legacy_benchmark_are_local(self):
        self.app._warmup()
        self.app.fetch_models(probe=True)
        self.assertIsNone(self.app.benchmark_many([LUNA]))
        self.wire.assert_not_called()
