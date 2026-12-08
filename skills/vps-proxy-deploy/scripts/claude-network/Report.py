import ipaddress
import json
import time
from datetime import datetime
from pathlib import Path
from CoreLog import AI_RESOLVERS
from FlClashPolicy import APP, write_file


def recent(folder, pattern):
    records=[]
    for p in sorted(folder.glob(pattern),key=lambda f:f.stat().st_mtime,reverse=True)[:4]:
        with p.open("rb") as f:
            if f.seek(0,2)>256*1024:
                f.seek(-256*1024,2)
                f.readline()
            else:
                f.seek(0)
            for line in f:
                try: records.append(json.loads(line))
                except (UnicodeDecodeError,ValueError): continue
    return records


def cell(value):
    return str("—" if value is None or value=="" else value).replace("|",r"\|").replace("\n"," ").replace("\r"," ")[:256]


def wire_info(flow):
    address=ipaddress.ip_address(flow["Remote"])
    port=flow["Port"]
    proto=flow["Proto"].upper()
    protocol=f"IPv{address.version} {proto}"
    if proto=="UDP" and port==443:
        protocol+="，可能是 QUIC"
    if port in (53,853):
        protocol+="，DNS 常用端口"
    physical=flow["Via"]=="host-interface" and address.is_global and not address.is_multicast
    return protocol,physical


def evidence(event):
    kind=event.get("kind")
    if kind=="windows-dns":
        qtype={1:"A",28:"AAAA",65:"HTTPS"}.get(event["qtype"],event["qtype"])
        return "Windows AI DNS 转发器",event["domain"],f"{qtype}，返回码 {event['rcode']}，回答 {event['answers']} 条"
    if kind=="core-dns":
        return "FlClash 发起上游解析",event["domain"],f"{event['qtype']} → {event['transport']} {event['resolver']}"
    if kind=="resolver-route":
        return "解析器的实际出口",event["resolver"],event["protocol"]+" → "+route_label(event)
    if kind=="core-route":
        return "AI 域名实时分流",event["domain"],event["protocol"]+" → "+route_label(event)
    if kind=="dns":
        d=event["data"]
        return "Windows DNS 事件",d.get("host"),f"PID {d.get('pid')}，{d.get('owner')}，解析器 {d.get('server') or '未提供'}"
    if kind=="monitor-state":
        return "监测状态变更","FlClash / DNS",f"{event.get('controller')} / {event.get('coreLog')}，AI 组选中项 {event.get('selection')}"
    return None


def route_label(event):
    outcome=event.get("outcome")
    group=event["group"]
    return group+" → "+outcome if outcome in ("DIRECT","REJECT","REJECT-DROP") and outcome!=group else group


def table(lines, title, headings, rows, empty):
    lines.extend(["","## "+title,"","| "+" | ".join(headings)+" |","|"+"---|"*len(headings)])
    for row in rows:
        lines.append("| "+" | ".join(map(cell,row))+" |")
    if not rows:
        lines.append("| "+empty+" |"+" — |"*(len(headings)-1))


