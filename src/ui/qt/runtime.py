"""Qt main-thread controller and bridge to the existing Windows/application workers."""

import ctypes
from ctypes import wintypes
from functools import partial
import signal
import sys
import threading
import time
from types import SimpleNamespace

from PySide6.QtCore import QObject, QPoint, Qt, Signal, Slot, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QMessageBox, QVBoxLayout

from dot_trigger import MODES, trigger_mode
from model_client import MODELS, ModelError, Operation
from aoi.evidence import candidate_features as core_candidate_features
from ui_strings import translate

from .capsule import Capsule
from .components import Heading, Overlay, ScrollPanel, TextBlock, button
from .design import PROVIDERS, model_name
from .dots import DotController, FRESH
from .onboarding import Onboarding
from .memory import MemoryCenter
from .picker import ClipboardGate, Picker
from .preferences22 import CandidateEditor, ProfilesDialog, RememberStyleDialog, StyleDialog, update_intent_notice
from .settings import Settings
from .theme import application_palette, scheme, stylesheet
from .windows import clamp, from_native, native_bounds, screen_for_native, to_native


class LastResult(SimpleNamespace):
    """The last dismissed picker and its open session, kept in memory only (picker, session, created_at)."""


def selection_snippet(text, limit=24):
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


class QtRuntime(QObject):
    incoming = Signal(object)
    native_finished = Signal(int)

    def __init__(self, core):
        super().__init__()
        self.core = core
        self.undo_notice_token = None
        self.capsule = self.picker = self.settings = self.prediction = self.toast = None
        self.request = self.origin = self.anchor = None
        self.session = self.target = self.onboarding = None
        self.validate_editor = None
        self.gate = self.gate_request = None
        self.replace_draft = self.last_result = self.capsule_menu = None
        self.last_timer = QTimer(self)
        self.last_timer.setSingleShot(True)
        self.last_timer.timeout.connect(self.clear_last_result)
        QApplication.instance().aboutToQuit.connect(self.clear_last_result)
        self.provider = "opencode"
        self.model_groups = set(PROVIDERS)
        self.provider_results = {}
        self.provider_operations = set()
        self.user_width = None
        self.settings_page = "general"
        self.colors = {}
        self.incoming.connect(self.dispatch, Qt.ConnectionType.QueuedConnection)
        self.fit_timer = QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_picker)
        self.dots = DotController(self)
        self.refresh_theme()

    def refresh_theme(self):
        previous = self.colors
        self.colors = scheme(self.core._cfg.get("theme", "dark"), self.core.UI_LANGUAGE)
        app = QApplication.instance()
        if not previous or application_palette(previous) != application_palette(self.colors):
            app.setPalette(application_palette(self.colors))
        css = stylesheet(self.colors)
        if not previous or css != stylesheet(previous):
            app.setStyleSheet(css)
        if self.capsule:
            self.capsule.localize(self.core.tr, self.colors)
        self.dots.retheme()

    def reveal(self, widget):
        if sys.platform == "win32" and widget.passive:
            self.core.protect_native_window(int(widget.winId()))
        widget.reveal()

    @Slot(object)
    def dispatch(self, event):
        kind, *args = event
        try:
            if kind in ("toast", "progress"):
                self.show_toast(*args)
            elif kind == "picker":
                self.open_picker(*args)
            elif kind == "picker_gate":
                self.show_gate(*args)
            elif kind == "picker_gate_failed":
                if self.gate and args[0] is self.gate_request:
                    self.show_toast(self.core.tr("selection_unreadable"), "warn")
            elif kind == "session_event":
                ids, state = args
                if self.session and ids.session_id == self.session.id:
                    index = self.session.candidate_ids.index(ids.candidate_id)
                    self.refresh_candidate(index, state)
            elif kind == "provider_result":
                self.finish_provider(*args)
            elif kind == "onboarding":
                self.show_onboarding()
            elif kind == "undo_offer":
                self.show_undo_notice(args[0])
            elif kind == "replace_outcome":
                self.show_outcome(*args)
            elif kind == "fresh_selection":
                self.finish_fresh_selection(*args)
            elif kind == "undo_result" and args[0] == self.undo_notice_token:
                if args[1] == "undo_refused" and self.core.undo_state.remaining(args[0]):
                    self.show_undo_notice(args[0], copy_only=True)
                else:
                    self.undo_notice_token = None
                    self.show_toast(self.core.tr(args[1]), "ok" if args[1] == "undo_restored" else "warn")
            elif kind == "picker_update":
                request, index, text, state = args
                if self.picker and self.request is request:
                    self.picker.update_candidate(index, text, state)
            elif kind == "chip_busy":
                request, busy = args
                active = self.core._chip["busy"]
                (active.add if busy else active.discard)(request)
                if busy:
                    self.dots.hide_entries()
                    if self.dots.expanded:
                        self.dots.close()
                elif not active:
                    self.dots.reserved = False
                if not busy and self.gate and request is self.gate_request:
                    self.gate.set_busy(False)
                if self.capsule and self.capsule.busy != bool(active):
                    self.capsule.busy = bool(active)
                    self.capsule.update()
            elif kind == "chip_track":
                if trigger_mode(self.core._cfg) != "legacy":
                    return
                if self.onboarding and self.onboarding.isVisible():
                    self.hide_capsule()
                    return
                self.core._track_capsule(args[0], ensure=self.ensure_capsule, show=self.show_capsule,
                                         hide=self.hide_capsule, cool=self.cool_capsule,
                                         picker_open=lambda: self.picker is not None and self.picker.isVisible())
            elif kind == "dot_outside_press":
                self.dots.outside_mouse_down(args[0])
            elif kind == "settings":
                self.show_settings()
            elif kind == "prediction":
                self.show_prediction(args[0])
            elif kind == "close_picker":
                self.close_picker()
        except Exception as exc:
            self.core.log(f"Qt dispatch {kind}: {type(exc).__name__}")

    def ensure_capsule(self):
        if self.capsule is None:
            c = self.core
            self.capsule = Capsule(c.tr, self.colors, width=c.CHIP_W, height=c.CHIP_H)
            self.capsule.activated.connect(self.capsule_action)
            self.capsule.busy = bool(c._chip["busy"])
            c._chip["win"] = self.capsule

    def cool_capsule(self, cooling):
        if self.capsule and self.capsule.cooling != cooling:
            self.capsule.cooling = cooling
            self.capsule.update()

    def show_capsule(self, rect, *, position=None, screen=None):
        c = self.core
        if c._chip["visible"]:
            c._chip["rect"] = rect
            return
        if position is None:
            px, py = c._cursor_pos() or ((rect[0]+rect[2])//2, (rect[1]+rect[3])//2)
            screen = screen_for_native((px, py))
        else:
            px, py = to_native(position, screen)
        area = screen.availableGeometry()
        capsule = self.capsule
        width = min(c.CHIP_W, area.width()-2*capsule.margin)
        height = min(c.CHIP_H, area.height()-2*capsule.margin)
        capsule.set_body_size(width, height)
        capsule.cooling = False
        if position is None:
            pointer = from_native((px, py), screen)
            position = pointer - capsule.rect().bottomLeft() - QPoint(capsule.width()//2, 8)
            if position.y() < area.top():
                position.setY(pointer.y()+13)
        capsule.move(clamp(position, capsule.size(), area))
        if sys.platform == "win32":
            capsule.setWindowOpacity(c.CHIP_ALPHA)
        self.reveal(capsule)
        body = capsule.body_rect()
        # The native hover gate still works in Win32 physical coordinates.
        lt = to_native(capsule.mapToGlobal(body.topLeft().toPoint()), screen)
        rb = to_native(capsule.mapToGlobal(body.bottomRight().toPoint()), screen)
        c._chip.update(visible=True, rect=rect, pill_rect=(*lt, *rb), anchor_point=(px, py), hiding=False)

    def hide_capsule(self):
        c = self.core
        if self.capsule and c._chip["visible"]:
            self.capsule.hide()
            self.capsule.hovered = None
            c._chip.update(visible=False, hiding=False, enter_at=None, leave_at=None,
                           last_hide_point=c._chip.get("anchor_point"))

    @Slot(str)
    def capsule_action(self, name):
        if name == "voice":
            self.core._chip_dictate()
        elif name == "settings":
            if self.last_result is not None:
                self.show_capsule_menu()
            else:
                self.show_settings()
        elif not self.dots.optimize():
            self.core._begin_capsule_rewrite(self.hide_capsule, QTimer.singleShot)

    def hide_dot_entries(self):
        """Dot-first entries never rest over our own panels (picker, Reopen, clipboard gate)."""
        self.dots.hide_entries()
        if self.dots.expanded:
            self.dots.close()

    def show_capsule_menu(self):
        """While a result is kept, the existing Settings segment offers Reopen last result · Settings."""
        c = self.core
        if self.capsule_menu is not None:
            self.capsule_menu.close()
            self.capsule_menu.deleteLater()
        self.capsule_menu = menu = QMenu(self.capsule)
        menu.addAction(c.tr("reopen_last", minutes=self.kept_minutes()), self.reopen_last)
        menu.addAction(c.tr("settings"), self.show_settings)
        segment = self.capsule.segments["settings"]
        menu.popup(segment.mapToGlobal(segment.rect().bottomLeft()))

    def kept_minutes(self):
        kept = self.last_result
        return max(1, round((time.monotonic() - kept.created_at) / 60)) if kept else 0

    def keep_result(self, picker, session):
        """Hide, don't delete: the session stays open in memory for REOPEN_SECONDS."""
        self.clear_last_result()
        picker.hide()
        self.last_result = LastResult(picker=picker, session=session, created_at=time.monotonic())
        self.last_timer.start(max(1, round(float(getattr(self.core, "REOPEN_SECONDS", 600)) * 1000)))

    def clear_last_result(self):
        self.last_timer.stop()
        kept, self.last_result = self.last_result, None
        if kept is None:
            return
        kept.session.close()
        try:
            kept.picker.deleteLater()
        except RuntimeError:
            pass

    def reopen_last(self):
        """Re-show the kept picker in compact mode. No session, model call or cache lookup."""
        if self.last_result is None:
            return False
        if self.picker is not None:
            self.close_picker()
        kept = self.last_result
        if kept is None:
            return False
        self.close_gate()
        self.hide_dot_entries()
        self.last_timer.stop()
        self.last_result = None
        c, picker = self.core, kept.picker
        self.picker, self.session = picker, kept.session
        self.target = self.origin = self.request = self.replace_draft = None
        self.validate_editor = None  # A reopened result has no editor and no target.
        picker.set_reopened(max(1, round((time.monotonic() - kept.created_at) / 60)))
        picker.set_replace_allowed(False, c.tr("replace_needs_selection"))
        picker.set_target("none")
        for index in range(len(picker.cards)):
            self.refresh_candidate(index)
        if picker.mode != "compact":
            picker.set_mode("compact")
        self.fit_picker()
        self.reveal(picker)
        return True

    def use_selection(self, picker):
        """Read a fresh, explicit selection from the focused editor. There is no clipboard fallback."""
        if picker is not self.picker or picker.mode != "compact":
            return
        picker.target_button.setEnabled(False)
        c = self.core

        def worker():
            target, text, app = None, None, ""
            try:
                with c._selection_lock:
                    target = c._selection_target()
                    text = c._copy_current_selection(target, retry=True) if target else None
                app = c._capture_app(target)
            except Exception as exc:
                c.log(f"use selection: {type(exc).__name__}")
                text = None
            self.incoming.emit(("fresh_selection", picker, target, text if text and text.strip() else None, app))

        threading.Thread(target=worker, daemon=True).start()

    def finish_fresh_selection(self, picker, target, text, app):
        if picker is not self.picker:
            return
        c = self.core
        picker.target_button.setEnabled(True)
        app = app or c.tr("app_unknown")
        if text and target:
            if target != self.target:
                # Dot-first validated the original editor only; the recovery re-check guards the new one.
                self.validate_editor = None
            self.target, self.origin, self.replace_draft = target, target[0], text
            picker.source = "selection"
            picker.set_target("fresh", app=app, snippet=selection_snippet(text))
            picker.set_replace_allowed(True)
        else:
            self.target = self.origin = self.replace_draft = None
            picker.set_target("failed", app=app)
            picker.set_replace_allowed(False, c.tr("replace_needs_selection"))

    def show_gate(self, draft, anchor, request, gate_target=None):
        """Show clipboard text before any request. Nothing is sent until the user confirms it."""
        self.close_gate()
        self.hide_dot_entries()
        self.close_picker()
        self.hide_capsule()
        c = self.core
        labels = partial(translate, c.UI_LANGUAGE)
        app = c._target_app(gate_target) or c.tr("app_unknown")
        self.gate = gate = ClipboardGate(draft, app, labels, self.colors)
        self.gate_request = request
        gate.dismissed.connect(lambda: self.dismiss_gate(gate))
        gate.confirmed.connect(lambda: self.confirm_gate(gate, anchor))
        gate.retry_requested.connect(lambda: self.retry_gate(gate, anchor, gate_target))
        screen = screen_for_native(anchor)
        area = screen.availableGeometry()
        gate.fit(min(area.width(), 372), area.height() - min(12, area.height() // 10))
        pointer = from_native(anchor, screen)
        point = pointer + QPoint(12, 12)
        if point.x() + gate.width() > area.right():
            point.setX(pointer.x() - gate.width() - 12)
        if point.y() + gate.height() > area.bottom():
            point.setY(pointer.y() - gate.height() - 12)
        gate.move(clamp(point, gate.size(), area))
        self.reveal(gate)

    def dismiss_gate(self, widget):
        if self.gate is widget:
            self.gate = self.gate_request = None
        widget.deleteLater()

    def close_gate(self):
        if self.gate:
            self.gate.close()

    def confirm_gate(self, gate, anchor):
        if self.gate is not gate:
            return
        draft, request = gate.draft, self.gate_request
        gate.close()
        threading.Thread(target=self.core.optimize_clipboard_text, args=(draft, anchor, request), daemon=True).start()

    def retry_gate(self, gate, anchor, gate_target):
        if self.gate is not gate:
            return
        gate.set_busy(True)
        threading.Thread(target=self.core.read_gated_selection, args=(anchor, self.gate_request, gate_target),
                         daemon=True).start()

    def open_picker(self, draft, anchor, request, target=None, session=None, source=None, validate_editor=None):
        self.hide_dot_entries()
        self.close_gate()
        self.close_picker()
        self.clear_last_result()  # A newer run replaces the kept result.
        self.hide_capsule()
        self.replace_draft = None
        c = self.core
        self.origin = target[0] if target else None
        self.target, self.session = target, session
        self.validate_editor = validate_editor
        self.request, self.anchor = request, anchor
        language = c.UI_LANGUAGE
        labels = partial(translate, language)
        if session:
            frozen = [session.settings(key) for key in session.candidate_ids]
            candidates = [(item.model, item.depth) for item in frozen]
            scenario = frozen[0].scenario
        else:
            candidates = [(c.slot_model(i), c.VERBOSITY_RULES[c.slot_verbosity(i)]) for i in range(c.active_slots())]
            scenario = c.get_scenario()
        self.picker = picker = Picker(
            draft, candidates, labels, self.colors, scenario=scenario, models=MODELS,
            initial_mode=c.get_overlay_mode(),
        )
        picker.language = language
        picker.source = source
        if source == "clipboard":
            picker.set_replace_allowed(False, c.tr("replace_needs_selection"))
            picker.set_target("none")
        if target:
            picker.set_target("target", app=c._target_app(target) or c.tr("app_unknown"))
        picker.dismissed.connect(lambda: self.dismiss_picker(picker))
        picker.mode_changed.connect(self.change_picker_mode)
        picker.regenerate_requested.connect(lambda index: self.iterate(index))
        picker.generation_requested.connect(self.iterate)
        picker.preference_requested.connect(self.change_candidate_preference)
        picker.version_requested.connect(self.version)
        picker.edit_requested.connect(self.edit_candidate)
        saved_pos = c.load_popover_pos()
        anchor_screen = screen_for_native(anchor)
        if saved_pos and not native_bounds(anchor_screen).contains(*saved_pos):
            saved_pos = None
        position_screen = screen_for_native(saved_pos or anchor)
        saved_size = c.load_popover_size()
        dpr = position_screen.devicePixelRatio()
        self.user_width = round(saved_size[0] / dpr) if saved_size else None
        picker.copy_requested.connect(self.copy_candidate)
        picker.replace_requested.connect(self.replace_candidate)
        picker.position_reset.connect(self.reset_position)
        picker.position_changed.connect(self.persist_position)
        picker.position_pinned.connect(self.pin_position)
        picker.pin.setChecked(saved_pos is not None)
        picker.size_reset.connect(self.reset_size)
        picker.size_delta.connect(self.resize_picker)
        picker.size_changed.connect(self.persist_size)
        picker.content_changed.connect(self.request_fit)
        picker.selection_requested.connect(lambda: self.use_selection(picker))
        self.fit_picker(reposition=True, saved_pos=saved_pos)
        self.reveal(picker)

    def dismiss_picker(self, widget):
        """Close, Esc or Replace: cancel pending requests and keep completed candidates for Reopen."""
        if self.picker is not widget:
            return
        self.fit_timer.stop()
        session = self.session
        if session:
            self.core.aoi_post(session, session.candidate_ids[0], "dismiss",
                               action="dismiss", outcome="closed")
        self.picker = self.request = self.session = self.target = self.origin = self.replace_draft = None
        self.validate_editor = None
        if session:
            for ids in session.pending_requests():
                session.cancel(ids)
        # Kept in memory only, whatever history_enabled says: that setting gates the history file.
        kept = session is not None and any(session.selected(key) for key in session.candidate_ids)
        if kept:
            self.keep_result(widget, session)
            return
        if session:
            session.close()
        widget.deleteLater()

    def close_picker(self):
        if self.picker:
            self.picker.close()

    def change_picker_mode(self, mode):
        picker = self.picker
        passive = mode == "compact"
        if picker.passive != passive:
            point = picker.pos()
            picker.passive = passive
            picker.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, passive)
            picker.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, passive)
            picker.move(point)
            if sys.platform == "win32" and not passive:
                c = self.core
                hwnd = int(picker.winId())
                style = c.user32.GetWindowLongW(hwnd, -20)
                c.user32.SetWindowLongW(hwnd, -20, style & ~0x08000000)
            self.reveal(picker)
            if passive and self.origin and self.core._is_own_hwnd(self.core.user32.GetForegroundWindow()):
                threading.Thread(target=self.core._restore_focus, args=(self.origin,), kwargs={"own_only": True}, daemon=True).start()
        self.fit_picker()
        if mode in ("adjust", "full"):
            picker.activateWindow()
            picker.feedback.setFocus()

    def refresh_candidate(self, index, event=None):
        session = self.session
        key = session.candidate_ids[index]
        versions = session.versions(key)
        selected = session.selected(key)
        pending, preview, error = session.status(key)
        if error == "cancelled" and selected:
            error = None  # A closed panel cancelled a later version; the selected one is intact.
        state = ("streaming" if preview else "loading") if pending else (
            ("timeout" if error == "timeout" else "error") if error else
            ("cached" if event == "cached" else "success") if selected else "loading"
        )
        self.picker.update_candidate(
            index, selected.text if selected else preview, state, complete=selected is not None,
            model=selected.settings.model if selected else None, versions=len(versions),
            position=versions.index(selected) if selected else 0, depth=selected.settings.depth if selected else None,
        )
        update_intent_notice(self.picker, index, selected.intent_issues if selected and not pending else (),
                             self.picker.language)

    def change_candidate_preference(self, index, option, value):
        picker = self.picker
        if picker is None or not 0 <= index < len(picker.cards):
            return
        c = self.core
        if option == "model":
            slot = 0 if c.same_model_mode() else index
            saved = c.slot_model(slot) == value or c.set_slot_model(slot, value)
        elif option == "depth" and value in ("quick", "deep"):
            level = "简要" if value == "quick" else "详细"
            saved = c.slot_verbosity(index) == level or c.set_slot_verbosity(index, level)
        else:
            return
        if saved:
            indices = range(len(picker.cards)) if option == "model" and c.same_model_mode() else (index,)
            for i in indices:
                picker.apply_preference(i, option, value)
        else:
            picker.cards[index].refresh_preferences()
            picker.sync_depth_controls()
            self.show_toast(c.tr("save_error"), "warn")

    def iterate(self, index, feedback=None, depth=None, model=None):
        session, picker = self.session, self.picker
        if not session or not picker or picker.cards[index].busy:
            return
        key = session.candidate_ids[index]
        action = "refine" if feedback and feedback.strip() else "more_complete" if depth == "deep" else "regenerate"
        card = picker.cards[index]
        model = model or card.requested_model
        depth = depth or card.requested_depth
        try:
            if not session.versions(key):
                previous_provider = session.settings(key).model.partition(":")[0]
                provider = model.partition(":")[0]
                if previous_provider != provider:
                    description = self.provider_confirmation(picker, provider, session.settings(key))
                    if not self.confirm(picker, description, "generate"):
                        return
                    if session is not self.session:
                        return
                pending = session.start_initial(key, model=model, depth=depth)
            else:
                plan = session.prepare(key, action, feedback=feedback or "", model=model, depth=depth)
                confirmed = None
                if plan.requires_confirmation:
                    description = self.provider_confirmation(picker, plan.target_provider, plan.settings)
                    if not self.confirm(picker, description, "generate"):
                        return
                    confirmed = plan.target_provider
                if session is not self.session:
                    return
                pending = session.begin(plan, confirm_provider=confirmed)
        except ModelError:
            self.show_toast(self.core.tr("rewrite_error"), "err")
            return
        self.refresh_candidate(index)
        core = self.core
        if pending.feedback:
            core.aoi_post(session, key, pending.ids.request_id, settings=pending.settings,
                          signal="regen_feedback", author="human_verified", provenance="submitted_feedback",
                          feedback=pending.feedback, action="feedback", outcome="submitted")
        else:
            core.aoi_post(session, key, pending.ids.request_id, settings=pending.settings,
                          signal="rejected", action=action, outcome="submitted")

        def worker():
            try:
                core.run_enhancement(session, pending, Operation(core.TIMEOUT_SEC, 2),
                                     on_event=lambda ids, status, _: self.incoming.emit(("session_event", ids, status)))
            except Exception:
                if session.fail(pending.ids, "rewrite_error"):
                    self.incoming.emit(("session_event", pending.ids, "error"))

        threading.Thread(target=worker, daemon=True).start()

    def version(self, index, change):
        if self.session:
            key = self.session.candidate_ids[index]
            versions = self.session.versions(key)
            position = versions.index(self.session.selected(key)) + change
            if 0 <= position < len(versions):
                self.session.select(key, versions[position].id)
                self.refresh_candidate(index)

    def edit_candidate(self, index):
        session, picker = self.session, self.picker
        if not session or not picker:
            return
        key = session.candidate_ids[index]
        card = picker.cards[index]
        dialog = CandidateEditor(picker, card)
        if dialog.exec() and session is self.session:
            text = dialog.editor.toPlainText()
            if not text.strip():
                return
            before = card.text
            edited = session.edit(key, text)
            if text != before:
                self.core.aoi_post(session, key, edited.id, settings=edited.settings,
                                   signal="user_edited", author="human_verified", provenance="confirmed_editor",
                                   # The draft is what the user actually typed. Passing it lets the edit
                                   # be judged against the original; it does not widen retention, because
                                   # the raw field is only stored when the policy already allows it.
                                   ai=before, final=text, raw=session.original_draft,
                                   action="edit", outcome="confirmed")
            self.refresh_candidate(index)
            if dialog.remember_requested:
                preference = RememberStyleDialog(picker, picker.labels, self.colors, self.core.style_preferences)
                if preference.exec():
                    self.show_toast(self.core.tr("style_saved"), "ok")

    def show_onboarding(self):
        if self.core.get_scenario() or self.onboarding:
            return
        self.onboarding = window = Onboarding(self.core.tr, self.colors)

        def start(scene, mode):
            if self.core.set_first_run_preferences(scene, mode):
                window.close()
                legacy = trigger_mode(self.core._cfg) == "legacy" and self.core.CHIP_ENABLED
                message = "onboarding_ready_capsule" if legacy else "onboarding_ready"
                self.show_toast(self.core.tr(message, shortcut=self.core.optimize_shortcut()), "ok", duration_ms=6500)
            else:
                self.show_toast(self.core.tr("save_error"), "warn")

        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.destroyed.connect(lambda: setattr(self, "onboarding", None))
        window.started.connect(start)
        area = screen_for_native(self.core._cursor_pos()).availableGeometry()
        window.resize(min(746, area.width()), min(588, area.height()))
        window.move(area.center() - window.rect().center())
        window.reveal()
        window.activateWindow()

    def candidate(self, index):
        if self.picker and self.picker.isVisible() and 0 <= index < len(self.picker.cards):
            return self.picker.cards[index]
        return None

    def copy_candidate(self, index):
        card = self.candidate(index)
        if card is not None and card.complete:
            try:
                self.core.set_clipboard_text(card.text)
                event = self.aoi_choice(index, "copy", "copied")
                if event is not None:
                    self.core.aoi_evidence.submit(event)
                card.show_status("copied")
                self.request_fit()
            except Exception as exc:
                self.core.log(f"copy error: {exc}")
                self.show_toast(self.core.tr("clipboard_error"), "err")

    def restore_then(self, origin, action):
        c = self.core

        def send():
            try:
                foreground = c.user32.GetForegroundWindow()
                if origin and c._is_own_hwnd(foreground):
                    c._restore_focus(origin)
                    if c.user32.GetForegroundWindow() != origin:
                        c.show_toast(c.tr("paste_error"), "err")
                        return
                action()
            except Exception as exc:
                c.log(f"Qt paste error: {exc}")
                c.show_toast(c.tr("paste_error"), "err")

        threading.Thread(target=send, daemon=True).start()

    def aoi_choice(self, index, action, outcome):
        core, session = self.core, self.session
        if not core.aoi_evidence.active or session is None:
            return None
        candidates = []
        selected = session.candidate_ids[index]
        version = session.selected(selected)
        if version is None:
            return None
        for position, (key, card) in enumerate(zip(session.candidate_ids, self.picker.cards)):
            shown = card.frame.isVisible()
            picked = session.selected(key)
            if picked and shown and card.complete:
                # Bounded shape only: enough to compare cards, never the candidate text.
                entry = {"id": key, "version_id": picked.id, "model": picked.settings.model,
                         "depth": picked.settings.depth, "complete": True, "shown": True,
                         "display_position": position, "length": len(picked.text)}
                entry.update(core_candidate_features(picked.text))
                candidates.append(entry)
        if not any(entry["id"] == selected for entry in candidates):
            return None
        signal = "candidate_choice" if len(candidates) > 1 else "unmodified_accept"
        return core.aoi_event(session, selected, f"{version.id}:{action}", settings=version.settings,
                              signal=signal, provenance="picker_action",
                              ai=version.text if version.action != "manual_edit" else None,
                              candidates=tuple(candidates), selected=selected, action=action, outcome=outcome)

    def replace_candidate(self, index):
        card = self.candidate(index)
        if card is not None and card.complete and self.picker.replace_allowed:
            c = self.core
            draft = self.replace_draft or self.picker.draft
            chosen, target, origin = card.text, self.target, self.origin
            check_editor = self.validate_editor
            foreground = c.user32.GetForegroundWindow()
            owned_foreground = origin and c._is_own_hwnd(foreground)
            if check_editor is not None and not owned_foreground and not check_editor():
                self.show_toast(c.tr("dot_replace_unavailable"), "warn")
                return
            evidence = self.aoi_choice(index, "replace", "pending")
            # Give the editor focus while Windows still grants our active window that right.
            if owned_foreground and c.user32.GetForegroundWindow() == foreground:
                c.user32.SetForegroundWindow(origin)
            self.close_picker()

            def apply():
                # Win32 can briefly report no foreground while activating the editor.
                if owned_foreground and c._selection_target() != target:
                    c._restore_focus(origin, own_only=True)
                    c._restore_editor_input(target)
                if owned_foreground and check_editor is not None and c._selection_target() == target:
                    # Wait for the context worker to observe the restored editor.
                    # This runs off the GUI thread, bounded by one freshness interval.
                    deadline = time.monotonic() + FRESH
                    while not check_editor() and time.monotonic() < deadline:
                        time.sleep(.025)
                options = {}
                if evidence is not None:
                    options["aoi"] = evidence
                if check_editor is not None:
                    options["validate_editor"] = check_editor
                c._apply_choice(draft, chosen, target, **options)

            threading.Thread(target=apply, daemon=True).start()

    def request_fit(self):
        if not self.fit_timer.isActive():
            self.fit_timer.start(0)

    def fit_picker(self, *, reposition=False, saved_pos=None):
        picker = self.picker
        if picker is None or (not reposition and not picker.isVisible()):
            return
        screen = screen_for_native(saved_pos or self.anchor) if reposition else picker.screen()
        area = screen.availableGeometry()
        detail = picker.mode in ("compare", "full")
        adjusted = picker.mode == "adjust"
        nominal = 760 if detail else 394 if adjusted else 372
        if picker.mode == "compact" and self.user_width is not None:
            nominal = max(340, min(400, self.user_width))
        width = min(area.width(), nominal)
        # A remembered width controls text wrapping. Each request needs a fresh height
        # because its visible candidates and their content may differ from the last one.
        height = min(area.height() - min(12, area.height() // 10), picker.content_height(width))
        picker.resize(width, height)
        point = picker.pos()
        if reposition:
            pointer = from_native(saved_pos or self.anchor, screen)
            point = pointer if saved_pos else pointer + QPoint(12, 12)
            if not saved_pos and point.x()+width > area.right():
                point.setX(pointer.x()-width-12)
            if not saved_pos and point.y()+height > area.bottom():
                point.setY(pointer.y()-height-12)
        picker.move(clamp(point, picker.size(), area))

    def reset_position(self):
        self.core.set_popover_pos(None)
        self.picker.pin.setChecked(False)
        self.fit_picker(reposition=True)
        self.show_toast(self.core.tr("position_reset"))

    def reset_size(self):
        self.core.set_popover_size(None)
        self.user_width = None
        self.fit_picker()
        self.show_toast(self.core.tr("size_reset"))

    def persist_position(self):
        if self.picker:
            self.core.set_popover_pos(to_native(self.picker.pos(), self.picker.screen()))
            self.picker.pin.setChecked(True)

    def pin_position(self, pinned):
        if pinned:
            self.persist_position()
        else:
            self.core.set_popover_pos(None)

    def persist_size(self):
        if self.picker and self.picker.mode == "compact":
            ratio = self.picker.screen().devicePixelRatio()
            self.core.set_popover_size((round(self.picker.width()*ratio), round(self.picker.height()*ratio)))

    def resize_picker(self, edge, delta):
        if not self.picker:
            return
        p = self.picker
        area = p.screen().availableGeometry()
        dx, dy = delta.toPoint().x(), delta.toPoint().y()
        width = p.width() + (-dx if "w" in edge else dx)
        if p.mode == "compact":
            width = max(340, min(400, width))
        w = max(p.minimumWidth(), min(area.width(), width))
        h = max(p.minimumHeight(), min(area.height(), p.height() + (-dy if "n" in edge else dy)))
        left = p.x() + (p.width()-w if "w" in edge else 0)
        top = p.y() + (p.height()-h if "n" in edge else 0)
        if p.mode == "compact":
            self.user_width = w
        p.resize(w, h)
        p.move(clamp(QPoint(left, top), p.size(), area))

    def settings_state(self):
        c = self.core
        data = c._cfg
        stats = c.load_model_stats()
        models = [(name, model_name(name)) for name in MODELS]
        provider_state = {key: self.provider_snapshot(key) for key in PROVIDERS}
        return SimpleNamespace(models=models,
                               candidate_count=c.active_slots(), candidate_limit=c.SLOT_COUNT,
                               same_model=c.same_model_mode(),
                               overlay_mode=c.get_overlay_mode(),
                               model_stats=stats,
                               model_groups=self.model_groups, scenario=c.get_scenario(),
                               provider=self.provider, provider_testing=self.provider in self.provider_operations,
                               provider_status={key: entry[1] for key, entry in provider_state.items()},
                               providers_active={key for key, entry in provider_state.items() if entry[0]},
                               mouse_side_button=str(data.get("mouse_side_button", "xbutton2")).lower(),
                               swallow_side_button=c._boolean_setting("swallow_side_button"),
                               trigger_mode=trigger_mode(data),
                               uia=c.UIA_OK, chip_requested=c._boolean_setting("chip_enabled"),
                               chip_hover_only=c.CHIP_HOVER_ONLY, prediction=c.predict_is_on(),
                               language=data.get("language", "zh-CN"), theme=data.get("theme", "dark"))

    def show_settings(self, *, rebuild=False):
        self.dots.hide_entries()
        if self.dots.expanded:
            self.dots.close()
        if self.settings:
            visible = self.settings.isVisible()
            if rebuild or not visible:
                self.update_settings()
            if not rebuild or not visible:
                self.settings.reveal()
                self.settings.activateWindow()
            return
        state = self.settings_state()
        self.settings = window = Settings(self.core.tr, self.colors, state, page=self.settings_page)
        window.changed.connect(self.setting_changed)
        area = screen_for_native(self.core._cursor_pos()).availableGeometry()
        window.resize(min(844, area.width()), min(620, area.height()))
        window.move(clamp(area.center()-window.rect().center(), window.size(), area))
        window.reveal()
        window.activateWindow()

    def update_settings(self):
        if self.settings is not None:
            state = self.settings_state()
            self.settings.update_state(state, self.settings_page)

    @Slot(str, object)
    def setting_changed(self, name, value):
        c = self.core
        if name == "page":
            if self.settings_page == value:
                return
            self.settings_page = value
        elif name == "provider":
            if self.provider == value:
                return
            self.provider = value
        elif name == "manage_aoi":
            MemoryCenter(self.settings,c,self.colors,self.confirm).exec()
            return
        elif name == "manage_profiles":
            ProfilesDialog(self.settings, c.tr, self.colors, c.prompt_profiles, self.confirm).exec()
            return
        elif name == "manage_style":
            StyleDialog(self.settings, c.tr, self.colors, c.style_preferences,
                        c.legacy_style_profile(), self.confirm).exec()
            return
        elif name in ("test_key", "save_key", "delete_key"):
            self.provider_action(name, value)
            return
        elif name == "scenario":
            if c.get_scenario() == value:
                return
            if not c.set_scenario(value):
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "overlay_mode":
            c.set_overlay_mode(value)
        elif name == "candidate_count":
            if not c.same_model_mode() and c.active_slots() != value and not c.set_candidate_count(value):
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "same_model":
            if c.same_model_mode() != value and not c.set_same_model_mode(value):
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "diversify":
            if c.active_slots() > 1 and not c.same_model_mode():
                c.diversify_slots()
        elif name == "model_group":
            provider, expanded = value
            if expanded == (provider in self.model_groups):
                return
            (self.model_groups.add if expanded else self.model_groups.discard)(provider)
        elif name == "refresh_benchmark":
            c.load_model_stats(refresh=True)
        elif name == "prediction":
            if c.predict_is_on() == value:
                return
            c._toggle_predict(value)
        elif name == "trigger_mode":
            if value not in MODES or trigger_mode(c._cfg) == value:
                return
            if c._preference({name: value}):
                self.dots.close()
                self.dots.hide_entries()
                self.dots.context = None
                if value == "legacy" and c.CHIP_ENABLED:
                    c._start_chip_watcher()
        elif name == "chip_enabled":
            if c._boolean_setting("chip_enabled") == value:
                return
            c._set_capsule_enabled(value, hide=self.hide_capsule)
        elif name == "chip_hover_only":
            if c.CHIP_HOVER_ONLY == value:
                return
            c._set_capsule_hover(value)
        elif name in ("language", "theme"):
            if getattr(self.settings.state, name) == value:
                return
            if c.set_appearance(name, value):
                self.refresh_theme()
                self.settings.relabel(c.tr, self.colors)
        elif name in ("mouse_side_button", "swallow_side_button"):
            if getattr(self.settings.state, name) == value:
                return
            c._preference({name: value})
        self.update_settings()

    def provider_confirmation(self, picker, provider, settings):
        parts = [picker.labels("provider_confirm", provider=PROVIDERS[provider])]
        if settings.profile:
            parts.append(picker.labels("provider_profile_data"))
        if settings.style:
            parts.append(picker.labels("provider_style_data"))
        if settings.aoi:
            parts.append(picker.labels("aoi_provider_data"))
        return "\n\n".join(parts)

    def confirm(self, parent, message, action):
        dialog = QMessageBox(parent)
        dialog.setWindowTitle("Prompt Optimizer")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(message)
        accept = dialog.addButton(self.core.tr(action), QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton(self.core.tr("cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is accept

    def provider_snapshot(self, provider):
        try:
            state = self.core.credentials.status(provider)
        except (ModelError, OSError):
            return False, "unavailable"
        active = state in ("managed", "legacy")
        if provider in self.provider_operations:
            return active, "connection_pending"
        status = self.provider_results.get(provider, "stored" if state == "managed" else "legacy")
        return active, status if active else "missing"

    def provider_action(self, name, value):
        provider, window, core = self.provider, self.settings, self.core
        if provider in self.provider_operations:
            return
        if name == "test_key":
            self.provider_operations.add(provider)
            revision = window.provider_revision
            self.update_settings()

            def worker():
                try:
                    result = core.test_provider_connection(provider, pending=value or None)
                    status = "connected" if result == "ok" else "connection_unsupported"
                except Exception:
                    status = "connection_failed"
                self.incoming.emit(("provider_result", provider, status, bool(value), window, revision))

            threading.Thread(target=worker, daemon=True).start()
            return
        if name == "delete_key":
            question = core.tr("delete_confirm", provider=PROVIDERS[provider])
            if not self.confirm(window, question, "delete_key"):
                return
        try:
            ok = (core.credentials.save(provider, value) if name == "save_key"
                  else core.credentials.delete(provider))
            self.provider_results.pop(provider, None)
        except (ModelError, OSError, UnicodeError):
            ok = False
        if ok:
            window.clear_provider_entry()
            self.show_toast(core.tr("saved_key" if name == "save_key" else "deleted_key"), "ok")
            self.update_settings()
        else:
            self.show_toast(core.tr("credential_failed"), "err")

    def finish_provider(self, provider, status, pending, window, revision):
        self.provider_operations.discard(provider)
        if not pending:
            self.provider_results[provider] = status
        self.update_settings()
        if pending and self.provider == provider and self.settings_page == "providers" and self.settings is window:
            if window.provider_revision == revision:
                window.provider_status.setText(window.labels(status))
        self.show_toast(self.core.tr(status), "ok" if status == "connected" else "warn")

    def show_outcome(self, kind, app, token=None, copied=False):
        """One toast per Replace. Only verified carries Undo; the others last 8 s."""
        c = self.core
        if kind == "verified" and token:
            self.show_undo_notice(token, app=app or c.tr("app_unknown"))
            return
        level = c.outcome_level(kind)
        self.show_toast(c.outcome_message(kind, app, copied), level, duration_ms=8000, action=self.reopen_control())

    def reopen_control(self):
        if self.last_result is None:
            return None
        control = button(self.core.tr("reopen"), self.reopen_from_toast)
        control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return control

    def reopen_from_toast(self):
        if self.toast:
            self.toast.hide()
        self.reopen_last()

    def show_undo_notice(self, token, *, copy_only=False, app=None):
        c = self.core
        remaining = c.undo_state.remaining(token)
        if not remaining:
            return
        self.undo_notice_token = token
        operation = c.copy_undo_original if copy_only else c.undo_optimization
        caption = c.tr("undo_copy_original" if copy_only else "undo")

        def handle():
            control.setEnabled(False)
            threading.Thread(target=operation, args=(token,), daemon=True).start()

        control = button(caption, handle)
        control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        message = (c.tr("undo_refused") if copy_only else
                   c.tr("outcome_verified", app=app) if app is not None else c.tr("undo_review"))
        self.show_toast(message, "warn" if copy_only else "ok",
                        duration_ms=max(1, round(remaining*1000)), action=control)

    def show_toast(self, message, level="info", *, duration_ms=2200, action=None):
        if self.toast:
            self.toast.close()
            self.toast.deleteLater()
        self.toast = window = Overlay(self.colors, margin=6)
        window.message, window.level, window.duration_ms, window.action = message, level, duration_ms, action
        tone = {"warn": "warning", "err": "error", "ok": "success"}.get(level, "text")
        colors = {**self.colors, "text": self.colors[tone]}
        layout = QVBoxLayout(window)
        layout.setContentsMargins(16, 12, 16, 12)
        text = TextBlock(message, colors, points=9)
        layout.addWidget(text)
        width = 330
        height = text.heightForWidth(width - 32) + 24
        if action:
            layout.addWidget(action, 0, Qt.AlignmentFlag.AlignRight)
            height += action.sizeHint().height() + layout.spacing()
        window.resize(width, max(60, height))
        area = screen_for_native(self.core._cursor_pos()).availableGeometry()
        window.move(area.bottomRight()-QPoint(window.width()+18, window.height()+30))
        self.reveal(window)
        QTimer.singleShot(duration_ms, window, window.hide)

    def show_prediction(self, text):
        if self.prediction:
            self.prediction.close()
            self.prediction.deleteLater()
        c = self.core
        origin = c.user32.GetForegroundWindow()
        self.prediction = window = Overlay(self.colors)
        layout = QVBoxLayout(window)
        layout.setContentsMargins(21, 18, 21, 21)
        layout.addWidget(Heading(c.tr("next_message"), None, c.tr, self.colors, window.close))
        displayed = TextBlock(text or c.tr("no_prediction"), self.colors, muted=not bool(text))
        scroll = ScrollPanel()
        scroll.content.addWidget(displayed)
        scroll.content.addStretch()
        layout.addWidget(scroll, 1)
        if text:
            def insert():
                window.close()
                self.restore_then(origin, lambda: c._paste(text))

            def copy():
                try:
                    c.set_clipboard_text(text)
                    self.show_toast(c.tr("copied"), "ok")
                except Exception as exc:
                    c.log(f"prediction copy failed: {exc}")
                    self.show_toast(c.tr("clipboard_error"), "err")

            actions = QHBoxLayout()
            actions.addStretch()
            actions.addWidget(button(c.tr("copy"), copy))
            actions.addWidget(button(c.tr("insert"), insert, primary=True))
            layout.addLayout(actions)
        screen = screen_for_native(c._cursor_pos())
        area = screen.availableGeometry()
        window.resize(360, min(280, displayed.heightForWidth(318) + 100))
        window.move(clamp(from_native(c._cursor_pos(), screen)+QPoint(10, 16), window.size(), area))
        self.reveal(window)


def run(core, *, open_settings=False):
    """Own the Qt application on the main thread and a Win32 pump on one worker."""
    prev_fg = core.user32.GetForegroundWindow()
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("Prompt Optimizer")
    app.setQuitOnLastWindowClosed(False)
    controller = QtRuntime(core)
    core._ui_sink = controller.incoming.emit
    controller.native_finished.connect(app.exit, Qt.ConnectionType.QueuedConnection)
    registered = threading.Event()

    def native():
        registered_input = False
        code = 1
        try:
            registered_input = core._register_input()
            if not registered_input:
                return
            registered.set()
            mouse_on = core.start_mouse_hook()
            core._start_services(None if open_settings else prev_fg, mouse_on)
            controller.incoming.emit(("settings" if open_settings and core.get_scenario() else "onboarding",))
            core._pump_input()
            code = 0
        except Exception as exc:
            core.log(f"Win32 input loop error: {exc}")
        finally:
            if registered_input:
                core._release_input()
            controller.native_finished.emit(code)

    thread = threading.Thread(target=native, name="win32-input", daemon=True)
    # The event loop must periodically return to Python to deliver console Ctrl+C.
    pulse = QTimer(controller)
    pulse.timeout.connect(lambda: None)
    previous_interrupt = signal.signal(signal.SIGINT, lambda *_: app.quit())
    controller.dots.start()
    thread.start()
    pulse.start(500)
    try:
        return app.exec()
    finally:
        controller.dots.stop()
        pulse.stop()
        controller.clear_last_result()
        signal.signal(signal.SIGINT, previous_interrupt)
        if thread.is_alive():
            registered.wait(timeout=.5)
        if registered.is_set() and thread.is_alive():
            post = core.user32.PostThreadMessageW
            post.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            post.restype = wintypes.BOOL
            post(thread.native_id, core.WM_QUIT, 0, 0)
            thread.join(timeout=1.5)
        core._ui_sink = None
