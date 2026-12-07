"""Open the delivered CMD, identify its own editor and onboarding HWNDs, then close only that editor."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import time
import psutil

ROOT=Path(__file__).resolve().parents[2]
u=ctypes.windll.user32
enumerate_window=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
EDITOR="Prompt Optimizer · 离线玻璃预览"


def windows():
    found={}
    def visit(hwnd,_):
        if u.IsWindowVisible(hwnd):
            buf=ctypes.create_unicode_buffer(128);u.GetWindowTextW(hwnd,buf,len(buf))
            if buf.value in (EDITOR,"Prompt Optimizer 2.1"):
                pid=wintypes.DWORD();u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
                found[hwnd]=(pid.value,buf.value)
        return True
    u.EnumWindows(enumerate_window(visit),0)
    return found


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    before=set(windows());editor=None;child=None;folder=None
    subprocess.run([os.environ["ComSpec"],"/d","/c","Offline-Glass-Preview.cmd"],cwd=ROOT,check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            current={h:v for h,v in windows().items() if h not in before}
            for h,(pid,name) in current.items():
                if name==EDITOR:
                    proc=psutil.Process(pid)
                    if any(Path(s).name=="preview.py" for s in proc.cmdline()):
                        editor=h;children=proc.children(recursive=True)
                        ids={p.pid for p in children}
                        for _,(p,title) in current.items():
                            if title=="Prompt Optimizer 2.1" and p in ids:
                                child=psutil.Process(p)
                                cmd=child.cmdline()
                                folder=Path(cmd[cmd.index("--worker")+1])
                                break
            if folder and (folder/"shortcut").exists():break
            time.sleep(.15)
        assert editor and child and folder and (folder/".overlay-fidelity-preview").is_file()
        cfg=folder/"config.json"
        assert not cfg.exists() or json.loads(cfg.read_text(encoding="utf-8"))=={}
        key=(folder/"shortcut").read_text("ascii")
    finally:
        if editor:u.PostMessageW(editor,0x10,0,0)
    child.wait(timeout=9)
    for _ in range(30):
        if not folder.exists():break
        time.sleep(.1)
    assert not folder.exists()
    a.out.write_text(json.dumps(dict(entry="Offline-Glass-Preview.cmd",fresh_onboarding="PASS",shortcut=key,
                         worker_exit="PASS",temporary_profile_removed="PASS"),indent=2)+"\n",encoding="utf-8")
    print("PASS fresh CMD launch, native visible onboarding, isolated hotkey, temporary profile cleanup")
if __name__=="__main__":main()
