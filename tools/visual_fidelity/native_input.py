"""Exercise the local preview from a second process using the existing guarded Win32 acceptance harness."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from PySide6.QtWidgets import QWidget
from preview import ROOT, RESULT, start, stop


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--harness",required=True,type=Path);ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    sys.path.insert(0,str(args.harness))
    from live_acceptance import LiveQA,DRAFT
    import winio as io
    with tempfile.TemporaryDirectory(prefix="optical-native-edit-") as temp:
        path=Path(temp)
        qa=LiveQA(ROOT,path)
        owner=QWidget()
        backup=io.ClipboardBackup(int(owner.winId()))
        results={}
        def state():
            try:return json.loads((path/"state.json").read_text(encoding="utf-8"))
            except (OSError,ValueError):return {}
        def wait_for(test,message,seconds=6):
            qa.until(test,message,seconds)
        def open_candidate():
            qa.close_old_picker()
            io.set_text(qa.a,DRAFT);qa.select(qa.a)
            assert io.foreground()==int(qa.editor.winId())
            io.set_cursor(*io.center(qa.a))
            key = (path/"shortcut").read_text(encoding="ascii").rsplit("+",1)[-1]
            io.key(0x11,0x10,0x12,0x6f+int(key[1:]) if key.startswith("F") else ord(key))
            wait_for(lambda:state().get("complete"),"No offline candidate from preview shortcut")
            assert state()["target"]==[int(qa.editor.winId()),qa.a]
            assert state()["passive"] and io.foreground()==int(qa.editor.winId())
        try:
            (path/"config.json").write_text(json.dumps(dict(language="zh-CN",scenario="development",
              theme="dark",candidates=1,slot_models=["opencode:gpt-6-luna"],cache_enabled=False)),encoding="utf-8")
            qa.start_editors()
            qa.child=start(path,observe=True)
            wait_for(lambda:(path/"shortcut").is_file(),"Preview did not register isolated shortcut")
            open_candidate()
            # Register the actual native Qt process (not the venv launcher shim).
            native_pid=io.process_of(state()["picker"])
            qa.pids.add(native_pid)
            results["passive_external_selection"]="PASS"
            hwnd=state()["picker"];rect=io.w.RECT();io.get_rect(hwnd,ctypes.byref(rect))
            lp=((rect.top+2)&0xffff)<<16|((rect.left+2)&0xffff)
            assert io.send_message(hwnd,0x84,0,lp)==-1
            results["transparent_outer_margin_WM_NCHITTEST"]="PASS"
            io.click(state()["adjust"],{native_pid})
            wait_for(lambda:state().get("mode")=="adjust" and state().get("feedback_focus"),"Native feedback did not take focus")
            assert io.foreground()==state()["picker"]
            io.deliver([io.Input(1,io.Variant(key=io.Key(scan=ord("r"),flags=f))) for f in (4,6)])
            wait_for(lambda:state().get("feedback")=="r","No native feedback text")
            io.click(state()["replace"],{native_pid})
            wait_for(lambda:qa.read(qa.a)==RESULT,"Completed candidate was not pasted in the intended edit")
            assert io.foreground()==int(qa.editor.winId())
            results["active_feedback_focus_recovery_and_explicit_replace"]="PASS"
            wait_for(lambda:not state().get("picker"),"Picker did not close")
            open_candidate()
            qa.select(qa.a,0,11)
            io.click(state()["replace"],{native_pid})
            wait_for(lambda:io.clipboard_text(int(owner.winId()))==RESULT and not state().get("picker"),
                     "Changed selection did not fall back to copy")
            assert qa.read(qa.a)==DRAFT
            results["changed_selection_copy_only"]="PASS"
        except Exception as exc:
            results["runner"]="FAIL "+str(exc);raise
        finally:
            if qa.child:stop(qa.child,path)
            results["clipboard"]=backup.restore(qa.pids,{DRAFT,DRAFT[:11],RESULT,""})
            if io.foreground() in (int(qa.editor.winId()),int(qa.other.winId())):
                if qa.old_foreground:io.activate(qa.old_foreground)
                io.set_cursor(qa.old_cursor.x,qa.old_cursor.y)
            qa.other.close();qa.editor.close();owner.close()
            args.out.write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
            print(results)
if __name__=="__main__":main()
