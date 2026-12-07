"""Independent Windows preview. The child runs the production Qt entry with a memory-only fixture."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
DRAFT="请审阅这份示例项目说明，并给出可以直接执行的改进建议。"
RESULT="帮我检查当前项目，找出可以改进的地方，并给出清晰、可执行的优化建议。"
MARKER=".overlay-fidelity-preview"


def worker(folder,owner,observe=False):
    if not (folder/MARKER).is_file():raise ValueError("Expected an isolated preview profile")
    for k in tuple(os.environ):
        if k.startswith("PROMPT_OPT_"):del os.environ[k]
    for k,name in dict(CONFIG="config.json",LOG="runs.log",HISTORY="history.jsonl",STATS="stats.json",CACHE="cache.json",
                       STYLE="style.md",KEY_FILE="unused-go",GEMINI_KEY_FILE="unused-gemini").items():
        os.environ["PROMPT_OPT_"+k]=str(folder/name)
    os.environ.update(PROMPT_OPT_UI="qt",CODEX_SESSIONS=str(folder/"codex"),DSH_SESSIONS=str(folder/"dsh"))
    def audit(event,args):
        if event in {"socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"}:
            raise RuntimeError("Offline preview")
    sys.addaudithook(audit)
    sys.path.insert(0,str(ROOT/"src"))
    import prompt_optimizer_clipboard as core
    from model_client import Result, Usage
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from ui.qt.runtime import QtRuntime
    from ui.qt.windows import to_native

    class Store:
        def __init__(self):self.values={}
        def read(self,k):return self.values.get(k)
        def write(self,k,v):self.values[k]=v;return True
    core.credentials.store=Store()
    core.credentials.legacy_paths={}
    def denied(*a,**kw):raise RuntimeError("Offline preview")
    def stream(system,draft,*,on_delta=None,**kw):
        text=RESULT if kw.get("task") not in ("refine","more_complete") else "请按优先级列出具体改进建议，并说明每项建议的验证方式。"
        if on_delta:on_delta(text[:13]);time.sleep(.12);on_delta(text[13:])
        return Result(text,Usage(),0,None,.12,0)
    core._warmup=lambda:None
    core._call_model_stream=stream
    core._call_model=core._model_client.open_request=core.test_provider_connection=core.benchmark_many=denied
    core.MOUSE_SIDE_BUTTON="off"
    core.SHOW_ON_START=False
    core.start_mouse_hook=lambda:False
    original_register=core._register_input
    def register():
        bindings = ((ord("P"),ord("O"),ord("I")),(0x78,0x79,0x7a),(0x75,0x76,0x77))
        for p,o,i in bindings:
            core.VK_P,core.VK_O,core.VK_I=p,o,i
            if original_register():
                (folder/"shortcut").write_text(core.optimize_shortcut(),encoding="ascii")
                return True
        return False
    core._register_input=register
    alive=ctypes.windll.kernel32.OpenProcess(0x100000,False,owner)
    if not alive:return 1
    original=QtRuntime.__init__
    def attach(self,c):
        original(self,c)
        def tick():
            if (folder/"quit").exists() or ctypes.windll.kernel32.WaitForSingleObject(alive,0)==0:
                QApplication.quit();return
            state = dict(ready=bool(core.get_scenario()), capsule_enabled=core.CHIP_ENABLED)
            if observe:
                state.update(native_state(self))
            if state!=getattr(self,"observed",None):
                tmp=folder/"state.tmp";tmp.write_text(json.dumps(state),encoding="utf-8")
                try:tmp.replace(folder/"state.json")
                except PermissionError:return
                self.observed=state

        def native_state(runtime):
            picker = runtime.picker
            wizard = runtime.onboarding
            capsule = runtime.capsule
            def point(v):
                return to_native(v.mapToGlobal(v.rect().center()),v.screen()) if v.isVisible() else None
            state = dict(onboarding=bool(wizard and wizard.isVisible()), picker=None,
                         toast=bool(runtime.toast and runtime.toast.isVisible()),
                         optimize=point(capsule.segments["optimize"]) if capsule else None)
            if state["onboarding"]:
                state.update(wizard_hwnd=int(wizard.winId()), writing=point(wizard.group.buttons()[3]),
                             next=point(wizard.start), compact=point(wizard.mode_buttons["compact"]),
                             finish=point(wizard.finish))
            if picker and picker.isVisible():
                card=picker.cards[picker.current]
                state.update(picker=int(picker.winId()), mode=picker.mode, complete=card.complete,
                             target=runtime.target, passive=picker.passive,
                             feedback_focus=picker.feedback.hasFocus(), feedback=picker.feedback.toPlainText(),
                             adjust=point(card.inline_adjust),
                             replace=point(picker.adjust_replace if picker.mode=="adjust" else card.replace))
            return state
        self.preview_clock=QTimer(self);self.preview_clock.timeout.connect(tick);self.preview_clock.start(60)
    QtRuntime.__init__=attach
    try:return core.main()
    finally:ctypes.windll.kernel32.CloseHandle(alive)


def start(folder, *, observe=False):
    (folder/MARKER).touch()
    command=[sys.executable,str(Path(__file__).resolve()),"--worker",str(folder),"--owner",str(os.getpid())]
    if observe:command.append("--observe")
    return subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)


def stop(child,folder):
    (folder/"quit").touch()
    try:child.wait(5)
    except subprocess.TimeoutExpired:
        child.terminate();child.wait()


def preview():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QLabel,QPlainTextEdit,QVBoxLayout,QWidget
    app=QApplication([])
    with tempfile.TemporaryDirectory(prefix="prompt-overlay-glass-") as temp:
        folder=Path(temp)
        window=QWidget();window.setWindowTitle("Prompt Optimizer · 离线玻璃预览")
        layout=QVBoxLayout(window)
        hint=QLabel("先选一个场景，再点「下一步 · 选择浮窗模式」。")
        hint.setWordWrap(True)
        editor=QPlainTextEdit(DRAFT);editor.setAccessibleName("合成示例文字")
        layout.addWidget(hint);layout.addWidget(editor);window.resize(520,195);window.show()
        child=start(folder)
        was_ready = False
        def update():
            nonlocal was_ready
            if child.poll() is not None:
                hint.setText("离线进程已退出。请关闭本窗口后重新打开。");timer.stop();return
            try:
                state = json.loads((folder/"state.json").read_text(encoding="utf-8"))
                key = (folder/"shortcut").read_text(encoding="ascii")
            except (OSError, ValueError):
                return
            if not state.get("ready"):
                return
            guidance = f"设置完成。选中下方文字后按 {key}。"
            if state.get("capsule_enabled"):
                guidance += "\n也可以点一下下方输入框，鼠标停留片刻后点击悬浮胶囊的「优化」。"
            guidance += "\n关闭这个窗口即可结束离线试用。"
            if hint.text() != guidance:
                hint.setText(guidance)
            if not was_ready:
                was_ready = True
                window.alert(0)
        timer=QTimer(window);timer.timeout.connect(update);timer.start(250)
        try:return app.exec()
        finally:stop(child,folder)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--worker",type=Path);parser.add_argument("--owner",type=int)
    parser.add_argument("--observe",action="store_true");a=parser.parse_args()
    raise SystemExit(worker(a.worker,a.owner,a.observe) if a.worker else preview())
