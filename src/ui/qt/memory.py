"""The opt-in Memory Center lives in Settings, apart from the frozen picker."""

import json
import sqlite3
from threading import Thread

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFileDialog, QInputDialog, QLineEdit, QSpinBox, QTabWidget, QVBoxLayout

from aoi.adaptation import SAFE_EXAMPLE, compile_snapshot
from aoi.imports import preview
from aoi.manage import DEFAULTS
from aoi.store import scope
from model_client import MODELS
from .components import CheckBox, ScrollPanel, button, label
from .preferences22 import FeatureDialog


class MemoryCenter(FeatureDialog):
    completed = Signal(object)

    def __init__(self, parent, core, colors, confirm):
        super().__init__(parent, core.tr, colors, "aoi_title", 675)
        self.core, self.memory, self.confirm = core, core.aoi_memory, confirm
        self.busy = False
        self.state = None
        self.flags = {}
        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(425)
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ background: {colors['surface']}; border: 1px solid {colors['border']}; }}"
            f"QTabBar::tab {{ background: {colors['surface2']}; padding: 7px 9px; }}"
            f"QTabBar::tab:selected {{ background: {colors['active']}; color: {colors['accent']}; }}")
        self.body.addWidget(self.tabs)
        self.build_controls()
        self.build_rules()
        self.build_sources()
        self.build_semantic()
        self.status = label("", "muted")
        self.outer.addWidget(self.status)
        self.actions(("close",self.reject,False))
        self.completed.connect(self.receive)
        self.perform(self.memory.digest, self.render)

    def tab(self, key):
        panel = ScrollPanel()
        self.tabs.addTab(panel,self.labels(key))
        return panel.content

    def build_controls(self):
        page = self.tab("aoi_controls")
        page.addWidget(label(self.labels("aoi_intro"),"muted"))
        for key, title in (("enabled","aoi_master"),("learn","aoi_learn"),("apply","aoi_apply"),
                           ("learn_selected","aoi_learn_selected"),
                           ("personal_examples","aoi_personal_local"),
                           ("personal_send","aoi_personal_send"),
                           ("cloud_selected","aoi_cloud_selected"),
                           ("retain_full","aoi_full"),("external_examples","aoi_examples_send")):
            self.flags[key] = CheckBox(self.labels(title),self.colors)
            page.addWidget(self.flags[key])
        self.retention = QSpinBox()
        self.retention.setRange(7,365)
        self.retention.setAccessibleName(self.labels("aoi_days"))
        page.addWidget(label(self.labels("aoi_days")))
        page.addWidget(self.retention)
        self.target = QLineEdit()
        self.target.setMaxLength(160)
        self.target.setPlaceholderText(self.labels("aoi_target"))
        self.target.setAccessibleName(self.labels("aoi_target"))
        page.addWidget(self.target)
        self.actions(("aoi_learn_now",lambda:self.change(self.memory.learn_now),False),
                     ("aoi_save_controls",self.save_controls,True),layout=page)
        self.summary = label("", "muted")
        page.addWidget(self.summary)
        self.actions(("aoi_export",self.export,False),("aoi_backup",self.backup,False),
                     ("aoi_clear",self.clear,False),layout=page)
        page.addStretch()

    def build_rules(self):
        page = self.tab("aoi_rules")
        self.rule = QComboBox()
        self.rule.setAccessibleName(self.labels("aoi_rules"))
        page.addWidget(self.rule)
        self.details = label("","muted")
        page.addWidget(self.details)
        self.rule.currentIndexChanged.connect(self.rule_details)
        self.actions(("aoi_add_rule",lambda:self.edit_rule(False),True),
                     ("edit",lambda:self.edit_rule(True),False),("aoi_evidence",self.show_evidence,False),layout=page)
        self.rule_action = QComboBox()
        for operation, key in (("pin","aoi_pin"),("pause","aoi_pause"),("restore","aoi_restore"),
                               ("delete","delete"),("forget","aoi_forget")):
            self.rule_action.addItem(self.labels(key),operation)
        page.addWidget(self.rule_action)
        self.actions(("aoi_execute",self.act_rule,False),layout=page)
        self.suppressed = QComboBox()
        self.suppressed.setAccessibleName(self.labels("aoi_suppressed"))
        page.addWidget(self.suppressed)
        self.allow_relearn_button, = self.actions(("aoi_allow_relearn",self.allow_relearn,False),layout=page)
        self.example_query = QLineEdit()
        self.example_query.setMaxLength(240)
        self.example_query.setAccessibleName(self.labels("aoi_preview_query"))
        self.example_query.setPlaceholderText(self.labels("aoi_preview_query"))
        page.addWidget(self.example_query)
        self.actions(("aoi_preview_memory",self.preview_memory,False),layout=page)
        page.addStretch()

    def build_sources(self):
        page = self.tab("aoi_sources")
        page.addWidget(label(self.labels("aoi_import_hint"),"muted"))
        self.generalize = CheckBox(self.labels("aoi_generalize"),self.colors)
        page.addWidget(self.generalize)
        # Both default off: a history file is not the user's word until they say it is.
        self.attested = CheckBox(self.labels("aoi_attested"),self.colors)
        page.addWidget(self.attested)
        self.attested_local = CheckBox(self.labels("aoi_attested_local"),self.colors)
        page.addWidget(self.attested_local)
        for key, kind in (("aoi_import_history","legacy"),("aoi_import_file","file"),("aoi_import_dir","directory")):
            page.addWidget(button(self.labels(key),lambda _=False,k=kind:self.select_import(k)))
        self.source = QComboBox()
        self.source.setAccessibleName(self.labels("aoi_sources"))
        page.addWidget(self.source)
        self.actions(("aoi_revoke_source",self.remove_source,False),layout=page)
        page.addWidget(label(self.labels("aoi_example_hint"),"muted"))
        self.template = QComboBox()
        for name in SAFE_EXAMPLE:
            self.template.addItem(self.labels("aoi_example_"+name),name)
        page.addWidget(self.template)
        self.example = QComboBox()
        self.example.setAccessibleName(self.labels("aoi_examples"))
        page.addWidget(self.example)
        self.actions(("aoi_add_example",self.add_example,False),("aoi_delete_example",self.remove_example,False),layout=page)
        page.addStretch()

    def build_semantic(self):
        page = self.tab("aoi_semantic")
        page.addWidget(label(self.labels("aoi_semantic_hint"),"muted"))
        self.cloud_status = label("", "muted")
        page.addWidget(self.cloud_status)
        self.provider = QComboBox()
        self.provider.addItem(self.labels("aoi_pick_model"),None)
        for model in MODELS:
            self.provider.addItem(model,model)
        page.addWidget(self.provider)
        self.budgets = {}
        for key, text, maximum in (("requests","aoi_requests",100),("tokens","aoi_tokens",10000000),
                                   ("cost_limit","aoi_cost",100000000),("input_price","aoi_input_price",100000000),
                                   ("output_price","aoi_output_price",100000000)):
            layout = QVBoxLayout()
            field = QSpinBox()
            field.setRange(0,maximum)
            field.setAccessibleName(self.labels(text))
            layout.addWidget(label(self.labels(text)))
            layout.addWidget(field)
            page.addLayout(layout)
            self.budgets[key] = field
        self.cloud_source = QComboBox()
        self.cloud_source.setAccessibleName(self.labels("aoi_cloud_source"))
        page.addWidget(self.cloud_source)
        self.actions(("aoi_permit_source",lambda:self.permit_source(True),False),
                     ("aoi_block_source",lambda:self.permit_source(False),False),layout=page)
        self.actions(("aoi_semantic_enable",self.authorize,True),
                     ("aoi_semantic_pause",lambda:self.change(self.memory.pause_semantic),False),
                     ("aoi_run_semantic",lambda:self.change(lambda:self.memory.learn_now(semantic=True)),False),
                     layout=page)
        page.addStretch()

    def perform(self, action, on_done=None):
        if self.busy:
            return
        self.busy = True
        self.tabs.setEnabled(False)
        self.status.setText(self.labels("aoi_working"))
        def background():
            try:
                value, failure = action(),False
            except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):
                value, failure = None,True
            self.completed.emit((value,failure,on_done))
        Thread(target=background,name="aoi-settings",daemon=True).start()

    def receive(self, message):
        value,failure,on_done = message
        self.busy = False
        self.tabs.setEnabled(True)
        self.status.setText(self.labels("aoi_failed" if failure else "aoi_ready"))
        if not failure and on_done is not None and self.isVisible():
            on_done(value)

    def change(self, action):
        def update():
            action()
            return self.memory.digest()
        self.perform(update,self.render)

    def render(self, data):
        self.state = data
        policy = data["policy"]
        for key, control in self.flags.items():
            control.setChecked(bool(policy.get(key,DEFAULTS[key])))
        self.retention.setValue(policy.get("retain_days",90))
        self.target.setText(policy.get("target_ai") or "")
        audit = json.loads(policy["last_injection"]) if policy.get("last_injection") else None
        applied = self.labels("aoi_last_injection", **audit) if audit else "—"
        self.summary.setText(self.labels("aoi_audit", rules=len(data["rules"]),tokens=data["tokens"],
                            cost=data["cost"],jobs=data["jobs"],uncertain=data["uncertain"],pending=data["pending"],
                            learned=policy.get("last_learned") or "—",applied=applied))
        selected = self.rule.currentData()
        self.rule.clear()
        self.suppressed.clear()
        self.source.clear()
        self.cloud_source.clear()
        self.example.clear()
        for rule in data["rules"]:
            self.rule.addItem(rule["rule_text"],rule["id"])
        if selected is not None and self.rule.findData(selected)>=0:
            self.rule.setCurrentIndex(self.rule.findData(selected))
        for rule in data["suppressed"]:
            self.suppressed.addItem(rule["normalized_text"],rule["id"])
        self.suppressed.setVisible(bool(data["suppressed"]))
        self.allow_relearn_button.setVisible(bool(data["suppressed"]))
        for i,source in enumerate(data["sources"],1):
            caption=self.labels("aoi_source_row",number=i,count=source["events"],
                                dates=f'{source["oldest"] or "—"} / {source["newest"] or "—"}')
            self.source.addItem(caption,source["namespace"])
            self.cloud_source.addItem(caption + " · " + self.labels(
                "aoi_send_allowed" if source["allow_cloud"] else "aoi_send_blocked"),source["namespace"])
        for shot in data["examples"]:
            self.example.addItem(f'{shot["scope_key"]} · {shot["ideal_output"]}',shot["example_uid"])
        sem = data["semantic"]
        stage = sem.get("recent_status")
        self.cloud_status.setText(self.labels("aoi_cloud_on" if sem.get("enabled") else "aoi_cloud_off")
                                  + (" · " + self.labels("aoi_job_"+stage) if stage else ""))
        self.provider.setCurrentIndex(max(self.provider.findData(sem.get("model_id")),0))
        for form,key in (("requests","request_limit"),("tokens","token_limit"),("cost_limit","cost_limit"),
                         ("input_price","input_price"),("output_price","output_price")):
            self.budgets[form].setValue(sem.get(key,0))
        self.rule_details()

    def rule_details(self, *_):
        row = self.get_rule()
        if row:
            status = "paused" if row["user_paused"] or row["conflict_hold"] else row["status"]
            self.details.setText(self.labels("aoi_rule_state",scope=row["scope_key"],status=self.labels("aoi_state_"+status),
                                              source=self.labels("aoi_source_"+row["source"]),groups=row["groups"],
                                              days=row["days"],opposed=row["opposed"]))
        else:
            self.details.setText(self.labels("aoi_empty"))

    def get_rule(self):
        if not self.state:
            return None
        return next((row for row in self.state["rules"] if row["id"]==self.rule.currentData()),None)

    def save_controls(self):
        values = {key:control.isChecked() for key,control in self.flags.items()}
        values.update(retain_days=self.retention.value(),target_ai=self.target.text().strip() or None)
        self.change(lambda:self.memory.configure(**values))

    def choose_scope(self, *, allow_global=True):
        scenario = self.core.get_scenario() or "development"
        project = self.core.active_prompt_profile()
        names = [self.labels("aoi_this_scenario")]
        scopes = [scope("scenario",scenario)]
        if project:
            names.append(self.labels("aoi_this_project"))
            scopes.append(scope("project",project.id))
        configured_target = self.state["policy"].get("target_ai") if self.state else None
        if configured_target:
            names.append(self.labels("aoi_this_target"))
            scopes.append(scope("target_ai",configured_target))
        if allow_global:
            names.append(self.labels("aoi_global"))
            scopes.append(scope("global"))
        value,ok = QInputDialog.getItem(self,self.labels("aoi_title"),self.labels("aoi_scope"),names,0,False)
        return scopes[names.index(value)] if ok else None

    def edit_rule(self, edit):
        before = self.get_rule() if edit else None
        if edit and not before:
            return
        target = self.choose_scope() if before is None else None
        if not (before or target):
            return
        text,ok = QInputDialog.getText(self,self.labels("aoi_rules"),self.labels("aoi_manual_prompt"),
                                       text=before["rule_text"] if before else "")
        if ok and text.strip():
            identity = before["id"] if before else None
            self.change(lambda:self.memory.rule_edit(text,target,identity))

    def act_rule(self):
        row = self.get_rule()
        operation = self.rule_action.currentData()
        if row and operation:
            if operation in ("delete","forget") and not self.confirm(self,self.labels("aoi_confirm_rule"),"delete"):
                return
            identity = row["id"]
            self.change(lambda:self.memory.rule_action(identity,operation))

    def show_evidence(self):
        row = self.get_rule()
        if not row:
            return
        def display(items):
            dialog = FeatureDialog(self,self.labels,self.colors,"aoi_evidence",580)
            value = "\n\n".join(f'{self.labels("aoi_polarity_"+item["polarity"])} · '
                    f'{item["event_date"] or "—"} · {item["source_origin"]}\n{item["source_excerpt"]}' for item in items)
            dialog.body.addWidget(dialog.plain("aoi_evidence",value or self.labels("aoi_empty"),readonly=True))
            dialog.actions(("close",dialog.reject,False))
            dialog.exec()
        self.perform(lambda:self.memory.evidence_for(row["id"]),display)

    def preview_memory(self):
        text = self.example_query.text().strip()
        if not text:
            return
        scenario = self.core.get_scenario() or "development"
        profile = self.core.active_prompt_profile()
        project = profile.id if profile else None
        def display(snapshot):
            dialog = FeatureDialog(self,self.labels,self.colors,"aoi_preview_memory",555)
            sample = self.labels("aoi_empty")
            if snapshot:
                lines = [item.text for item in snapshot.rules]
                lines.extend(f"{item.text} → {item.output}" for item in snapshot.examples)
                sample = "\n\n".join(lines)
            dialog.body.addWidget(dialog.plain("aoi_preview_memory", sample, readonly=True))
            dialog.actions(("close",dialog.reject,False))
            dialog.exec()
        self.perform(lambda:compile_snapshot(self.memory.store,text,scenario,project),display)

    def allow_relearn(self):
        uid = self.suppressed.currentData()
        if uid:
            self.change(lambda:self.memory.allow_relearn(uid))

    def select_import(self, kind):
        if not self.state or not self.state["policy"].get("enabled"):
            self.status.setText(self.labels("aoi_turn_on"))
            return
        if kind=="legacy":
            path = self.core.HISTORY_PATH
        elif kind=="directory":
            path = QFileDialog.getExistingDirectory(self,self.labels("aoi_import_dir"))
        else:
            path = QFileDialog.getOpenFileName(self,self.labels("aoi_import_file"),filter="JSON (*.json *.jsonl)")[0]
        if not path:
            return
        generalize = self.generalize.isChecked()
        # Unchecked by default: nothing is attributed to the user until they say so.
        attested = kind == "legacy" and self.attested.isChecked()
        local_time = attested and self.attested_local.isChecked()
        profile = self.core.active_prompt_profile()
        project = profile.id if profile else None
        def commit(batch):
            counts = batch.counts
            text = self.labels("aoi_preview",total=counts.get("seen",0),
                               verified=counts.get("human_verified",0),
                               attested=counts.get("user_attested",0),
                               selected=counts.get("user_selected_draft",0),
                               unknown=counts.get("unknown",0),
                               non_human=counts.get("non_human",0),
                               trusted_dates=counts.get("trusted_date",0),
                               missing_dates=counts.get("unknown_date",0),
                               filtered=counts.get("filtered",0))
            if self.confirm(self,text,"aoi_import_file"):
                self.change(lambda:self.memory.import_batch(batch,project,generalize and project is None))
        self.perform(lambda:preview(path,legacy=(kind=="legacy"),attested=attested,local_time=local_time),commit)

    def remove_source(self):
        selected = self.source.currentData()
        if selected and self.confirm(self,self.labels("aoi_confirm_source"),"delete"):
            self.change(lambda:self.memory.revoke(selected))

    def add_example(self):
        target = self.choose_scope()
        template = self.template.currentData()
        if target and template and self.confirm(self,self.labels("aoi_confirm_example",
                                     text=SAFE_EXAMPLE[template][1]),"aoi_add_example"):
            self.change(lambda:self.memory.create_example(template,target,True))

    def remove_example(self):
        uid = self.example.currentData()
        if uid:
            self.change(lambda:self.memory.delete_example(uid))

    def authorize(self):
        values = {key:control.value() for key,control in self.budgets.items()}
        values["model"] = self.provider.currentData()
        if values["model"] and all(values.values()) and self.confirm(
                self,self.labels("aoi_confirm_semantic",provider=values["model"]),"aoi_semantic_enable"):
            self.change(lambda:self.memory.authorize_semantic(**values))
        elif not values["model"] or not all(values.values()):
            self.status.setText(self.labels("aoi_failed"))

    def permit_source(self, allowed):
        namespace = self.cloud_source.currentData()
        if namespace and (not allowed or self.confirm(self,self.labels("aoi_confirm_cloud_source"),"aoi_permit_source")):
            self.change(lambda:self.memory.permit_source(namespace,allowed))

    def export(self):
        path = QFileDialog.getSaveFileName(self,self.labels("aoi_export"),"aoi-rules.json","JSON (*.json)")[0]
        if path:
            self.perform(lambda:self.memory.export(path))

    def backup(self):
        path = QFileDialog.getSaveFileName(self,self.labels("aoi_backup"),"aoi-backup.db","SQLite (*.db)")[0]
        if path:
            self.perform(lambda:self.memory.store.backup(path))

    def clear(self):
        if self.confirm(self,self.labels("aoi_confirm_clear"),"aoi_clear"):
            self.change(self.memory.clear)
