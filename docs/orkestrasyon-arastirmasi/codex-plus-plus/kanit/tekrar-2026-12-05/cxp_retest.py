"""Trace the process tree during the real Codex++ serial CLI retest."""
import argparse
import ctypes
from ctypes import wintypes as w
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from threading import Event, Thread

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize",w.DWORD),("cntUsage",w.DWORD),("th32ProcessID",w.DWORD),
        ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",w.DWORD),
        ("cntThreads",w.DWORD),("th32ParentProcessID",w.DWORD),
        ("pcPriClassBase",w.LONG),("dwFlags",w.DWORD),("szExeFile",w.WCHAR*260),
    ]

kernel=ctypes.WinDLL("kernel32",use_last_error=True)
kernel.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD]
kernel.CreateToolhelp32Snapshot.restype=w.HANDLE
for fn in (kernel.Process32FirstW,kernel.Process32NextW):
    fn.argtypes=[w.HANDLE,ctypes.POINTER(PROCESSENTRY32W)]
    fn.restype=w.BOOL
kernel.CloseHandle.argtypes=[w.HANDLE]

def who_is_running():
    handle=kernel.CreateToolhelp32Snapshot(2,0)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    data={}
    row=PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
    try:
        ok=kernel.Process32FirstW(handle,ctypes.byref(row))
        while ok:
            data[row.th32ProcessID]=(row.th32ParentProcessID,row.szExeFile)
            ok=kernel.Process32NextW(handle,ctypes.byref(row))
        return data
    finally:
        kernel.CloseHandle(handle)

def watch(root_pid,done,observations):
    seen={root_pid}
    active={}
    while True:
        snapshot=who_is_running()
        count=-1
        while len(seen)!=count:
            count=len(seen)
            seen.update(pid for pid,(parent,_) in snapshot.items() if parent in seen)
        new_active={pid:snapshot[pid] for pid in seen if pid in snapshot}
        when=datetime.now(timezone.utc).isoformat()
        for state, differences, source in (
            ("present",new_active.keys()-active.keys(),new_active),
            ("gone",active.keys()-new_active.keys(),active),
        ):
            for pid in sorted(differences):
                parent, image=source[pid]
                observations.append(dict(pid=pid, parent_pid=parent, image=image, event=state, time=when))
        active=new_active
        if done.wait(.25):
            return

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("harness",type=Path)
    p.add_argument("executable",type=Path)
    p.add_argument("codex",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("--model",required=True)
    p.add_argument("--slots",type=int,choices=(1,2),default=1)
    args=p.parse_args()
    sys.path.insert(0,str(args.harness))
    import live_cli as live
    observations=[]
    class Traced(live.SignedInMcp):
        def __enter__(self):
            result=super().__enter__()
            self.done=Event()
            self.trace=Thread(target=watch,args=(self.proc.pid,self.done,observations),daemon=True)
            self.trace.start()
            return result
        def __exit__(self,*exc):
            try:
                return super().__exit__(*exc)
            finally:
                self.done.set()
                self.trace.join(2)
    live.SignedInMcp=Traced
    args.work.mkdir()
    try:
        payload=live.run_arm(args.executable,args.codex,args.work,args.slots,170,args.model)
        (args.work/f"result-{args.slots}.json").write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8")
        print({key:row["status"] for key,row in payload["final"].items()})
    finally:
        (args.work/"process-trace.json").write_text(json.dumps(observations,indent=2)+"\n",encoding="utf-8")
if __name__ == "__main__":
    main()

