"""Offline contract and adapter coverage against the integrated core."""

from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from ui_fixture import ROOT, UIFixture
from ui.contract.py.transport import (CONTRACT_VERSION, ContractError, FakeShell, NDJSONCodec,
                                      encode, notification, validate, validate_view)
from ui.web_runtime import OUTCOME_KINDS, WebRuntime
from undo_replacement import EditorState


class WebContractTests(TestCase):
    def test_generated_types_are_current(self):
        subprocess.run([sys.executable, str(ROOT / "ui/contract/generate.py"), "--check"], check=True)

    def test_directions_utf8_ndjson_and_framing(self):
        message = notification("surface.show", {
            "type": "gate", "id": "gate-1", "anchor": None,
            "view_model": {"app": "Fixture", "draft": "样例\nsecond line"},
        }, "to_shell")
        frame = encode(message, "to_shell")
        self.assertEqual(frame.count(b"\n"), 1)
        codec = NDJSONCodec("to_shell")
        i = frame.index("样".encode()) + 1
        self.assertEqual(codec.feed(frame[:i]), [])
        self.assertEqual(codec.feed(frame[i:] + frame), [message, message])
        codec.finish()
        with self.assertRaises(ContractError):
            validate(message, "from_shell")
        with self.assertRaises(ContractError):
            NDJSONCodec().feed(b'{"jsonrpc":"2.0","jsonrpc":"2.0"}\n')
        with self.assertRaises(ContractError):
            NDJSONCodec().feed(b'{"x":NaN}\n')
        with self.assertRaises(ContractError):
            NDJSONCodec().feed(b'\xff\n')
        unterminated = NDJSONCodec()
        unterminated.feed(frame[:-1])
        with self.assertRaises(ContractError):
            unterminated.finish()

    def test_refuses_versions_unknown_fields_wrong_types_and_undo_on_unverified(self):
        locale = notification("locale.set", {"lang": "zh"}, "to_shell")
        for invalid in (
            {**locale, "contract_version": "2.0.0"},
            {**locale, "contract_version": "1.0"},
            {**locale, "params": {"lang": "zh", "unexpected": "fixture"}},
            {**locale, "params": {"lang": 1}},
            {**locale, "method": "shell.run"},
        ):
            with self.assertRaises(ContractError):
                validate(invalid)
        with self.assertRaises(ContractError):
            validate_view("toast", {"kind": "unconfirmed", "app": "Fixture", "copied": False, "undo_token": "fixture"})
        with self.assertRaises(ContractError):
            validate_view("gate", {"app": "Fixture", "draft": "fixture", "key": "fixture"})
        with self.assertRaises(ContractError):
            notification("intent", {"surface_id": "result", "name": "replace", "args": {"index": True}}, "from_shell")

    def test_rpc_responses_and_shell_event_model(self):
        message = {"jsonrpc": "2.0", "contract_version": CONTRACT_VERSION, "id": "fixture", "result": None}
        self.assertEqual(NDJSONCodec().feed(encode(message)), [message])
        errors = {**message, "error": {"code": -32601, "message": "Unknown method"}}
        errors.pop("result")
        self.assertEqual(NDJSONCodec().feed(encode(errors)), [errors])
        anchor = {"monitor": 2, "field_rect": [-800, 4, -360, 220],
                  "selection_rect": [-750, 8, -550, 30], "mode": "field"}
        notice = notification("surface.show", {"type": "tab", "id": "tab", "anchor": anchor,
                                                "view_model": {"docked": False}}, "to_shell")
        self.assertEqual(NDJSONCodec().feed(encode(notice)), [notice])


