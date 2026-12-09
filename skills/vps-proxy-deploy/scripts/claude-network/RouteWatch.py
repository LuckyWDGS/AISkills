"""Local FlClash route sampling and automatic binding of ordinary profiles."""
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import struct
import time
import urllib.parse
import sqlite3
import subprocess
import sys
from FlClashPolicy import APP, DOMAINS, GROUP, ROOT, run, write_file
from LocalDns import DnsBridge
from Report import render
from CoreRecovery import recover
from CoreLog import CoreLog, matches_domain

LOGS = APP / "Logs"
HOST_LOGS = Path(os.environ["ProgramFiles"]) / "ClaudeNetworkGuard" / "Logs"
CORE = Path(r"E:\Apps\FlClash\FlClashCore.exe")
PORT = 9090
api = ct.WinDLL("kernel32", use_last_error=True)
api.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
api.OpenProcess.restype = wt.HANDLE
api.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
api.WaitForSingleObject.restype = wt.DWORD
api.CloseHandle.argtypes = [wt.HANDLE]
table = ct.WinDLL("iphlpapi").GetExtendedTcpTable
table.argtypes = [ct.c_void_p,ct.POINTER(wt.ULONG),wt.BOOL,wt.ULONG,wt.ULONG,wt.ULONG]

class UnicodeString(ct.Structure):
    _fields_=[("length", wt.USHORT),("maximum",wt.USHORT),("pointer",ct.c_void_p)]

class ProcessImage(ct.Structure):
    _fields_=[("pid",ct.c_void_p),("name",UnicodeString)]


def is_core(pid):
    device=ct.create_unicode_buffer(32760)
    image=ct.create_unicode_buffer(32760)
    if not api.QueryDosDeviceW(CORE.drive,device,len(device)): return False
    query=ProcessImage(pid,UnicodeString(0,ct.sizeof(image),ct.addressof(image)))
    returned=wt.ULONG()
    # SystemProcessIdInformation can return the kernel image name of the service
    # without opening a process handle under the observer's limited account.
    status=ct.windll.ntdll.NtQuerySystemInformation(88,ct.byref(query),ct.sizeof(query),ct.byref(returned))
    expected=device.value+str(CORE)[len(CORE.drive):]
    return status==0 and image.value.casefold()==expected.casefold()


def tcp_rows():
    size=wt.ULONG()
    table(None,ct.byref(size),False,socket.AF_INET,5,0)
    data=ct.create_string_buffer(size.value+65536)
    size.value=len(data)
    if table(data,ct.byref(size),False,socket.AF_INET,5,0):
        raise OSError("TCP owner table unavailable")
    return struct.iter_unpack("<6I",data.raw[4:4+24*struct.unpack_from("<I",data)[0]])


def mixed_port_listening():
    return any(state==2 and socket.ntohs(port&65535)==7890 for state,_,port,_,_,_ in tcp_rows())


def check_peer(client_port, server_port=PORT):
    """Verify the owner of this exact TCP socket before sharing the local API token."""
    ip=struct.unpack("<I", socket.inet_aton("127.0.0.1"))[0]
    for row in tcp_rows():
        state, local, port, remote, other, pid=row
        if (state,local,socket.ntohs(port&65535),remote,socket.ntohs(other&65535))!=(5,ip,server_port,ip,client_port):
            continue
        if is_core(pid): return
    raise OSError("Could not verify the FlClash controller process")


@contextmanager
def open_response(path, method="GET", body=None, streaming=False):
    cfg=json.loads(json.loads((ROOT/"shared_preferences.json").read_text("utf-8-sig"))["flutter.config"])["patchClashConfig"]
    token=cfg.get("secret","")
    if cfg.get("external-controller")!="127.0.0.1:9090" or len(token)<32:
        raise ValueError("Authenticated local controller unavailable")
    client=http.client.HTTPConnection("127.0.0.1",PORT,timeout=2)
    try:
        client.connect()
        check_peer(client.sock.getsockname()[1])
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"}
        client.request(method,path,body=json.dumps(body) if body else None,headers=headers)
        # Debug streams can be quiet for long periods. A core shutdown closes the socket.
        if streaming: client.sock.settimeout(None)
        with client.getresponse() as reply:
            if reply.status not in (200,204):
                raise ValueError("Local controller HTTP "+str(reply.status))
            yield reply
    finally:
        client.close()


