"""Test-only adapter between the core UI sink and a validated web shell.

Native focus/placement/DPI, material, WebView2 pool and process lifetime are
TODO(M1). The application continues to construct its existing UI runtime.
"""

from dataclasses import dataclass, field
from itertools import count
import json
from pathlib import Path
import sqlite3
import time
from typing import Callable

from aoi.evidence import candidate_features
from dot_trigger import MODES, trigger_mode
from model_client import ADAPTERS, ModelError, Operation
from prompt_profiles import PreferenceError
from .contract.py.transport import ContractError, ShellTransport, notification, validate, validate_view

OUTCOME_KINDS = {
    "verified": "verified",
    "not_replaced": "notreplaced",
    "unconfirmed": "unconfirmed",
    "copy_only": "copyonly",
    "paste_error": "failed",
}

STYLES = ("concise", "brief", "action")
PENDING = {"waiting", "streaming"}
RESULT_ERRORS = {"timeout": "timeout", "authentication": "auth", "missing_credential": "auth",
                 "invalid_credential": "auth", "rate_limit": "ratelimit", "connection_failed": "offline",
                 "transport_error": "offline"}
VISIBLE_BLOCKERS = {"result", "review", "settings", "gate", "menu", "toast", "memory", "onboarding"}
PAGES = {"general", "appearance", "providers", "models", "profiles", "language",
         "shortcuts", "privacy", "history", "memory"}


@dataclass
class PickerState:
    original: str = field(repr=False)
    anchor: dict | None
    request: object
    target: tuple | None
    session: object
    validate_editor: Callable | None
    candidates: list[dict] = field(default_factory=list, repr=False)
    fresh: str | None = field(default=None, repr=False)
    failed_app: str | None = None
    reopened: int = 0
    selected: int = 0
    mode: str = "compact"
    copied_until: float = 0
    copy_failed: bool = False
    selection_pending: bool = False
    stopped: bool = False
    style: str = "all"
    detail: str = "all"
    style_menu: bool = False


@dataclass(repr=False)
class GateState:
    draft: str
    point: tuple
    request: object
    target: tuple | None
    busy: bool = False
    read_failed: bool = False


