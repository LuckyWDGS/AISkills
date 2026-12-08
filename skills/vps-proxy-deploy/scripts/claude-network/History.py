"""Build a seven-day local audit from the existing host and FlClash journals."""
import argparse
import ctypes
from ctypes import wintypes
from collections import Counter
from datetime import date, datetime, timedelta
from functools import lru_cache
import http.client
import ipaddress
import json
import msvcrt
import os
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import time
from urllib.parse import quote

from FlClashPolicy import APP, write_file
from Report import table
from GuestNetwork import wsl_networks, wsl_source

HOST = Path(os.environ["ProgramFiles"]) / "ClaudeNetworkGuard" / "Logs"
LOCAL = APP / "Logs"
JOURNAL = re.compile(r"(traffic(?:-guest-nat)?|routes|observations)-(\d{4}-\d\d-\d\d)\.jsonl(?:\.\d+)?$")
STAMP = re.compile(r"(\.\d{6})\d+|\.(\d{1,5})(?=[+-]|$)")
WSL_HOST = {"wsl.exe", "wslhost.exe", "wslrelay.exe", "vmmemwsl"}


def instant(value):
    # Windows ETW timestamps use seven fractional digits. Python 3.10 accepts 3 or 6.
    text = str(value).replace("Z", "+00:00")
    text = STAMP.sub(lambda m: m[1] or "." + m[2].ljust(6, "0"), text)
    return datetime.fromisoformat(text).timestamp()


