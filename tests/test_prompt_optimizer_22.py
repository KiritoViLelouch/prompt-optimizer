"""Local-only coverage for the 2.2 data, intent, and editor safety contracts."""

from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import UIFixture
from enhancement import Session, Settings, rewrite_input
from intent_guard import lint_intent
from prompt_profiles import PreferenceError, ProfileStore
from undo_replacement import EditorState, Replacement, UndoState
from windows_edit import EM_REPLACESEL, EM_SETSEL, WindowsEdit


class ProfilesTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture(config={"scenario": "learning"})
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app

    def test_crud_uses_explicit_selection_and_survives_restart(self):
        store = self.app.prompt_profiles
        first = store.save("Project A", "Local notes", "Use Go", True)
        second = store.save("Project B", "", "Return Markdown", True)
        self.assertIsNone(store.read().active)
        store.select(first.id)
        self.assertEqual(ProfileStore(store.path).read().active, first)
        store.select(second.id)
        edited = store.save("Project B", "", "Return JSON", True, second.id)
        self.assertNotEqual(second.content_hash, edited.content_hash)
        self.assertEqual(store.read().active, edited)
        store.save("Project B", "", "Return JSON", False, second.id)
        self.assertIsNone(store.read().active)
        with self.assertRaises(PreferenceError):
            store.select(second.id)
        store.select(first.id)
        store.delete(first.id)
        self.assertIsNone(store.read().active)
        self.assertEqual(len(store.read().profiles), 1)

    def test_prompt_priority_snapshot_and_cache_identity(self):
        app = self.app
        draft = "Return YAML. Explain the result briefly."
        store = app.prompt_profiles
        profile = store.save("A", "", "Return JSON", True)
        Path(app.STYLE_PROFILE_PATH).write_text("Use short sentences.", encoding="utf-8")

        def settings():
            session = app.new_enhancement_session(draft)
            return session.settings(session.candidate_ids[0])

        off = settings()
        self.assertNotIn("Return JSON", rewrite_input(draft, off)[0])
        store.select(profile.id)
        on = settings()
        system, user = rewrite_input(draft, on)
        self.assertEqual(user, draft)
        self.assertIn("Explicit requirements in the current draft", system)
        self.assertIn("Return JSON", system)
        self.assertIn("Use short sentences.", system)
        self.assertEqual(on.scenario, "learning")
        self.assertLess(system.index("Return JSON"), system.index("Use short sentences."))
        cache = lambda value: app.result_cache_key(draft, "", value.depth, value.model, value.style,
                                                   "initial", value.scenario, value.prompt_version, value.profile)
        store.save("A", "", "Return Markdown", True, profile.id)
        self.assertEqual(len({cache(off), cache(on), cache(settings())}), 3)
        store.select(None)
        self.assertEqual(cache(settings()), cache(off))

    def test_corruption_and_failed_write_preserve_bytes(self):
        store = self.app.prompt_profiles
        store.path.write_text('{"schema_version": 2, "profiles": []}', encoding="utf-8")
        before = store.path.read_bytes()
        with self.assertRaises(PreferenceError):
            store.save("A", "", "instruction", True)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertIsNone(self.app.active_prompt_profile())
        store.path.unlink()
        store.save("A", "", "instruction", True)
        before = store.path.read_bytes()
        with patch("prompt_profiles.os.replace", side_effect=PermissionError):
            with self.assertRaises(PreferenceError):
                store.save("B", "", "other", True)
        self.assertEqual(store.path.read_bytes(), before)

    def test_profile_revocation_cancels_old_requests_before_network_or_cache(self):
        from model_client import Operation
        app = self.app
        profile = app.prompt_profiles.save("A", "", "Confidential instructions", True)
        app.prompt_profiles.select(profile.id)
        session = app.new_enhancement_session("Draft for the fixture.")
        pending = session.start_initial(session.candidate_ids[0])
        app.prompt_profiles.select(None)
        with patch.object(app, "cache_get") as cache, patch.object(app, "_call_model_stream") as model:
            self.assertIsNone(app.run_enhancement(session, pending, Operation(2, 1)))
        model.assert_not_called()
        cache.assert_not_called()
        self.assertEqual(session.status(pending.ids.candidate_id)[2], "preferences_changed")