class WebRuntime:
    def __init__(self, core, transport: ShellTransport, *,
                 submit: Callable[[Callable], None], post: Callable[[Callable], None],
                 clock=time.monotonic, dots=None, fallback=None,
                 confirm_provider=None, restore_editor=None, monitor_at=lambda _point: None):
        self.core = core
        self.transport = transport
        self.submit = submit
        self.post = post
        self.clock = clock
        self.dots = dots
        self.fallback = fallback or (lambda _event: None)
        self.confirm_provider = confirm_provider or (lambda _provider, _settings: False)
        self.restore_editor = restore_editor or (lambda _target: True)
        self.monitor_at = monitor_at
        self.ready = False
        self.closed = False
        self.picker = None
        self.gate = None
        self.kept = None
        self.toast = None
        self.toast_until = 0
        self.undo_token = None
        self.settings_page = "general"
        self.provider_status = {}
        self.testing_providers = set()
        self.onboarding_step = 0
        self.history_filter = "all"
        self.memory_state = "prefs"
        self.surface_ids = {}
        self.anchors = {}
        self.models = {}
        self.ids = count(1)
        self.focused_surfaces = set()
        self.last_display = None
        self.transport.on_message(lambda message: self.post(lambda: self.receive(message)))

    def _send(self, method, **params):
        if not self.ready or self.closed:
            return
        message = notification(method, params, "to_shell")
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self.disconnect()

    def _show(self, surface, model, anchor=None):
        validate_view(surface, model)
        if not self.ready or self.closed:
            return
        if surface in VISIBLE_BLOCKERS:
            self._hide_entries()
        if (surface in self.surface_ids and self.anchors[surface] == anchor
                and self.models[surface].keys() <= model.keys()):
            self.models[surface] = model.copy()
            self._send("surface.update", id=self.surface_ids[surface], patch=model)
        else:
            self._hide(surface, "replaced")
            identifier = f"{surface}-{next(self.ids)}"
            self.surface_ids[surface], self.anchors[surface] = identifier, anchor
            self.models[surface] = model.copy()
            self._send("surface.show", type=surface, id=identifier, anchor=anchor, view_model=model)

    def _hide(self, surface, reason="dismissed"):
        identifier = self.surface_ids.pop(surface, None)
        self.anchors.pop(surface, None)
        self.models.pop(surface, None)
        self.focused_surfaces.discard(surface)
        if identifier:
            self._send("surface.hide", id=identifier, reason=reason)

    def _hide_entries(self):
        self._hide("tab", "obstructed")
        self._hide("capsule", "obstructed")
        if self.dots is not None:
            self.dots.hide_entries()
            if self.dots.expanded:
                self.dots.close()

    def disconnect(self):
        self.ready = False
        self.closed = True
        self.surface_ids.clear()
        self.anchors.clear()
        self.models.clear()
        self.focused_surfaces.clear()
        self.transport.close()
        # TODO(M1): reconnect/fallback orchestration. No shell may reissue a paste.

    def receive(self, message):
        if self.closed:
            return
        try:
            value = validate(message, "from_shell")
        except ContractError:
            self.disconnect()
            return
        method, params = value.get("method"), value.get("params")
        if method == "shell.ready":
            if not self.ready:
                self.ready = True
                self.refresh_appearance()
            return
        if not self.ready or params is None:
            return
        self.tick()
        if method == "display.changed":
            self.last_display = params
            return
        identifier = params.get("surface_id", params.get("id"))
        surface = next((name for name, key in self.surface_ids.items() if key == identifier), None)
        if surface is None:
            return
        if method == "surface.closed":
            self._dismiss(surface)
        elif method == "surface.focus_changed":
            (self.focused_surfaces.add if params["focused"] else self.focused_surfaces.discard)(surface)
        elif method == "intent":
            self._intent(surface, params["name"], params["args"])

    def refresh_appearance(self):
        cfg = self.core._cfg
        theme = cfg.get("theme", "dark")
        preset = cfg.get("glass_preset", "frosted")
        self._send("theme.set", theme=theme if theme in {"dark", "light", "glass"} else "dark",
                   glass_preset=preset if preset in {"frosted", "liquid", "clear"} else "frosted",
                   transparency=cfg.get("transparency", True) is not False,
                   high_contrast=cfg.get("high_contrast", False) is True)
        self._send("locale.set", lang="zh" if self.core.UI_LANGUAGE.startswith("zh") else "en")

    def tick(self):
        now = self.clock()
        if self.kept and now - self.kept[0] >= self.core.REOPEN_SECONDS:
            self._clear_kept()
            self._hide("menu", "expired")
        if self.toast and now >= self.toast_until:
            self.toast, self.undo_token = None, None
            self._hide("toast", "expired")
        if self.picker and self.picker.copied_until and now >= self.picker.copied_until:
            self.picker.copied_until = 0
            self._render_picker()

    def _geometry(self, point):
        monitor = self.monitor_at(point)
        if monitor is None:
            return None
        x, y = point
        return {"monitor": monitor, "field_rect": [x, y, x, y], "mode": "docked"}

    def show_entry(self, anchor, *, capsule=False):
        if VISIBLE_BLOCKERS.intersection(self.surface_ids) or self.core._chip["busy"]:
            return
        if capsule:
            self._hide("tab", "replaced")
            self._show("capsule", {"busy": False, "settings": True}, anchor)
        else:
            self._show("tab", {"docked": anchor["mode"] == "docked",
                               "shortcut": self.core.optimize_shortcut().split("+")}, anchor)

    def dispatch(self, event):
        """Receive the same tuples as the Qt UI. Worker results run via the injected UI queue."""
        kind, *args = event
        self.tick()
        if kind == "picker":
            self._open_picker(*args)
        elif kind == "picker_update":
            self._picker_update(*args)
        elif kind == "session_event":
            ids, _state = args
            picker = self.picker
            if picker and picker.session and ids.session_id == picker.session.id:
                if ids.candidate_id in picker.session.candidate_ids:
                    self._render_picker()
        elif kind == "picker_gate":
            self._dismiss_picker()
            self.gate = GateState(*args)
            self._show_gate()
        elif kind == "picker_gate_failed" and self.gate and args[0] is self.gate.request:
            self.gate.busy, self.gate.read_failed = False, True
            self._show_gate()
        elif kind == "replace_outcome":
            self._show_outcome(*args)
        elif kind == "undo_offer":
            self._show_outcome("verified", "", args[0], False)
        elif kind == "undo_result":
            token, result = args
            if token == self.undo_token:
                if result == "undo_refused" and self.core.undo_state.remaining(token):
                    self.fallback(("undo_offer", token, True))
                else:
                    self._dismiss("toast")
                    self.fallback(("toast", self.core.tr(result)))
        elif kind == "fresh_selection":
            self._finish_selection(*args)
        elif kind == "chip_busy":
            self._chip_busy(*args)
        elif kind == "chip_track":
            self._chip_track(*args)
        elif kind == "close_picker":
            self._dismiss_picker()
        elif kind == "settings":
            self._show_settings()
        elif kind == "onboarding":
            self.onboarding_step = 0
            self._show_onboarding()
        elif kind == "provider_result":
            self._provider_result(*args)
        elif kind in {"prediction", "toast", "progress", "dot_outside_press"}:
            # Prediction and generic notices have no designed 2.4 surface.
            self.fallback(event)

    def _chip_busy(self, request, busy):
        active = self.core._chip["busy"]
        (active.add if busy else active.discard)(request)
        if busy:
            self._hide_entries()
        elif not active and self.dots is not None:
            self.dots.reserved = False
        if self.gate and request is self.gate.request and not busy:
            self.gate.busy = False
            self._show_gate()

    def _chip_track(self, found):
        if trigger_mode(self.core._cfg) != "legacy":
            return
        def show(rect, **_options):
            anchor = {"monitor": self.monitor_at(rect[:2]), "field_rect": list(rect), "mode": "field"}
            self.show_entry(anchor, capsule=True) if anchor["monitor"] is not None else None

        self.core._track_capsule(found, ensure=lambda: None, show=show,
                                 hide=lambda: self._hide("capsule"), cool=lambda _cool: None,
                                 picker_open=lambda: bool(VISIBLE_BLOCKERS.intersection(self.surface_ids)))

    def _show_gate(self):
        gate = self.gate
        self._show("gate", {"app": self.core._target_app(gate.target) or self.core.tr("app_unknown"),
                            "draft": gate.draft, "busy": gate.busy, "read_failed": gate.read_failed},
                   self._geometry(gate.point))

    def _gate_action(self, name):
        gate = self.gate
        if gate is None or gate.busy:
            return
        if name == "gate_send":
            self._dismiss("gate")
            self.submit(lambda: self.core.optimize_clipboard_text(gate.draft, gate.point, gate.request))
        else:
            gate.busy = True
            self._show_gate()
            self.submit(lambda: self.core.read_gated_selection(gate.point, gate.request, gate.target))

    def _open_picker(self, draft, anchor, request, target=None, session=None, source=None, validate_editor=None):
        self._dismiss("gate")
        self._dismiss_picker()
        self._clear_kept()
        self._dismiss("toast")
        self._hide("menu")
        picker = PickerState(draft, self._geometry(anchor), request, target if source != "clipboard" else None,
                             session, validate_editor if source != "clipboard" else None)
        picker.mode = "refine" if self.core.get_overlay_mode() == "adjust" else "compact"
        if session is None:
            picker.candidates = [
                self._candidate(index, self.core.slot_model(index), self.core.VERBOSITY_RULES[self.core.slot_verbosity(index)])
                for index in range(self.core.active_slots())
            ]
        self.picker = picker
        self._render_picker()

    @staticmethod
    def _candidate(index, model, depth):
        return {"text": "", "model": model, "detail": "Concise" if depth == "quick" else "Detailed",
                "style": STYLES[index % len(STYLES)], "status": "waiting", "version": 0, "versions": 0,
                "guard": "checking"}

    def _picker_update(self, request, index, text, state):
        picker = self.picker
        if not picker or picker.session or request is not picker.request or not 0 <= index < len(picker.candidates):
            return
        if picker.stopped:
            return
        status = {"cached": "ready", "success": "ready", "streaming": "streaming", "timeout": "timeout"}.get(state, "failed")
        picker.candidates[index].update(text=text, status=status)
        self._render_picker()

    def _current_candidates(self, picker):
        if not picker.session:
            return picker.candidates
        session = picker.session
        candidates = []
        for index, key in enumerate(session.candidate_ids):
            selected = session.selected(key)
            settings = selected.settings if selected else session.settings(key)
            pending, preview, error = session.status(key)
            versions = session.versions(key)
            entry = self._candidate(index, settings.model, settings.depth)
            if selected is not None:
                entry.update(text=selected.text, status="ready", version=versions.index(selected) + 1,
                             versions=len(versions), guard="warn" if selected.intent_issues else "ok")
            elif pending and not picker.stopped:
                entry.update(text=preview or "", status="streaming" if preview else "waiting")
            else:
                entry["status"] = "timeout" if error == "timeout" else "failed"
            candidates.append(entry)
        return candidates

    @staticmethod
    def _visible(picker, card):
        return (picker.mode != "compact"
                or ((picker.style == "all" or picker.style == card["style"])
                    and (picker.detail == "all" or picker.detail == card["detail"])))

    def _render_picker(self):
        picker = self.picker
        if picker is None:
            return
        entries = self._current_candidates(picker)
        ready = [index for index, card in enumerate(entries) if card["status"] == "ready"]
        visible = [index for index in ready if self._visible(picker, entries[index])]
        if visible and picker.selected not in visible:
            picker.selected = visible[0]
        pending = any(card["status"] in PENDING for card in entries)
        failed = [card for card in entries if card["status"] in {"failed", "timeout"}]
        state = ("copyfail" if picker.copy_failed else "generating" if pending else "partial" if ready and failed
                 else "ready" if ready else "timeout" if failed and all(c["status"] == "timeout" for c in failed)
                 else "provider")
        target = "none"
        if picker.target:
            target = {"app": self.core._target_app(picker.target) or self.core.tr("app_unknown")}
            if picker.fresh:
                target["fresh"] = picker.fresh if len(picker.fresh) <= 48 else picker.fresh[:47] + "…"
        elif picker.failed_app:
            target = {"app": picker.failed_app, "fail": True}
        shared = {"original": picker.original, "candidates": entries, "target": target,
                  "can_replace": bool(visible and picker.target and not picker.selection_pending), "sel": picker.selected}
        if not ready and not pending and picker.session:
            errors = [picker.session.status(key)[2] for key in picker.session.candidate_ids]
            if errors and all(error == errors[0] for error in errors):
                state = RESULT_ERRORS.get(errors[0], "provider")
        if picker.mode != "compact" and ready:
            session = picker.session
            version = session.selected(session.candidate_ids[picker.selected]) if session else None
            if version:
                shared["issues"] = [{"kind": issue.kind, "message": issue.expected}
                                    for issue in version.intent_issues]
            self._hide("result", "replaced")
            self._show("review", {**shared, "mode": picker.mode}, picker.anchor)
            return
        self._hide("review", "replaced")
        self._show("result", {**shared, "state": state, "styleF": picker.style, "detailF": picker.detail,
                              "style_menu": picker.style_menu, "reopened": picker.reopened or False,
                              "guard": "warn" if ready and entries[picker.selected]["guard"] == "warn" else "ok",
                              "copied": picker.copied_until > self.clock()}, picker.anchor)

    def _clear_kept(self):
        if self.kept:
            _, picker = self.kept
            self.kept = None
            if picker.session:
                picker.session.close()

    def _dismiss_picker(self):
        picker, self.picker = self.picker, None
        if picker is None:
            return
        self._hide("result")
        self._hide("review")
        session = picker.session
        if session:
            self.core.aoi_post(session, session.candidate_ids[0], "dismiss", action="dismiss", outcome="closed")
            for ids in session.pending_requests():
                session.cancel(ids)
        entries = self._current_candidates(picker)
        picker.target = picker.fresh = picker.failed_app = picker.validate_editor = picker.request = None
        if any(card["status"] == "ready" for card in entries):
            self._clear_kept()
            self.kept = self.clock(), picker
        elif session:
            session.close()

    def _kept_minutes(self):
        return max(1, min(10, round((self.clock() - self.kept[0]) / 60)))

    def _reopen(self):
        if self.kept is None:
            return
        minutes = self._kept_minutes()
        _, picker = self.kept
        self.kept = None
        self._dismiss_picker()
        self._dismiss("gate")
        self._dismiss("toast")
        self._hide("menu")
        self.picker = picker
        picker.mode, picker.reopened = "compact", minutes
        picker.copy_failed, picker.selection_pending, picker.copied_until = False, False, 0
        self._render_picker()

    def _use_selection(self):
        picker = self.picker
        if picker is None or picker.mode != "compact" or picker.selection_pending:
            return
        picker.selection_pending = True
        self._render_picker()

        def worker():
            app, target, text = "", None, None
            try:
                with self.core._selection_lock:
                    target = self.core._selection_target()
                    text = self.core._copy_current_selection(target, retry=True) if target else None
                app = self.core._capture_app(target)
            except Exception:
                text = None
            self.post(lambda: self.dispatch(("fresh_selection", picker, target, text, app)))

        self.submit(worker)

    def _finish_selection(self, picker, target, text, app):
        if self.picker is None or picker is not self.picker:
            return
        picker.selection_pending = False
        if target != picker.target or not text:
            picker.validate_editor = None
        if text and text.strip() and target:
            picker.target, picker.fresh, picker.failed_app = target, text, None
        else:
            picker.target, picker.fresh, picker.failed_app = None, None, app or self.core.tr("app_unknown")
        self._render_picker()

    def _show_outcome(self, kind, app, token=None, copied=False):
        if kind not in OUTCOME_KINDS or (token and kind != "verified"):
            raise ContractError("Invalid core Replace outcome")
        self.undo_token = token
        self.toast = {"kind": OUTCOME_KINDS[kind], "app": app or self.core.tr("app_unknown"), "copied": copied}
        if token:
            self.toast["undo_token"] = token
        self.toast_until = self.clock() + (30 if token else 8)
        self._show("toast", self.toast)

    def _choice_evidence(self, picker, index, action, outcome):
        session = picker.session
        if not self.core.aoi_evidence.active or not session:
            return None
        entries = []
        cards = self._current_candidates(picker)
        for position, key in enumerate(session.candidate_ids):
            card = session.selected(key)
            if card and self._visible(picker, cards[position]):
                entries.append({"id": key, "version_id": card.id, "model": card.settings.model,
                                "depth": card.settings.depth, "complete": True, "shown": True,
                                "display_position": position, "length": len(card.text),
                                **candidate_features(card.text)})
        key = session.candidate_ids[index]
        version = session.selected(key)
        if version is None:
            return None
        if not any(card["id"] == key for card in entries):
            return None
        return self.core.aoi_event(session, key, f"{version.id}:{action}", settings=version.settings,
                                   signal="candidate_choice" if len(entries) > 1 else "unmodified_accept",
                                   provenance="picker_action",
                                   ai=version.text if version.action != "manual_edit" else None,
                                   candidates=tuple(entries), selected=key, action=action, outcome=outcome)

    def _copy(self, picker, index):
        card = self._current_candidates(picker)[index]
        try:
            self.core.set_clipboard_text(card["text"])
            verified = self.core.get_clipboard_text() == card["text"]
        except Exception:
            verified = False
        if verified:
            evidence = self._choice_evidence(picker, index, "copy", "copied")
            if evidence is not None:
                self.core.aoi_evidence.submit(evidence)
        picker.copied_until = self.clock() + 1.5 if verified else 0
        picker.copy_failed = not verified
        if self.picker is picker:
            self._render_picker()
        elif self.toast and verified:
            self.toast["copied"] = True
            self._show("toast", self.toast)

    def _replace(self, picker, index):
        if not self.ready or picker.target is None or picker.selection_pending:
            return
        text = self._current_candidates(picker)[index]["text"]
        target, draft = picker.target, picker.fresh or picker.original
        validator = picker.validate_editor
        evidence = self._choice_evidence(picker, index, "replace", "pending")
        self._dismiss_picker()

        def worker():
            if self.ready and not self.closed and self.restore_editor(target):
                self.core._apply_choice(draft, text, target, aoi=evidence, validate_editor=validator)

        self.submit(worker)

    def _dismiss(self, surface):
        if surface in {"result", "review"}:
            self._dismiss_picker()
            return
        if surface == "gate":
            self.gate = None
        if surface == "toast":
            self.toast = self.undo_token = None
        if surface == "onboarding" and surface in self.surface_ids:
            self._finish_onboarding()
            return
        self._hide(surface)

    def _setting(self, name, value):
        core = self.core
        if name == "scenario":
            core.set_scenario(value)
        elif name == "overlay_mode" and value in {"compact", "expanded"}:
            core.set_overlay_mode("adjust" if value == "expanded" else "compact")
        elif name == "candidate_count" and type(value) is int and 1 <= value <= core.SLOT_COUNT:
            if not core.same_model_mode():
                core.set_candidate_count(value)
        elif name == "same_model" and type(value) is bool:
            core.set_same_model_mode(value)
        elif name == "trigger_mode" and value in MODES:
            if core._preference({name: value}):
                self._hide_entries()
                if self.dots:
                    self.dots.context = None
                if value == "legacy" and core.CHIP_ENABLED:
                    core._start_chip_watcher()
        elif name == "chip_enabled" and type(value) is bool:
            core._set_capsule_enabled(value, hide=self._hide_entries)
        elif name == "chip_hover_only" and type(value) is bool:
            core._set_capsule_hover(value)
        elif name == "prediction" and type(value) is bool:
            core._toggle_predict(value)
        elif name == "history_enabled" and type(value) is bool:
            core._preference({name: value})
        elif name == "theme" and value in {"dark", "light", "glass"}:
            if core.set_appearance(name, value):
                self.refresh_appearance()
        elif name == "language" and value in {"en", "zh"}:
            if core.set_appearance(name, "zh-CN" if value == "zh" else "en"):
                self.refresh_appearance()
        self._show_settings()

    def _show_settings(self, page=None):
        if page in PAGES:
            self.settings_page = page
        elif page:
            return
        c = self.core
        if self.settings_page == "memory":
            self._hide("settings", "replaced")
            self._show_memory()
            return
        self._hide("memory", "replaced")
        cfg = c._cfg
        model = {
            "page": self.settings_page,
            "values": {
                "language": "zh" if c.UI_LANGUAGE.startswith("zh") else "en",
                "theme": cfg.get("theme") if cfg.get("theme") in {"dark", "light", "glass"} else "dark",
                "scenario": c.get_scenario() or "",
                "overlay_mode": "expanded" if c.get_overlay_mode() == "adjust" else "compact",
                "candidate_count": c.active_slots(), "same_model": c.same_model_mode(),
                "trigger_mode": trigger_mode(cfg), "chip_enabled": c._boolean_setting("chip_enabled"),
                "chip_hover_only": c.CHIP_HOVER_ONLY, "history_enabled": c._boolean_setting("history_enabled"),
                "prediction": c.predict_is_on(),
            },
        }
        if self.settings_page == "history":
            model["history"] = self._history()
            model["history_filter"] = self.history_filter
        if self.settings_page == "providers":
            model["providers"] = [self._provider(provider) for provider in ADAPTERS]
        if self.settings_page == "profiles":
            try:
                profiles = c.prompt_profiles.read()
                model["profiles"] = [{"id": item.id, "name": item.name, "description": item.description,
                                      "enabled": item.enabled, "active": profiles.active_profile_id == item.id}
                                     for item in profiles.profiles[:100]]
                model["style_entries"] = list(c.style_preferences.read().entries[:50])
            except (PreferenceError, OSError, ValueError):
                self.fallback(("toast", c.tr("save_error"), "warn"))
        self._show("settings", model)

    def _history(self):
        # Legacy rows without an outcome were never verified.
        if not self.core.HISTORY_ENABLED:
            return []
        try:
            lines = Path(self.core.HISTORY_PATH).read_text(encoding="utf-8").splitlines()[-500:]
        except (OSError, UnicodeError):
            return []
        rows = []
        for index, line in enumerate(reversed(lines)):
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if not isinstance(item, dict):
                continue
            outcome = item.get("outcome", "unconfirmed")
            if outcome not in self.core.HISTORY_OUTCOMES.values():
                continue
            if self.history_filter == "all" or outcome == self.history_filter:
                rows.append({"id": str(index), "app": str(item.get("app", "")), "outcome": outcome})
        return rows

    def _show_memory(self):
        try:
            data = self.core.aoi_memory.digest()
        except (sqlite3.Error, OSError, ValueError):
            self.fallback(("toast", self.core.tr("aoi_failed"), "warn"))
            return
        semantic = data["semantic"]
        consented = bool(semantic.get("enabled") and data["policy"].get("cloud_selected"))
        if consented and semantic.get("recent_status") == "done":
            # The Design Kit intentionally omits cloud learning with data.
            self.fallback(("memory",))
            return
        state = self.memory_state if data["rules"] or data["examples"] else "empty"
        if consented:
            state = "failed" if semantic.get("recent_status") in {"failed", "validation_rejected"} else "pending"
        self._show("memory", {"page": "memory", "state": state, "consented": consented,
                              "preferences": [
                                  {"id": str(rule["id"]), "title": rule["rule_text"], "evidence_count": rule["groups"]}
                                  for rule in data["rules"][:250]
                              ]})

    def _provider(self, provider):
        try:
            stored = self.core.credentials.status(provider)
            active = stored in {"legacy", "managed"}
        except (ModelError, OSError):
            return {"name": provider, "status": "unavailable", "key_stored": False}
        status = ("connection_pending" if provider in self.testing_providers else
                  self.provider_status.get(provider, "stored" if stored == "managed" else "legacy")
                  if active else "missing")
        return {"name": provider, "status": status, "key_stored": active}

    def _test_provider(self, provider, key=None):
        if provider not in ADAPTERS or provider in self.testing_providers:
            return
        self.testing_providers.add(provider)
        self._show_settings("providers")

        def worker():
            try:
                result = (self.core.test_provider_connection(provider, pending=key) if key
                          else self.core.test_provider_connection(provider))
                status = "connected" if result == "ok" else "connection_unsupported"
            except Exception:
                status = "connection_failed"
            self.post(lambda: self.dispatch(("provider_result", provider, status, bool(key), None, None)))

        self.submit(worker)

    def _change_provider_key(self, provider, *, key=None, delete=False):
        if provider not in ADAPTERS or provider in self.testing_providers:
            return
        try:
            changed = self.core.credentials.delete(provider) if delete else self.core.credentials.save(provider, key)
        except (ModelError, OSError, UnicodeError):
            changed = False
        if changed:
            self.provider_status.pop(provider, None)
        self._show_settings("providers")

    def _provider_result(self, provider, status, pending, _window, _revision):
        self.testing_providers.discard(provider)
        if provider in ADAPTERS and status in {"connected", "connection_unsupported", "connection_failed"} and not pending:
            self.provider_status[provider] = status
            if "settings" in self.surface_ids and self.settings_page == "providers":
                self._show_settings()

    def _show_onboarding(self):
        c = self.core
        if c.get_scenario():
            return
        self._show("onboarding", {"step": self.onboarding_step, "shortcut": c.optimize_shortcut().split("+")})

    def _finish_onboarding(self):
        from enhancement import DEFAULT_SCENARIO
        if self.core.set_first_run_preferences(DEFAULT_SCENARIO, "compact"):
            self._hide("onboarding")

    def _stop(self, picker):
        if picker.stopped:
            self._dismiss_picker()
            return
        picker.stopped = True
        if picker.session:
            for request in picker.session.pending_requests():
                picker.session.cancel(request)
        else:
            picker.candidates = [dict(card, status="failed") if card["status"] in PENDING else card
                                 for card in picker.candidates]
        if any(card["status"] == "ready" for card in self._current_candidates(picker)):
            self._render_picker()
        else:
            self._dismiss_picker()

    def _iterate(self, picker, index, *, feedback="", model=None, depth=None):
        session = picker.session
        if session is None:
            return
        key = session.candidate_ids[index]
        settings = session.settings(key)
        pending, _, _ = session.status(key)
        if pending:
            return
        action = "refine" if feedback.strip() else "more_complete" if depth == "deep" else "regenerate"
        model, depth = model or settings.model, depth or settings.depth
        core = self.core
        try:
            if session.versions(key):
                plan = session.prepare(key, action, feedback=feedback, model=model, depth=depth)
                confirmed = None
                if plan.requires_confirmation:
                    if not self.confirm_provider(plan.target_provider, plan.settings) or self.picker is not picker:
                        return
                    confirmed = plan.target_provider
                request = session.begin(plan, confirm_provider=confirmed)
            else:
                provider = model.partition(":")[0]
                if provider != settings.model.partition(":")[0]:
                    if not self.confirm_provider(provider, settings) or self.picker is not picker:
                        return
                request = session.start_initial(key, model=model, depth=depth)
        except ModelError:
            self.fallback(("toast", core.tr("rewrite_error"), "err"))
            return
        picker.stopped = False
        self._render_picker()
        if request.feedback:
            core.aoi_post(session, key, request.ids.request_id, settings=request.settings,
                          signal="regen_feedback", author="human_verified", provenance="submitted_feedback",
                          feedback=request.feedback, action="feedback", outcome="submitted")
        else:
            core.aoi_post(session, key, request.ids.request_id, settings=request.settings,
                          signal="rejected", action=action, outcome="submitted")

        def emit(ids, status, *_unused):
            self.post(lambda: self.dispatch(("session_event", ids, status)))

        def worker():
            try:
                core.run_enhancement(session, request, Operation(core.TIMEOUT_SEC, 2), on_event=emit)
            except Exception:
                if session.fail(request.ids, "rewrite_error"):
                    emit(request.ids, "error")

        self.submit(worker)

    def _edit(self, picker, index, text):
        session = picker.session
        if not session or not text.strip():
            return
        key = session.candidate_ids[index]
        version = session.selected(key)
        if version is not None and version.text != text:
            edited = session.edit(key, text)
            self.core.aoi_post(session, key, edited.id, settings=edited.settings,
                               signal="user_edited", author="human_verified", provenance="confirmed_editor",
                               ai=version.text, final=text, raw=session.original_draft, action="edit", outcome="confirmed")
            self._render_picker()

    def _picker_action(self, name, args):
        picker = self.picker
        if picker is None:
            return
        index = args.get("index", picker.selected)
        cards = self._current_candidates(picker)
        if not 0 <= index < len(cards):
            return
        completed = cards[index]["status"] == "ready" and self._visible(picker, cards[index])
        if name == "use_selection":
            self._use_selection()
        elif completed and name == "copy":
            self._copy(picker, index)
        elif completed and name == "replace":
            self._replace(picker, index)
        elif completed and name == "select_candidate":
            picker.selected = index
            picker.copy_failed, picker.copied_until = False, 0
            self._render_picker()
        elif name == "stop":
            self._stop(picker)
        elif name in {"review", "back_compact", "edit"}:
            if name == "back_compact" and picker.target:
                self.restore_editor(picker.target)
            picker.mode = "compact" if name == "back_compact" else args.get("mode", "refine" if name == "edit" else "compare")
            self._render_picker()
        elif name in {"style_menu", "set_filter", "clear_filters"}:
            if name == "style_menu":
                picker.style_menu = not picker.style_menu
            else:
                picker.style, picker.detail = (("all", "all") if name == "clear_filters"
                                               else (args.get("style", picker.style), args.get("detail", picker.detail)))
                picker.style_menu = False
            self._render_picker()
        elif name == "regenerate":
            for position in range(len(cards)):
                self._iterate(picker, position)
        elif name in {"retry", "refine"}:
            # The existing event contains only an error code, so rate-limit timing is unavailable here.
            if name == "retry" and self.models.get("result", {}).get("state") in {"auth", "ratelimit"}:
                return
            self._iterate(picker, index, **{k: v for k, v in args.items() if k in {"feedback", "model", "depth"}})
        elif name == "commit_edit" and completed:
            self._edit(picker, index, args["text"])
        elif name == "version" and completed and picker.session:
            session = picker.session
            key = session.candidate_ids[index]
            versions = session.versions(key)
            position = versions.index(session.selected(key)) + args["change"]
            if 0 <= position < len(versions):
                session.select(key, versions[position].id)
                self._render_picker()

    def _intent(self, surface, name, args):
        if name == "dismiss":
            if surface == "result" and self.picker:
                if any(x["status"] in PENDING for x in self._current_candidates(self.picker)):
                    self._stop(self.picker)
                    return
            self._dismiss(surface)
        elif surface == "tab" and name == "open_capsule":
            self.show_entry(self.anchors[surface], capsule=True)
        elif surface == "capsule" and name == "optimize":
            if self.dots is None or not self.dots.optimize():
                self.core._begin_capsule_rewrite(self._hide_entries, lambda _delay, call: self.post(call))
        elif surface == "capsule" and name == "settings" and self.kept:
            self._show("menu", {"kept_minutes": self._kept_minutes()}, self.anchors[surface])
        elif surface in {"capsule", "menu", "settings", "memory"} and name == "settings":
            self._hide("menu")
            self._show_settings(args.get("page"))
        elif surface in {"menu", "toast"} and name == "reopen":
            self._reopen()
        elif surface == "toast" and name == "undo" and self.undo_token:
            token = self.undo_token
            self._hide("toast")
            self.submit(lambda: self.core.undo_optimization(token))
        elif surface == "toast" and name == "copy" and self.kept and not self.toast["copied"]:
            picker = self.kept[1]
            self._copy(picker, picker.selected)
        elif surface == "gate" and name in {"gate_send", "gate_retry"}:
            self._gate_action(name)
        elif surface in {"result", "review"}:
            if name == "providers":
                self._show_settings("providers")
            else:
                self._picker_action(name, args)
        elif surface == "settings" and name == "set_preference":
            self._setting(args["name"], args["value"])
        elif surface == "settings" and name == "history_filter":
            self.history_filter = args["outcome"]
            self._show_settings("history")
        elif surface == "settings" and name == "provider_test":
            self._test_provider(args["provider"], args.get("key"))
        elif surface == "settings" and name in {"provider_save", "provider_delete"}:
            self._change_provider_key(args["provider"], key=args.get("key"), delete=name == "provider_delete")
        elif surface == "settings" and name in {"profile_select", "style_remember"}:
            try:
                if name == "profile_select":
                    self.core.prompt_profiles.select(args["id"])
                else:
                    self.core.style_preferences.remember(args["text"])
                self._show_settings("profiles")
            except (PreferenceError, OSError, ValueError):
                self.fallback(("toast", self.core.tr("save_error"), "warn"))
        elif surface == "memory" and name == "memory_view":
            self.memory_state = args["state"]
            self._show_memory()
        elif surface == "memory" and name == "memory_local":
            try:
                self.core.aoi_memory.configure(learn=args["enabled"])
                self._show_memory()
            except (sqlite3.Error, OSError, ValueError):
                self.fallback(("toast", self.core.tr("aoi_failed"), "warn"))
        elif surface == "onboarding":
            if name in {"onboarding_next", "onboarding_back", "onboarding_skip"}:
                self.onboarding_step = min(4, max(0, self.onboarding_step + (-1 if name == "onboarding_back" else 1)))
                self._show_onboarding()
            elif name == "onboarding_finish":
                self._finish_onboarding()