@lru_cache(maxsize=4096)
def address(value):
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return "域名" if value else "目标未知"
    if ip.is_loopback:
        return "本机回环"
    if ip.is_multicast:
        return "组播"
    return "公网" if ip.is_global else "内网或保留地址"


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cursor(file TEXT PRIMARY KEY, pos INTEGER, date TEXT);
        CREATE TABLE IF NOT EXISTS tally(day TEXT, kind TEXT, actor TEXT, target TEXT, result TEXT,
          n INTEGER, PRIMARY KEY(day,kind,actor,target,result)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS socket(day TEXT, ts REAL, side TEXT, pid TEXT, proto TEXT,
          src TEXT, sport TEXT, dst TEXT, port TEXT, actor TEXT, result TEXT);
        CREATE INDEX IF NOT EXISTS socket_match ON socket(side,pid,proto,src,sport,port,ts);
        CREATE TABLE IF NOT EXISTS pulse(minute INTEGER PRIMARY KEY, day TEXT, win TEXT, route TEXT,
          controller TEXT, core TEXT, dns TEXT, lost INTEGER, errors INTEGER, drops INTEGER,
          host_session TEXT, route_session TEXT);
        CREATE TABLE IF NOT EXISTS wsl_route(id TEXT PRIMARY KEY, day TEXT, result TEXT);
    """)


def snapshot(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def fresh(record, now):
    try:
        return "正常" if -5 <= now - instant(record["utc"]) < 45 else "过期"
    except (KeyError, ValueError):
        return "缺失"


def heartbeat(db, now, host=HOST, local=LOCAL):
    win = snapshot(host / "status.json")
    route = snapshot(local / "route-status.json")
    db.execute("INSERT OR REPLACE INTO pulse VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
        int(now // 60), str(datetime.fromtimestamp(now).date()), fresh(win,now), fresh(route,now),
        route.get("controller"), route.get("coreLog"), route.get("localDns"), win.get("eventsLost"),
        win.get("decodeErrors"), route.get("observationDrops"), win.get("started"), route.get("monitorPid")))


def basename(value):
    return PureWindowsPath(value or "").name.lower() or "归属未知"


def observe_wsl(db, day):
    host, nets = wsl_networks()
    if not nets:
        return "当前未发现可独立识别的 WSL 虚拟网段"
    from RouteWatch import request, GROUP
    group = request("/proxies/" + quote(GROUP,safe=""))
    selected = group.get("now")
    for conn in request("/connections").get("connections") or []:
        meta = conn.get("metadata") or {}
        if not wsl_source(meta.get("sourceIP"),host,nets):
            continue
        chain = conn.get("chains") or []
        if "DIRECT" in chain:
            result = "DIRECT"
        elif "REJECT" in chain or "REJECT-DROP" in chain:
            result = "REJECT"
        elif selected and selected in chain:
            result = "selected-node"
        else:
            result = "unverified"
        db.execute("INSERT OR IGNORE INTO wsl_route VALUES (?,?,?)",(conn["id"],day,result))
    return "已采样 WSL 虚拟网段的活动连接"


def open_journal(path):
    # Permit the monitor to append and rotate its files while history is being read.
    api = ctypes.WinDLL("kernel32",use_last_error=True)
    api.CreateFileW.argtypes = (wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                                wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE)
    api.CreateFileW.restype = wintypes.HANDLE
    handle = api.CreateFileW(str(path),0x80000000,7,None,3,0x80,None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY | os.O_BINARY),"rb")


def capture(row, stream, ts, day, counts, sockets):
    def add(kind, actor, target="", result=""):
        counts[day,kind,str(actor),str(target),str(result)] += 1

    kind = row.get("kind")
    data = row.get("data") or {}
    if stream == "routes":
        proc = basename(row.get("process"))
        target = row.get("domain") or row.get("destination") or ""
        outcome = row.get("outcome") or "unverified"
        owner = row.get("owner") or "未知"
        add("route", proc, owner, outcome)
        domain = str(row.get("domain") or "").lower().rstrip(".")
        if any(domain==s or domain.endswith("."+s) for s in
               ("anthropic.com","claude.ai","claude.com","claudeusercontent.com","claudemcpcontent.com")):
            add("claude", "FlClash", domain, outcome)
        if outcome in ("DIRECT", "REJECT", "unverified"):
            add("detail", proc, target, outcome + " / " + address(target))
        if owner == "guest-address":
            add("guest", "Cowork", "具名虚拟机连接", outcome)
        if proc in WSL_HOST or proc == "cowork-svc.exe":
            add("guest", "WSL" if proc in WSL_HOST else "Cowork", "宿主程序 " + proc, outcome)
        if row.get("inbound") == "DEFAULT-TUN":
            sockets.append((day,ts,"route",row.get("pid"),row.get("protocol"),row.get("local"),
                row.get("localPort"),row.get("destination"),row.get("port"),proc,outcome))
    elif kind == "outbound":
        f = data["flow"]
        proc = basename(f["Name"])
        dest = f["Remote"]
        category = address(dest)
        proto = str(f["Proto"]).lower()
        if f["Via"] == "flclash-tun":
            sockets.append((day,ts,"host",f["Pid"],proto,f["Local"],f["LocalPort"],
                            dest,f["Port"],proc,""))
        elif f["Via"] == "host-interface":
            version = "IPv6" if ":" in dest else "IPv4"
            add("interface", proc, dest if category == "公网" else category,
                f"{category} / {version} {proto}" + (f" / {f['Port']}" if category == "公网" else ""))
        elif f["Via"] == "unknown-interface":
            add("interface", proc, category, "接口未知 / " + proto)
        if f.get("Owner") == "guest-IP-match":
            add("guest", "Cowork", "具名客体的 Windows 网络事件", f["Via"])
    elif kind == "guest-nat":
        for mapping in data:
            add("guest", "Cowork", "具名虚拟机 NAT", address(mapping.get("ExternalDestinationAddress") or ""))
    elif kind == "process":
        proc = basename(data.get("name"))
        if proc in WSL_HOST or proc == "cowork-svc.exe":
            add("guest", "WSL" if proc in WSL_HOST else "Cowork", "宿主进程记录", proc)
    elif kind == "dns" and data.get("eventId") == 3010:
        add("dns", "Windows 请求", data.get("host"), data.get("server") or "解析器未知")
    elif kind == "windows-dns":
        result = f"类型 {row.get('qtype')}，返回码 {row.get('rcode')}，回答 {row.get('answers')}"
        if (row.get("qtype"),row.get("rcode"),row.get("answers")) == (1,0,1):
            result = "已返回虚拟 IPv4"
        add("dns", "本机解析器", row.get("domain"), result)
    elif kind == "core-dns":
        add("dns", "上游请求", row.get("domain"), f"{row.get('transport')} / {row.get('resolver')}")
    elif kind == "resolver-route":
        add("dns", "解析器连接", row.get("resolver"), f"{row.get('group')} / {row.get('outcome')}")
    elif kind == "core-route" and row.get("outcome") in ("DIRECT","REJECT","REJECT-DROP"):
        add("core", "内核日志", row.get("domain"), row["outcome"])


def import_file(db, path, match, first_day):
    with open_journal(path) as source, db:
        stat = os.fstat(source.fileno())
        # Identity survives Windows .jsonl -> .jsonl.1 rotation. Use handle metadata.
        birth = getattr(stat,"st_birthtime_ns",stat.st_ctime_ns)
        identity = f"{match[1]}:{match[2]}:{stat.st_dev}:{stat.st_ino}:{birth}"
        cursor = db.execute("SELECT pos FROM cursor WHERE file=?", (identity,)).fetchone()
        pos = cursor[0] if cursor else 0
        if pos == stat.st_size:
            return
        if pos > stat.st_size:
            raise ValueError("日志在原文件内被截断")
        source.seek(pos)
        counts = Counter()
        sockets = []
        while source.tell() < stat.st_size:
            line = source.readline()
            if not line.endswith(b"\n"):
                break
            pos = source.tell()
            try:
                row = json.loads(line)
                ts = instant(row["time"])
                day = str(datetime.fromtimestamp(ts).date())
                if day >= first_day:
                    capture(row,match[1],ts,day,counts,sockets)
            except (ValueError, KeyError, TypeError, AttributeError):
                counts[str(date.today()),"input","日志解析",match[1],"无法解析"] += 1
        db.executemany("""INSERT INTO tally VALUES (?,?,?,?,?,?)
            ON CONFLICT(day,kind,actor,target,result) DO UPDATE SET n=n+excluded.n""",
            ((*key,n) for key,n in counts.items()))
        db.executemany("INSERT INTO socket VALUES (?,?,?,?,?,?,?,?,?,?,?)", sockets)
        db.execute("INSERT OR REPLACE INTO cursor VALUES (?,?,?)", (identity,pos,match[2]))


def scan(db, first_day, host=HOST, local=LOCAL):
    errors = []
    earliest = str(date.fromisoformat(first_day) - timedelta(days=1))
    for folder in (host,local):
        for file in sorted(folder.glob("*.jsonl*")):
            match = JOURNAL.fullmatch(file.name)
            if match and match[2] >= earliest:
                try:
                    import_file(db,file,match,first_day)
                except (OSError, ValueError) as exc:
                    errors.append((file.name,type(exc).__name__))
    with db:
        for tab in ("tally","socket","pulse","wsl_route"):
            db.execute(f"DELETE FROM {tab} WHERE day < ?", (first_day,))
        db.execute("DELETE FROM cursor WHERE date < ?", (earliest,))
    return errors


def tun_unknown(db):
    # A port can be recycled. Require one candidate, matching PID, protocol, both ports,
    # local address and target address. A missing or ambiguous route stays unverified.
    return db.execute("""
      SELECT h.actor,h.proto,h.port,count(*) FROM socket h WHERE h.side='host' AND 1 != (
        SELECT count(*) FROM socket r WHERE r.side='route' AND r.pid=h.pid AND r.proto=h.proto
        AND r.src=h.src AND r.sport=h.sport AND r.port=h.port AND r.dst=h.dst
        AND r.ts BETWEEN h.ts-12 AND h.ts+12 AND r.result IN ('selected-node','DIRECT','REJECT'))
      GROUP BY h.actor,h.proto,h.port ORDER BY count(*) DESC
    """).fetchall()


def report(db, first_day, errors, wsl_status):
    now = datetime.now().astimezone()
    lines = ["# Claude 七天联网监测", "", f"{first_day} 至 {now:%Y-%m-%d %H:%M:%S %Z}（本机时间）。",
             "", "统计保留下来的日志。每分钟采样一次健康状态。短连接、日志轮转和虚拟机共享网络会限制归属判断。"]
    def rows(query, args=()):
        return db.execute(query,args).fetchall()
    def summary(kind):
        return rows("SELECT actor,target,result,sum(n) FROM tally WHERE kind=? GROUP BY actor,target,result ORDER BY sum(n) DESC", (kind,))
    coverage = rows("""SELECT day,count(*),sum(win='正常'),sum(route='正常' AND controller='ready'
        AND core='listening' AND dns='ready') FROM pulse GROUP BY day ORDER BY day""")
    table(lines,"采集覆盖",("日期","有心跳的分钟","Windows 心跳正常","FlClash、内核日志和 DNS 同时正常"),coverage,"尚无心跳")
    stamps = rows("SELECT minute,win,route,lost,errors,drops,host_session,route_session,controller,core,dns FROM pulse ORDER BY minute")
    def localtime(minute):
        return datetime.fromtimestamp(minute*60).strftime("%m-%d %H:%M")
    if stamps:
        lines += ["",f"本报告最早保留的心跳为 {localtime(stamps[0][0])}。更早时段只能回查事件。"]
    gaps = []
    for index, current in enumerate(stamps):
        minute, win, route, lost, decode, drops, host_session, route_session, controller, core, dns = current
        previous = stamps[index-1] if index else None
        if previous and minute > previous[0]+1:
            gaps.append((localtime(previous[0]+1),localtime(minute-1),"缺少分钟心跳"))
        reasons = []
        if win!="正常" or route!="正常" or (controller,core,dns)!=("ready","listening","ready"):
            reasons.append(f"Windows {win}，路由采集 {route}，控制器 {controller}，日志 {core}，DNS {dns}")
        for idx, label, val, session_idx, session in ((3,"ETW 丢失",lost,6,host_session),(4,"解码错误",decode,6,host_session),(5,"队列丢失",drops,7,route_session)):
            if val is not None and previous and previous[session_idx]==session and previous[idx] is not None and val>previous[idx]:
                reasons.append(f"{label}增加 {val-previous[idx]}")
            elif val and (not previous or previous[session_idx]!=session):
                reasons.append(f"{label}累计 {val}")
        if reasons:
            gaps.append((localtime(minute),localtime(minute),"；".join(reasons)))
    table(lines,"最近的覆盖异常",("从","至","观察"),gaps[-30:],"有心跳的时段未记录异常")
    table(lines,"每日路由",("日期","内核出口","记录数"),rows("SELECT day,result,sum(n) FROM tally WHERE kind='route' GROUP BY day,result ORDER BY day,result"),"尚无路由记录")
    table(lines,"按进程和归属汇总",("进程","归属依据","内核出口","路由记录数"),summary("route"),"尚无路由记录")
    table(lines,"Claude 与 Anthropic 域名",("来源","目标","内核出口","路由记录数"),summary("claude"),"尚无域名样本")
    table(lines,"直连、拒绝和待核对的目标",("进程","目标","结果 / 地址类别","记录数"),summary("detail"),"没有匹配记录")
    table(lines,"内核补充记录",("来源","域名","结果","记录数"),summary("core"),"没有匹配记录")
    lines += ["","内核补充记录可能与路由重叠。域名命中 DIRECT 表示 FlClash 选择直连，回环目标只在本机。"]
    table(lines,"Windows 接口观察",("进程","公网地址或地址类别","接口观察","事件批数"),summary("interface"),"没有匹配记录")
    table(lines,"已进入 TUN、最终出口未核实",("进程","协议","目标端口","Windows 事件批数"),tun_unknown(db),"没有未匹配的 TUN 样本")
    dnsrows=summary("dns")
    table(lines,"DNS 请求及出口证据",("观察位置","域名或解析器","结果","记录数"),dnsrows,"没有 DNS 记录")
    for stage in ("上游请求","解析器连接"):
        if not any(r[0]==stage for r in dnsrows):
            lines += ["",f"此时间范围未观察到{stage}。"]
    lines += ["","虚拟 IP、缓存和连接复用会影响样本数量。解析器连接的出口只能证明该连接的路由。"]
    guest = summary("guest")
    guest.extend(("WSL","共享虚拟网段的活动连接",outcome,n) for outcome,n in
                 rows("SELECT result,count(*) FROM wsl_route GROUP BY result"))
    table(lines,"Cowork 与 WSL",("环境","证据","结果","记录数"),guest,"没有可归属记录")
    lines += ["",wsl_status+"。采样间隔一分钟，共享网段的连接无法精确归属到某个发行版或编译进程。"]
    for env in ("WSL","Cowork"):
        if not any(a==env and t=="具名虚拟机连接" and v in ("selected-node","DIRECT","REJECT") for a,t,v,n in guest):
            lines += ["",env+" 的虚拟机内部出口未验证。宿主服务、启动进程和 NAT 记录仅作为各自阶段的证据。"]
    for file, reason in errors:
        lines += ["",f"本轮读取 {file} 失败（{reason}），等待重试。"]
    for _,source,_,n in summary("input"):
        lines += ["",f"{source} 累计有 {n} 条记录无法解析。"]
    return "\n".join(lines)+"\n"


def watch(parent_pid):
    kernel = ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE,wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    parent = kernel.OpenProcess(0x00100000,False,parent_pid)
    if not parent:
        return
    try:
        LOCAL.mkdir(exist_ok=True,parents=True)
        with (LOCAL/"history.lock").open("a+b") as lock, sqlite3.connect(LOCAL/"history.sqlite3") as db:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                return
            initialize(db)
            while kernel.WaitForSingleObject(parent,0)==258:
                started = time.monotonic()
                try:
                    with db:
                        heartbeat(db,time.time())
                    first = str(date.today()-timedelta(days=6))
                    errors = scan(db,first)
                    try:
                        with db:
                            wsl = observe_wsl(db,str(date.today()))
                    except (OSError,ValueError,KeyError,http.client.HTTPException) as exc:
                        wsl = "WSL 网络采样不可用（"+type(exc).__name__+"）"
                    write_file(APP/"七天联网监测.md", report(db,first,errors,wsl).encode())
                except (OSError, ValueError, sqlite3.Error) as exc:
                    write_file(LOCAL/"history-status.json",json.dumps({"time":time.time(),"error":type(exc).__name__}).encode())
                else:
                    write_file(LOCAL/"history-status.json",json.dumps({"time":time.time(),"pid":os.getpid(),"readErrors":len(errors)}).encode())
                wait_ms = int(max(1,60-(time.monotonic()-started))*1000)
                if kernel.WaitForSingleObject(parent,wait_ms)!=258:
                    break
    finally:
        kernel.CloseHandle(parent)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--parent",type=int,required=True)
    watch(parser.parse_args().parent)