class IntentGuardTests(unittest.TestCase):
    def test_multilingual_literals_format_artifact_and_reversal(self):
        draft = ("不得修改 config.json。必须返回 JSON 并附上测试报告。"
                 "Use version v2.1.2. Set timeout_ms to 250 ms. Must call renderCanvas and use --dry-run.")
        candidate = ("修改 config.json。Output YAML. Set timeout_ms to 350 ms. Use v2.1.3. "
                     "Call rendercanvas and use --force.")
        evidence = {(issue.kind, issue.expected) for issue in lint_intent(draft, candidate)}
        self.assertTrue({("literal", "v2.1.2"), ("literal", "250 ms"),
                         ("literal", "renderCanvas"), ("literal", "--dry-run"),
                         ("format", "JSON"), ("deliverable", "test report / 测试报告"),
                         ("reversal", "config.json")} <= evidence, evidence)

    def test_aliases_case_exactness_and_uncertainty(self):
        self.assertEqual(lint_intent("必须提供截图和更新日志。不得使用第三方库。",
                                     "Attach screen captures and release notes. Avoid external libraries."), ())
        self.assertEqual(lint_intent("Make it more useful, maybe add something interesting.",
                                     "Provide an approachable answer."), ())
        self.assertEqual(lint_intent("If possible, include an example involving demo.json.",
                                     "Keep the reply brief."), ())
        self.assertTrue(lint_intent("Export CSV. Must edit src/entry.py.", "Return JSON and edit src/Entry.py."))

    def test_prohibition_omission_and_equivalent_rewrites(self):
        found = lint_intent("不要修改 config.json。必须保留原文件。", "Review config.json and write a summary.")
        self.assertIn(("prohibition", "config.json"), {(issue.kind, issue.expected) for issue in found})
        self.assertTrue(any(issue.kind == "requirement" for issue in found))
        self.assertEqual(lint_intent("不得修改 config.json。", "Leave config.json unchanged."), ())
        self.assertEqual(lint_intent("Do not output JSON.", "Return CSV only."), ())
        self.assertEqual(lint_intent("必须输出JSON。", "Return JSON."), ())
        exclusive = lint_intent("仅允许输出 JSON。", "Return JSON or YAML.")
        self.assertTrue(any(issue.kind == "reversal" and issue.expected == "JSON" for issue in exclusive))
        self.assertEqual(lint_intent("You may refer to debug.log.", "Review the logs."), ())

    def test_only_final_results_and_explicit_edits_receive_findings(self):
        draft = "Must return JSON."
        session = Session(draft, [Settings("opencode:gpt-6-luna", "development", "quick")])
        key = session.candidate_ids[0]
        pending = session.start_initial(key)
        with patch("enhancement.lint_intent", wraps=lint_intent) as lint:
            self.assertEqual(session.progress(pending.ids, "Answer:"), "Answer:")
            lint.assert_not_called()
            complete = session.finish(pending.ids, "Use JSON.")
            self.assertFalse(complete.intent_issues)
            self.assertTrue(session.edit(key, "Use CSV.").intent_issues)
        self.assertEqual(session.original_draft, draft)
        self.assertEqual(complete.text, "Use JSON.")


class StyleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture()
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app

    def test_confirmed_preferences_pause_resume_clear_and_no_history_read(self):
        app = self.app
        legacy = Path(app.STYLE_PROFILE_PATH)
        legacy.write_bytes(b"# Old style\r\nUse lists for steps.\r\n")
        original = legacy.read_bytes()
        preferences = app.style_preferences
        def no_history_read(open_file):
            def guarded(path, *args, **kwargs):
                if str(path) == app.HISTORY_PATH:
                    self.fail("Style preferences touched rewrite history")
                return open_file(path, *args, **kwargs)
            return guarded

        import builtins
        import io
        with patch.object(app, "record_history") as history, patch.object(app, "_call_model_stream") as model, \
                patch("builtins.open", side_effect=no_history_read(builtins.open)), \
                patch("io.open", side_effect=no_history_read(io.open)):
            state = preferences.remember("Lead with the conclusion.")
            text = app.load_style_profile()
            self.assertIn("Use lists for steps.", text)
            self.assertIn("Lead with the conclusion.", text)
            self.assertNotIn("Prefer short answers.", text)
            paused = preferences.save(state.entries, False, expected=state)
            self.assertEqual(app.load_style_profile(), app.legacy_style_profile())
            resumed = preferences.save(["Use natural language."], True, expected=paused)
            self.assertIn("Use natural language.", app.load_style_profile())
            preferences.save((), True, expected=resumed)
            self.assertEqual(app.load_style_profile(), app.legacy_style_profile())
        history.assert_not_called()
        model.assert_not_called()
        self.assertFalse(Path(app.HISTORY_PATH).exists())
        self.assertEqual(legacy.read_bytes(), original)

    def test_style_cache_and_rejected_write(self):
        app = self.app
        key = lambda: app.result_cache_key("draft", "", "quick", "fixture", style=app.load_style_profile())
        old = key()
        state = app.style_preferences.remember("Keep technical constraints.")
        learned = key()
        self.assertNotEqual(old, learned)
        with patch("prompt_profiles.os.replace", side_effect=PermissionError):
            with self.assertRaises(PreferenceError):
                app.style_preferences.save((), False, expected=state)
        self.assertEqual(learned, key())
        app.style_preferences.save(state.entries, False, expected=state)
        self.assertEqual(old, key())
        with self.assertRaises(PreferenceError):
            app.style_preferences.save((), True, expected=state)


class UndoTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.undo = UndoState(clock=lambda: self.now)
        self.target = (12, 35)
        self.identity = (12, 35, 70, (0, 1), 90, 1001, "Edit")
        self.before = EditorState(self.identity, "A 🎯原文 B", (2, 6))
        self.after = EditorState(self.identity, "A 改写🎯 B", (6, 6))
        self.plan = Replacement.prepare(self.before, "🎯原文", "改写🎯")

    def test_requires_readback_then_allows_one_verified_restore(self):
        self.assertIsNone(self.undo.confirm(self.target, self.plan, self.before))
        self.assertIsNone(self.undo.confirm(self.target, self.plan, None))
        token = self.undo.confirm(self.target, self.plan, self.after)
        editor = MagicMock()
        editor.read.return_value = self.after
        editor.restore.side_effect = lambda target, plan, live: target == self.target and plan is self.plan and live()
        self.assertEqual(self.undo.undo(token, editor), "undo_restored")
        editor.restore.assert_called_once()
        self.assertEqual(self.undo.undo(token, editor), "undo_expired")
        self.assertFalse(self.undo.copy_original(token, MagicMock()))

    def test_window_process_control_focus_selection_and_content_changes_refuse(self):
        from dataclasses import replace
        editor = MagicMock()
        for position in (0, 1, 2, 3, 4, 5):
            identity = list(self.identity)
            identity[position] = "changed"
            with self.subTest(identity_field=position):
                token = self.undo.confirm(self.target, self.plan, self.after)
                editor.read.return_value = replace(self.after, identity=tuple(identity))
                self.assertEqual(self.undo.undo(token, editor), "undo_refused")
        for observed in (None, replace(self.after, selection=(2, 6)),
                         replace(self.after, text="A 改写🎯 plus user edits")):
            token = self.undo.confirm(self.target, self.plan, self.after)
            editor.read.return_value = observed
            self.assertEqual(self.undo.undo(token, editor), "undo_refused")
            self.assertEqual(self.undo.undo(token, editor), "undo_expired")
            clipboard = MagicMock()
            self.assertTrue(self.undo.copy_original(token, clipboard))
            clipboard.assert_called_once_with("🎯原文")
            self.assertFalse(self.undo.copy_original(token, clipboard))
        editor.restore.assert_not_called()

    def test_expiry_and_consecutive_replace_do_not_restore_older_value(self):
        older = self.undo.confirm(self.target, self.plan, self.after)
        newest = self.undo.confirm(self.target, self.plan, self.after)
        editor = MagicMock()
        self.undo.clear(older)
        self.assertEqual(self.undo.undo(older, editor), "undo_expired")
        self.assertGreater(self.undo.remaining(newest), 0)
        self.now += 30
        self.assertEqual(self.undo.undo(newest, editor), "undo_expired")
        editor.read.assert_not_called()
        editor.restore.assert_not_called()

    def test_native_adapter_refuses_if_content_changes_after_range_selection(self):
        adapter = WindowsEdit(MagicMock(), MagicMock(), lambda: self.target)
        adapter._send = MagicMock(return_value=0)
        changed = EditorState(self.identity, "A extra text after edit", (2, 6))
        adapter.read = MagicMock(side_effect=[self.after, changed])
        self.assertFalse(adapter.restore(self.target, self.plan, lambda: True))
        adapter._send.assert_called_once_with(self.target[1], EM_SETSEL, 2, 6)

    def test_native_adapter_replaces_only_the_verified_range(self):
        adapter = WindowsEdit(MagicMock(), MagicMock(), lambda: self.target)
        adapter._send = MagicMock(return_value=0)
        adapter.read = MagicMock(side_effect=[
            self.after, EditorState(self.identity, self.after.text, (2, 6)),
            EditorState(self.identity, self.before.text, (6, 6)),
        ])
        self.assertTrue(adapter.restore(self.target, self.plan, lambda: True))
        messages = [call.args[1] for call in adapter._send.call_args_list]
        self.assertEqual(messages, [EM_SETSEL, EM_REPLACESEL])

    def test_existing_paste_offers_undo_only_after_independent_readback(self):
        fixture = UIFixture()
        self.addCleanup(fixture.close)
        app = fixture.app
        editor = MagicMock()
        editor.read.side_effect = [self.before, self.after]
        posted = []
        app._ui_sink = posted.append
        app._undo_editor = editor
        with patch.object(app, "_copy_current_selection", return_value="🎯原文"), \
                patch.object(app, "_selection_target", return_value=self.target), \
                patch.object(app, "get_clipboard_text", return_value="改写🎯"), \
                patch.object(app, "tap_ctrl") as key:
            app._apply_choice("🎯原文", "改写🎯", self.target)
            key.assert_called_once_with(app.VK_V)
        # 2.2 P1: the verified outcome carries the readback token that offers Undo.
        self.assertEqual(posted[0][:2], ("replace_outcome", "verified"))
        self.assertGreater(app.undo_state.remaining(posted[0][3]), 0)
        app.undo_state.clear()


if __name__ == "__main__":
    unittest.main()
