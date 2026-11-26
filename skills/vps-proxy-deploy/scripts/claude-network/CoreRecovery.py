"""Reopen the installed FlClash GUI as the desktop user after a verified crash."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import os
import subprocess
import time
import winreg
from FlClashPolicy import APP, write_file

GUI=Path(r"E:\Apps\FlClash\FlClash.exe")


def still_uses_flclash():
    key=r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as settings:
        return winreg.QueryValueEx(settings,"ProxyEnable")[0]==1 and winreg.QueryValueEx(settings,"ProxyServer")[0].lower() in ("127.0.0.1:7890","localhost:7890")


def recover(logs,mixed_port_listening):
    faults=[p for p in logs.glob("flclash*.exe.fault.json") if 4<time.time()-p.stat().st_mtime<150]
    if not faults: return "no-recent-crash"
    latest=max(faults,key=lambda p:p.stat().st_mtime)
    fault=json.loads(latest.read_text())
    if not fault.get("exitStatus") or not still_uses_flclash(): return "system-proxy-released"
    record=APP/"last-recovery.json"
    last=json.loads(record.read_text()) if record.exists() else {}
    if last.get("fault")==fault["utc"] or time.time()-last.get("epoch",0)<90: return "already-attempted"
    if mixed_port_listening(): return "listener-present"
    tasklist=Path(os.environ["WINDIR"])/"System32"/"tasklist.exe"
    result=subprocess.run([str(tasklist),"/FI","IMAGENAME eq FlClash.exe","/FO","CSV","/NH"],
                          capture_output=True,timeout=4,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode: return "process-inventory-unavailable"
    if any(row and row[0].lower()=="flclash.exe" for row in csv.reader(result.stdout.decode("mbcs","replace").splitlines())):
        return "waiting-for-gui"
    entry={"fault":fault["utc"],"utc":datetime.now(timezone.utc).isoformat(),"epoch":time.time(),"status":"attempted"}
    write_file(record,json.dumps(entry).encode())
    startup=subprocess.STARTUPINFO()
    startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
    subprocess.Popen([str(GUI)],cwd=GUI.parent,startupinfo=startup,creationflags=subprocess.CREATE_NO_WINDOW)
    return "relaunch-requested"