def request(path, method="GET", body=None):
    with open_response(path,method,body) as reply:
        payload=reply.read(8*1024*1024)
        return json.loads(payload) if payload else None


def utc():
    return datetime.now(timezone.utc).isoformat()


def inventory(name):
    path=HOST_LOGS/name
    if not path.exists() or time.time()-path.stat().st_mtime>180:
        return {}
    return json.loads(path.read_text("utf-8-sig"))

class HostFlows:
    """Correlate the ETW source socket with FlClash when its metadata omits a child PID."""
    def __init__(self):
        self.file=None
        self.position=0
        self.sockets={}

    def refresh(self):
        now=time.time()
        self.sockets={key:row for key,row in self.sockets.items() if now-row[0]<10}
        path=HOST_LOGS/("traffic-"+datetime.now(timezone.utc).date().isoformat()+".jsonl")
        if not path.is_file(): return
        size=path.stat().st_size
        with path.open("rb") as stream:
            if self.file!=path or self.position>size:
                self.position=max(0,size-65536)
                stream.seek(self.position)
                if self.position: stream.readline()
                self.file=path
            else: stream.seek(self.position)
            for line in stream:
                if not line.endswith(b"\n"): break
                self.position=stream.tell()
                try:
                    row=json.loads(line)
                    if row.get("kind")!="outbound": continue
                    stamp=datetime.fromisoformat(row["time"]).timestamp()
                    if now-stamp>=10: continue
                    f=row["data"]["flow"]
                    self.sockets[(f["Proto"],f["Local"],str(f["LocalPort"]))]=(stamp,f)
                except (ValueError,KeyError): continue

    def match(self,m):
        row=self.sockets.get((m.get("network"),m.get("sourceIP"),str(m.get("sourcePort"))))
        if not row: return None
        f=row[1]
        if ipaddress.ip_address(f["Remote"]).is_loopback:
            inbound=m.get("inboundPort") or {"Claude-Desktop-Local":17891,"DEFAULT-MIXED":7890}.get(m.get("inboundName"))
            if f["Port"] in (17891,7890) and str(inbound)==str(f["Port"]): return f
        elif str(f["Port"])==str(m.get("destinationPort")) and f["Remote"]==m.get("destinationIP"):
            return f
        return None


def record(connection, selected, guests, pids, host_flows, domains=DOMAINS):
    m=connection.get("metadata") or {}
    host=(m.get("host") or m.get("sniffHost") or "").lower().rstrip(".")
    process=(m.get("processPath") or "").lower().replace("/","\\")
    source=m.get("sourceIP")
    linked=host_flows.match(m)
    if linked:
        owner=linked["Owner"]+"/socket"
        process=linked["Name"]
    elif "\\windowsapps\\anthropicpbc.claude_" in process and "__fnn82j28hfe8t\\app\\" in process:
        owner="claude-package"
    elif str(m.get("processID") or m.get("pid") or "") in pids:
        owner="tracked-host-process"
    elif source in guests:
        owner="guest-address"
    elif m.get("inboundName")=="Claude-Desktop-Local":
        owner="dedicated-local-proxy"
    elif matches_domain(host,domains):
        owner="ai-domain"
    else:
        return None
    chain=connection.get("chains") or []
    if "DIRECT" in chain: outcome="DIRECT"
    elif "REJECT" in chain or "REJECT-DROP" in chain: outcome="REJECT"
    elif selected and selected!="REJECT" and selected in chain: outcome="selected-node"
    else: outcome="unverified"
    return dict(time=utc(),owner=owner,outcome=outcome,protocol=m.get("network"),
                local=source,localPort=m.get("sourcePort"),destination=m.get("destinationIP"),
                port=m.get("destinationPort"),domain=host[:254],rule=connection.get("rule"),
                inbound=m.get("inboundName"),process=Path(process).name,
                pid=linked["Pid"] if linked else m.get("processID") or m.get("pid"))


def append(row, prefix="routes"):
    today=datetime.now(timezone.utc).date().isoformat()
    p=LOGS/(prefix+"-"+today+".jsonl")
    if p.exists() and p.stat().st_size>=8*1024*1024:
        os.replace(p,p.with_suffix(".jsonl.1"))
    with p.open("a",encoding="utf-8") as f:
        f.write(json.dumps(row,ensure_ascii=False)+"\n")