def render(state, host_logs, local_logs):
    def read(name):
        path=host_logs/name
        if not path.is_file(): return {}
        return json.loads(path.read_text("utf-8-sig"))
    host=read("status.json")
    guest=read("guest-state.json")
    ok=(host_logs/"status.json").exists() and time.time()-(host_logs/"status.json").stat().st_mtime<45
    lines=["# Claude 网络监测", "", "更新于 "+datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
           "", "| 检查项 | 当前状态 |","|---|---|",
           "| Windows 进程监测 | "+("运行中" if ok else "心跳过期或缺失")+" |",
           f"| 正在跟踪的宿主机进程数 | {host.get('tracked','—')} |",
           f"| Windows 报告的 ETW 丢失事件数 | {host.get('eventsLost','—')} |",
           "| FlClash 虚拟网卡 | "+("已发现" if host.get("tunPresent") else "待确认")+" |",
           "| FlClash 连接监测 | "+cell(state.get("controller"))+" |",
           "| 专用组选中项 | "+cell(state.get("selection"))+" |",
           "| 本机 AI 域名 DNS 服务 | "+cell(state.get("localDns"))+" |",
           "| FlClash 实时 DNS 和分流日志 | "+cell(state.get("coreLog"))+" |",
           "| 用户态监测队列丢失记录数 | "+cell(state.get("observationDrops"))+" |",
           "| Windows 事件解码错误数 | "+cell(host.get("decodeErrors"))+" |",
           "| Cowork 虚拟网络 | "+cell(", ".join(guest.get("states",[])))+" |",
           "| 具名客体地址数 | "+str(len(guest.get("addresses",[])))+" |",
           "", "compute-service-inactive 表示采样时 Windows 计算服务没有运行。看见 Cowork 服务进程，仍需另外验证虚拟机内任务的实际出口。",
           "", "## 近期 FlClash 连接", "",
           "selected-node 表示内核连接链包含当前指定节点。DIRECT 表示内核选了直连，需要复核。ai-domain 只说明命中域名。专用入口也会记录本机自测。",
           "", "| UTC 时间 | 归属依据 | 域名或目标地址 | 协议 | 内核出口 |", "|---|---|---|---|---|"]
    rows=sorted(recent(local_logs,"routes-*.jsonl*"),key=lambda r:r.get("time",""),reverse=True)[:25]
    for r in rows:
        lines.append("| "+" | ".join(map(cell,(r.get("time","")[:19],r.get("owner"),r.get("domain") or r.get("destination"),r.get("protocol"),r.get("outcome"))))+" |")
    if not rows: lines.append("| — | 尚无匹配记录 | — | — | — |")
    lines.extend(["","## 近期 Windows 连接","","host-interface 表示本机源地址属于普通网络接口，需要结合目标和 FlClash 连接记录核对。loopback 表示本机通信。DNS、启动和具名客体的 NAT 记录也保存在完整日志中。",
                  "","| UTC 时间 | 进程 | 归属 | 目标 | 协议 | 源接口 |","|---|---|---|---|---|---|"])
    host_events=sorted(recent(host_logs,"traffic-*.jsonl*"),key=lambda r:r.get("time",""),reverse=True)
    observations=recent(local_logs,"observations-*.jsonl*")
    events=[r for r in host_events if r.get("kind")=="outbound"]
    for r in events[:25]:
        f=r["data"]["flow"]
        lines.append("| "+" | ".join(map(cell,(r["time"][:19],f["Name"],f["Owner"],str(f["Remote"])+" / "+str(f["Port"]),wire_info(f)[0],f["Via"])))+" |")
    if not events: lines.append("| — | 尚无匹配记录 | — | — | — | — |")
    review=[]
    for r in events:
        f=r["data"]["flow"]
        protocol,physical=wire_info(f)
        if physical:
            review.append((r["time"][:19],f["Name"],f["Remote"],protocol+" / "+str(f["Port"])))
    for r in observations:
        if r.get("kind") in ("core-route","resolver-route") and r.get("outcome")=="DIRECT":
            review.append((r["time"][:19],"FlClash",r.get("domain") or r.get("resolver"),"内核选中 DIRECT，需核对进程归属"))
        if r.get("kind")=="core-dns" and (r.get("transport")!="https" or r.get("resolver") not in AI_RESOLVERS or r.get("port") not in (None,443)):
            review.append((r["time"][:19],"AI 上游 DNS",r.get("domain"),"查询使用了预设之外的解析器 "+str(r.get("resolver"))))
    for r in rows:
        if r.get("outcome")=="DIRECT":
            review.append((r["time"][:19],r.get("process") or r.get("owner"),r.get("domain") or r.get("destination"),"连接链包含 DIRECT"))
    table(lines,"需要复核的直连记录",("UTC 时间","来源","目标","观察结果"),
          sorted(review,reverse=True)[:20],"近期样本中未观察到")
    details=[]
    for r in sorted(observations+[r for r in host_events if r.get("kind")=="dns"],key=lambda r:r.get("time",""),reverse=True):
        if info:=evidence(r):
            details.append((r["time"][:19],*info))
    table(lines,"DNS、解析器出口和实时分流",("UTC 时间","来源","目标","观察结果"),details[:35],"等待匹配事件")
    lines.extend(["","域名记录也可能来自其他使用同一域名的软件。解析器连接可能复用，单次 DNS 查询与单条出口记录无法逐一绑定。"])
    launches=[(r["time"][:19],r["data"].get("name"),r["data"].get("pid"),r["data"].get("parent"),r["data"].get("owner"))
              for r in host_events if r.get("kind")=="process"]
    table(lines,"Windows 进程及其父进程",("UTC 时间","程序","PID","父 PID","归属"),launches[:15],"等待进程启动记录")
    nat=[]
    for r in host_events:
        if r.get("kind")=="guest-nat":
            for row in r.get("data") or []:
                nat.append((r["time"][:19],row.get("InternalSourceAddress"),row.get("ExternalDestinationAddress"),row.get("ExternalDestinationPort")))
    table(lines,"可归属到 Cowork 虚拟机的 NAT 连接",("UTC 时间","客体地址","目标地址","目标端口"),nat[:15],"当前样本没有可归属记录")
    lines.extend(["","报告显示近期样本。短连接可能落在两次 FlClash 采样之间，缺少记录不能证明客体没有联网。",
                  "","Windows 日志位于 "+str(host_logs)+"。FlClash 日志位于 "+str(local_logs)+"。"])
    if (APP/"七天联网监测.md").is_file():
        lines.extend(["","[查看最近七天的联网和采集覆盖记录](七天联网监测.md)"])
    write_file(APP/"网络监测报告.md",("\n".join(lines)+"\n").encode("utf-8"))