class WebRuntimeTests(TestCase):
    DRAFT = "fixture original"
    CHOSEN = "fixture candidate"
    TARGET = (501, 502)
    OTHER = (601, 602)

    def setUp(self):
        fixture = UIFixture(config={"scenario": "development", "language": "en", "candidates": 1,
                                    "history_enabled": False})
        self.addCleanup(fixture.close)
        self.core = fixture.app
        self.core.log = Mock()
        self.core.REOPEN_SECONDS = 600
        self.core.run_enhancement = Mock(side_effect=AssertionError("Unexpected model call"))
        self.shell = FakeShell()
        self.now = 400.0
        self.fallback = Mock()
        self.dots = SimpleNamespace(hide_entries=Mock(), expanded=False, optimize=Mock(return_value=True))
        self.runtime = WebRuntime(self.core, self.shell, submit=lambda fn: fn(), post=lambda fn: fn(),
                                  clock=lambda: self.now, dots=self.dots, fallback=self.fallback)
        self.core._ui_sink = self.runtime.dispatch
        self.addCleanup(setattr, self.core, "_ui_sink", None)
        self.shell.emit("shell.ready", versions={"shell": "fixture", "webview": "fixture"})
        self.core._target_app = Mock(return_value="Fixture")
        self.core._capture_app = Mock(return_value="Fixture")

    def intent(self, surface, name, **args):
        self.shell.emit("intent", surface_id=self.runtime.surface_ids[surface], name=name, args=args)

    def show_picker(self, *, validator=None, complete=True, slots=1, target=TARGET):
        session = self.core.new_enhancement_session(self.DRAFT, single=slots == 1)
        request = object()
        pending = session.start_initial(session.candidate_ids[0])
        if complete:
            session.finish(pending.ids, self.CHOSEN)
        self.runtime.dispatch(("picker", self.DRAFT, (5, 10), request, target, session, "selection", validator))
        return session, pending

    @property
    def anchor(self):
        return {"monitor": 1, "field_rect": [20, 40, 320, 180], "mode": "field"}

    def simulate_replace(self, state, *, initial_ok=True, last_ok=True, selection=None, clipboard_error=False):
        order = []
        called = []
        board = {"text": "fixture before"}
        validator_count = 0
        def validator():
            nonlocal validator_count
            validator_count += 1
            order.append("editor")
            return initial_ok if validator_count == 1 else last_ok

        def read_selection(_target):
            order.append("selection")
            return self.DRAFT if selection is None else selection

        identity = (501, 502, 9, (0, 1), 3, 1001, "Edit")
        before = EditorState(identity, self.DRAFT, (0, len(self.DRAFT)))
        after = EditorState(identity, self.CHOSEN, (len(self.CHOSEN),) * 2)
        reads = 0
        def read_editor(_target):
            nonlocal reads
            reads += 1
            order.append("readback" if reads > 1 else "prepare")
            return before if reads == 1 else {"verified": after, "unchanged": before}.get(state)

        def tap(key):
            called.append(key)
            order.append("paste")

        def pause(seconds):
            self.now += seconds

        self.show_picker(validator=validator)
        with ExitStack() as stack:
            for name, value in {
                "_selection_target": Mock(return_value=self.TARGET),
                "_copy_current_selection": read_selection,
                "set_clipboard_text": lambda text: board.__setitem__("text", text),
                "get_clipboard_text": lambda: "fixture changed" if clipboard_error else board["text"],
                "_undo_editor": SimpleNamespace(read=read_editor),
                "tap_ctrl": tap,
                "record_history": Mock(),
                "_readback_now": lambda: self.now,
                "_readback_pause": pause,
                "aoi_event": Mock(return_value=SimpleNamespace(namespace="fixture", source_id="fixture")),
                "aoi_post": Mock(side_effect=lambda *_args, **_kwargs: order.append("dismiss")),
            }.items():
                stack.enter_context(patch.object(self.core, name, value))
            stack.enter_context(patch.object(self.core.aoi_evidence, "active", True))
            finalize = stack.enter_context(patch.object(self.core.aoi_evidence, "finalize"))
            stack.enter_context(patch.object(self.core.threading, "Timer"))
            self.intent("result", "replace")
            toast = self.runtime.models["toast"]
            return SimpleNamespace(order=order, presses=called, toast=toast,
                                   aoi=finalize.call_args.args[2], history=self.core.record_history)

    def test_real_replace_order_readback_history_and_aoi(self):
        for readback, mapped, evidence, history in (
            ("verified", "verified", "verified_paste", "verified"),
            ("unchanged", "notreplaced", "not_replaced", "not_replaced"),
            ("inconclusive", "unconfirmed", "paste_unconfirmed", "unconfirmed"),
        ):
            with self.subTest(readback=readback):
                result = self.simulate_replace(readback)
                self.assertEqual(result.order[:7], ["dismiss", "editor", "selection", "prepare", "editor", "paste", "readback"])
                self.assertEqual(result.presses, [self.core.VK_V])
                self.assertEqual(result.toast["kind"], mapped)
                self.assertEqual("undo_token" in result.toast, readback == "verified")
                self.assertEqual(result.aoi, evidence)
                self.assertEqual(result.history.call_args.kwargs["outcome"], history)
                self.assertIsNone(self.runtime.kept[1].validate_editor)

    def test_pre_paste_failures_press_zero_times_and_use_approved_mapping(self):
        for inputs, kind, evidence in (
            ({"initial_ok": False}, "copyonly", "clipboard_fallback"),
            ({"selection": "fixture stale"}, "copyonly", "clipboard_fallback"),
            ({"last_ok": False}, "copyonly", "clipboard_fallback"),
            ({"clipboard_error": True}, "failed", "error"),
        ):
            with self.subTest(kind=kind):
                result = self.simulate_replace("inconclusive", **inputs)
                self.assertEqual(result.presses, [])
                self.assertEqual(result.toast["kind"], kind)
                self.assertEqual(result.aoi, evidence)
                self.assertNotIn("undo_token", result.toast)
                result.history.assert_not_called()

    def test_all_core_outcomes_pass_copied_unchanged_and_tokens_are_removed(self):
        for kind, mapped in OUTCOME_KINDS.items():
            token = "fixture-token" if kind == "verified" else None
            for copied in (False, True):
                self.runtime.dispatch(("replace_outcome", kind, "Fixture", token, copied))
                model = self.runtime.models["toast"]
                self.assertEqual((model["kind"], model["copied"], model.get("undo_token")), (mapped, copied, token))

    def test_dismiss_reopen_menu_fresh_selection_and_expiration(self):
        validator = Mock(return_value=True)
        self.runtime.show_entry(self.anchor)
        self.intent("tab", "open_capsule")
        session, _ = self.show_picker(validator=validator)
        self.assertNotIn("capsule", self.runtime.surface_ids)
        self.assertIs(self.runtime.picker.validate_editor, validator)
        with patch.object(self.core, "aoi_post", side_effect=lambda *_a, **_k: self.assertIsNone(self.runtime.kept)) as aoi:
            self.intent("result", "dismiss")
            aoi.assert_called_once()
        self.assertIsNone(self.runtime.kept[1].validate_editor)
        self.runtime.show_entry(self.anchor, capsule=True)
        self.intent("capsule", "settings")
        self.assertNotIn("capsule", self.runtime.surface_ids)
        self.intent("menu", "reopen")
        self.assertIs(self.runtime.picker.session, session)
        self.assertFalse(self.runtime.models["result"]["can_replace"])
        self.assertIsNone(self.runtime.picker.target)
        with patch.object(self.core, "_apply_choice") as apply:
            self.intent("result", "replace")
            apply.assert_not_called()
        with patch.object(self.core, "_selection_target", return_value=self.OTHER),                 patch.object(self.core, "_copy_current_selection", return_value=self.DRAFT),                 patch.object(self.core, "get_clipboard_text") as clipboard:
            self.intent("result", "use_selection")
            clipboard.assert_not_called()
        self.assertTrue(self.runtime.models["result"]["can_replace"])
        self.intent("result", "dismiss")
        self.now += 600
        self.runtime.tick()
        self.assertIsNone(self.runtime.kept)
        self.core.run_enhancement.assert_not_called()

    def test_selection_in_another_editor_drops_validator(self):
        self.show_picker(validator=Mock(return_value=True))
        with patch.object(self.core, "_selection_target", return_value=self.OTHER),                 patch.object(self.core, "_copy_current_selection", return_value=self.DRAFT):
            self.intent("result", "use_selection")
        self.assertIsNone(self.runtime.picker.validate_editor)
        self.assertEqual(self.runtime.picker.target, self.OTHER)

    def test_gate_requires_confirmation_and_dot_first_never_reads_clipboard(self):
        self.runtime.show_entry(self.anchor)
        request = object()
        with patch.object(self.core, "optimize_clipboard_text") as optimize,                 patch.object(self.core, "read_gated_selection") as retry:
            self.runtime.dispatch(("picker_gate", self.DRAFT, (5, 7), request, self.TARGET))
            self.assertNotIn("tab", self.runtime.surface_ids)
            optimize.assert_not_called()
            self.intent("gate", "gate_retry")
            retry.assert_called_once()
            self.runtime.dispatch(("picker_gate_failed", request))
            self.assertTrue(self.runtime.models["gate"]["read_failed"])
            self.intent("gate", "gate_send")
            optimize.assert_called_once_with(self.DRAFT, (5, 7), request)
        with patch.object(self.core, "_selection_target", return_value=self.TARGET),                 patch.object(self.core, "_copy_current_selection", return_value=None),                 patch.object(self.core, "get_clipboard_text") as clipboard:
            self.core.process_selection(expected_target=self.TARGET, validate_editor=lambda: True)
            clipboard.assert_not_called()
        self.assertNotIn("gate", self.runtime.surface_ids)

    def test_confirmed_copy_and_expiry_then_failed_copy_without_retry(self):
        self.show_picker()
        with patch.object(self.core, "set_clipboard_text") as write,                 patch.object(self.core, "get_clipboard_text", return_value=self.CHOSEN):
            self.intent("result", "copy")
            write.assert_called_once()
            self.assertTrue(self.runtime.models["result"]["copied"])
        self.now += 1.5
        self.runtime.tick()
        self.assertFalse(self.runtime.models["result"]["copied"])
        with patch.object(self.core, "set_clipboard_text") as write,                 patch.object(self.core, "get_clipboard_text", return_value="fixture mismatch"):
            self.intent("result", "copy")
            write.assert_called_once()
        model = self.runtime.models["result"]
        self.assertFalse(model["copied"])
        self.assertEqual(model["state"], "copyfail")

    def test_streaming_stop_stale_events_and_completed_choice(self):
        session, pending = self.show_picker(complete=False)
        self.assertEqual(self.runtime.models["result"]["state"], "generating")
        self.assertFalse(self.runtime.models["result"]["can_replace"])
        with patch.object(self.core, "_apply_choice") as apply:
            self.intent("result", "replace")
            apply.assert_not_called()
        session.finish(pending.ids, self.CHOSEN)
        self.runtime.dispatch(("session_event", pending.ids, "success"))
        self.assertTrue(self.runtime.models["result"]["can_replace"])
        identifier = self.runtime.surface_ids["result"]
        self.intent("result", "stop")
        self.intent("result", "stop")
        self.assertNotIn("result", self.runtime.surface_ids)
        self.runtime.dispatch(("session_event", pending.ids, "streaming"))
        self.shell.emit("intent", surface_id=identifier, name="replace", args={})
        self.assertNotIn("result", self.runtime.surface_ids)

    def test_provider_status_locale_trigger_and_no_credentials_in_models(self):
        self.runtime.dispatch(("settings",))
        self.shell.emit("intent", surface_id=self.runtime.surface_ids["settings"], name="set_preference",
                        args={"name": "language", "value": "zh"})
        self.assertTrue(any(m["method"] == "locale.set" and m["params"]["lang"] == "zh" for m in self.shell.messages))
        self.intent("settings", "settings", page="providers")
        with patch.object(self.core.credentials, "status", return_value="managed"),                 patch.object(self.core.credentials, "get", side_effect=AssertionError("Credential retrieval")):
            with patch.object(self.core, "test_provider_connection", return_value="ok") as test:
                self.intent("settings", "provider_test", provider="opencode")
                test.assert_called_once_with("opencode")
            model = self.runtime.models["settings"]
        self.assertEqual(model["providers"][0], {"name": "opencode", "status": "connected", "key_stored": True})
        self.shell.emit("intent", surface_id=self.runtime.surface_ids["settings"], name="set_preference",
                        args={"name": "trigger_mode", "value": "shortcut"})
        self.assertEqual(self.core._cfg["trigger_mode"], "shortcut")
        self.runtime.dispatch(("prediction", self.DRAFT))
        self.fallback.assert_called_with(("prediction", self.DRAFT))

    def test_profile_and_style_preferences_use_baseline_stores(self):
        profiles = self.core.prompt_profiles
        profile = profiles.save("Fixture profile", "Fixture description", "Fixture instruction", True)
        self.runtime.dispatch(("settings",))
        self.intent("settings", "settings", page="profiles")
        self.intent("settings", "profile_select", id=profile.id)
        self.intent("settings", "style_remember", text="Fixture style")
        view = self.runtime.models["settings"]
        self.assertTrue(view["profiles"][0]["active"])
        self.assertNotIn("instructions", view["profiles"][0])
        self.assertEqual(len(view["style_entries"]), 1)
        session, _ = self.show_picker()
        settings = session.settings(session.candidate_ids[0])
        self.assertEqual(settings.profile.id, profile.id)
        self.assertIn("Fixture style", settings.style)

    def test_aoi_consent_states_and_failed_digest_are_contained(self):
        self.runtime.dispatch(("settings",))
        data = {"policy": {"cloud_selected": False}, "semantic": {}, "rules": [], "examples": []}
        with patch.object(self.core.aoi_memory, "digest", return_value=data):
            self.intent("settings", "settings", page="memory")
            self.assertEqual(self.runtime.models["memory"]["state"], "empty")
            self.assertFalse(self.runtime.models["memory"]["consented"])
            data["policy"]["cloud_selected"] = True
            data["semantic"] = {"enabled": True}
            self.intent("memory", "memory_view", state="prefs")
            self.assertEqual(self.runtime.models["memory"]["state"], "pending")
            data["semantic"]["recent_status"] = "failed"
            self.intent("memory", "memory_view", state="prefs")
            self.assertEqual(self.runtime.models["memory"]["state"], "failed")
            data["semantic"]["recent_status"] = "done"
            self.intent("memory", "memory_view", state="prefs")
            self.fallback.assert_called_with(("memory",))
        with patch.object(self.core.aoi_memory, "digest", side_effect=OSError):
            self.intent("memory", "memory_view", state="prefs")
            self.fallback.assert_called_with(("toast", self.core.tr("aoi_failed"), "warn"))
        self.core.run_enhancement.assert_not_called()

    def test_intent_guard_and_error_states_are_driven_by_core(self):
        session, pending = self.show_picker(complete=False)
        session.finish(pending.ids, self.CHOSEN)
        self.runtime.dispatch(("session_event", pending.ids, "success"))
        self.intent("result", "review", mode="guard")
        self.assertEqual(self.runtime.models["review"]["mode"], "guard")
        self.intent("review", "back_compact")
        for error, state in (("authentication", "auth"), ("rate_limit", "ratelimit"),
                             ("connection_failed", "offline"), ("timeout", "timeout"),
                             ("provider_http", "provider")):
            session, pending = self.show_picker(complete=False)
            session.fail(pending.ids, error)
            self.runtime.dispatch(("session_event", pending.ids, error))
            self.assertEqual(self.runtime.models["result"]["state"], state)
            self.assertFalse(self.runtime.models["result"]["can_replace"])
        self.core.run_enhancement.assert_not_called()

    def test_provider_key_is_write_only_and_errors_do_not_log_payloads(self):
        self.runtime.dispatch(("settings",))
        self.intent("settings", "settings", page="providers")
        self.core.log.reset_mock()
        with patch.object(self.core.credentials, "save", return_value=True) as save:
            self.intent("settings", "provider_save", provider="opencode", key="fixture-only-value")
            self.assertEqual(save.call_count, 1)
        with patch.object(self.core, "test_provider_connection", side_effect=Exception("fixture-only-value")):
            self.intent("settings", "provider_test", provider="opencode", key="fixture-only-value")
        self.assertFalse(any("fixture-only-value" in str(message) for message in self.shell.messages))
        self.core.log.assert_not_called()

    def test_history_preserves_outcomes_and_excludes_legacy_rows_from_verified(self):
        history = Path(self.core.HISTORY_PATH)
        history.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"outcome": "verified"}, {"outcome": "not_replaced"}, {"outcome": "unconfirmed"}, {}]
        history.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        with patch.object(self.core, "HISTORY_ENABLED", True):
            self.runtime.dispatch(("settings",))
            self.intent("settings", "settings", page="history")
            model = self.runtime.models["settings"]
            self.assertEqual([row["outcome"] for row in model["history"]],
                             ["unconfirmed", "unconfirmed", "not_replaced", "verified"])
            self.intent("settings", "history_filter", outcome="verified")
            self.assertEqual(len(self.runtime.models["settings"]["history"]), 1)

    def test_unconfirmed_toast_copies_retained_result_with_verification(self):
        self.show_picker()
        self.intent("result", "dismiss")
        self.runtime.dispatch(("replace_outcome", "unconfirmed", "Fixture", None, False))
        with patch.object(self.core, "set_clipboard_text") as write, \
                patch.object(self.core, "get_clipboard_text", return_value=self.CHOSEN), \
                patch.object(self.core, "_apply_choice") as paste:
            self.intent("toast", "copy")
            write.assert_called_once()
            paste.assert_not_called()
        self.assertTrue(self.shell.model("toast")["copied"])
        self.assertEqual(self.shell.model("toast")["kind"], "unconfirmed")

    def test_filters_cannot_apply_a_hidden_candidate(self):
        self.show_picker()
        self.intent("result", "set_filter", style="action")
        self.assertFalse(self.shell.model("result")["can_replace"])
        with patch.object(self.core, "_apply_choice") as replace:
            self.intent("result", "replace", index=0)
            replace.assert_not_called()
        self.intent("result", "clear_filters")
        self.assertTrue(self.shell.model("result")["can_replace"])

    def test_disconnected_or_bad_version_disables_replace(self):
        self.show_picker()
        identifier = self.runtime.surface_ids["result"]
        self.runtime.receive({"jsonrpc": "2.0", "contract_version": "2.0.0"})
        self.assertTrue(self.shell.closed)
        with patch.object(self.core, "_apply_choice") as replace:
            self.runtime.receive(notification("intent", {"surface_id": identifier, "name": "replace",
                                                          "args": {}}, "from_shell"))
            replace.assert_not_called()