def sample(connections, selected, guests, pids, sockets, domains, pending, seen):
    now=time.monotonic()
    current={item["id"] for item in connections}
    for item in connections:
        cid=item["id"]
        if cid in seen:
            continue
        if cid in pending:
            at,observed,_,choice=pending[cid]
            pending[cid]=(at,observed,item,choice)
            continue
        if len(pending)>=2048:
            row=record(item,selected,guests,pids,sockets,domains)
            if row:
                append(row)
                seen.add(cid)
            continue
        pending[cid]=(now,utc(),item,selected)
    for cid,(at,observed,item,choice) in list(pending.items()):
        row=record(item,choice,guests,pids,sockets,domains)
        # ETW flushes every two seconds, often after a short connection closes.
        if now-at<8 and (not row or row["owner"] in ("ai-domain","dedicated-local-proxy")):
            continue
        if row:
            row["time"]=observed
            append(row)
        seen.add(cid)
        del pending[cid]
    seen.intersection_update(current)


def watch(launcher):
    LOGS.mkdir(parents=True,exist_ok=True)
    events=CoreLog()
    dns=DnsBridge(DOMAINS,check_peer,events.add)
    dns.start()
    events.start(open_response,dns.suffixes)
    seen=set()
    pending={}
    sockets=HostFlows()
    tick=0
    history=None
    selected=None
    last_health=None
    guests=set()
    pids=set()
    while True:
        if tick%60==0 and (history is None or history.poll() is not None):
            helper=Path(__file__).with_name("History.py")
            if helper.is_file():
                try:
                    history=subprocess.Popen([sys.executable,"-B",str(helper),"--parent",str(os.getpid())],
                        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                except OSError:
                    pass
        state={"utc":utc(),"monitorPid":os.getpid(),"localDns":dns.state,
               "coreLog":events.state,"observationDrops":events.dropped}
        try:
            if tick%60==0:
                run()
                for pattern in ("routes-*.jsonl*","observations-*.jsonl*"):
                    for f in LOGS.glob(pattern):
                        if time.time()-f.stat().st_mtime>7*86400: f.unlink()
            group=request("/proxies/"+urllib.parse.quote(GROUP))
            selected=group.get("now")
            state["selection"]="reject" if selected=="REJECT" else "node" if selected in group.get("all",[]) else "unknown"
            if "DIRECT" in group.get("all",[]): state["selection"]="direct-option-present"
            guest=inventory("guest-state.json")
            state["guest"]=guest.get("states",["unknown"])
            guests=set(guest.get("addresses",[]))
            pids={str(x) for x in inventory("status.json").get("trackedPids",[])}
            sockets.refresh()
            sample(request("/connections").get("connections") or [],selected,guests,pids,
                   sockets,dns.suffixes,pending,seen)
            state["controller"]="ready"
        except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, http.client.HTTPException) as err:
            state["controller"]="unavailable"
            state["reason"]=type(err).__name__
            seen.clear()
            if pending:
                try:
                    sockets.refresh()
                    sample([],selected,guests,pids,sockets,dns.suffixes,pending,seen)
                except (OSError,ValueError):
                    pass
            if tick%3==0:
                try: state["recovery"]=recover(HOST_LOGS,mixed_port_listening)
                except (OSError,ValueError,subprocess.SubprocessError) as error: state["recovery"]=type(error).__name__
        health={k:state.get(k) for k in ("controller","selection","localDns","coreLog","guest")}
        if health!=last_health:
            events.add("monitor-state",**health)
            last_health=health
        events.drain(append)
        if tick%5==0: write_file(LOGS/"route-status.json",json.dumps(state).encode())
        if tick%15==0:
            try: render(state,HOST_LOGS,LOGS)
            except (OSError,ValueError,KeyError): pass
        tick+=1
        # Task Scheduler can stop the PowerShell launcher without killing us.
        if api.WaitForSingleObject(launcher, 1000) != 258:  # WAIT_TIMEOUT
            return


if __name__=="__main__":
    launcher = api.OpenProcess(0x00100000, False, os.getppid())  # SYNCHRONIZE
    if not launcher:
        raise ct.WinError(ct.get_last_error())
    try:
        watch(launcher)
    finally:
        api.CloseHandle(launcher)
