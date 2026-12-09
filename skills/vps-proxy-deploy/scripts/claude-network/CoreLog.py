"""Keep scoped DNS and routing metadata from the local Mihomo event stream."""
from datetime import datetime, timezone
import http.client
import json
import queue
import re
import threading
import time
from urllib.parse import urlsplit

DNS_QUERY = re.compile(r"^\[DNS\] resolve ([\w.-]+) ([\w-]+) from (\S+)")
CONNECTION = re.compile(
    r"^\[(TCP|UDP)\] (\S+) --> (\S+) .*\busing (.+)$"
)
AI_RESOLVERS = {"1.1.1.1", "8.8.8.8"}


def matches_domain(host, domains):
    while host:
        if host in domains:
            return True
        host = host.partition(".")[2]
    return False


def parse_event(line, domains):
    if match := DNS_QUERY.match(line):
        host, qtype, server = match.groups()
        host = host.lower().rstrip(".")
        if not matches_domain(host, domains):
            return None
        endpoint = urlsplit(server if "://" in server else "//" + server)
        return {"kind": "core-dns", "domain": host, "qtype": qtype,
                "transport": endpoint.scheme or "unspecified",
                "resolver": endpoint.hostname or endpoint.scheme, "port": endpoint.port}
    if match := CONNECTION.match(line):
        protocol, source, destination, choice = match.groups()
        host, separator, port = destination.rpartition(":")
        if not separator or not port.isdecimal():
            return None
        host = host.lower().rstrip(".")
        choice = choice.strip()
        group = choice.partition("[")[0][:128]
        terminal = re.search(r"(?:^|\[)(DIRECT|REJECT(?:-DROP)?)(?=\]|$)", choice)
        outcome = terminal.group(1) if terminal else "group"
        if source == "mihomo" and host in AI_RESOLVERS and port == "443":
            return {"kind": "resolver-route", "resolver": host, "protocol": protocol,
                    "group": group, "outcome": outcome}
        if matches_domain(host, domains):
            return {"kind": "core-route", "domain": host, "port": int(port),
                    "protocol": protocol, "group": group, "outcome": outcome}
    return None


class CoreLog:
    def __init__(self):
        self.events = queue.Queue(maxsize=2048)
        self.dropped = 0
        self.state = "starting"

    def add(self, kind, **fields):
        entry = {"time": datetime.now(timezone.utc).isoformat(), "kind": kind, **fields}
        try:
            self.events.put_nowait(entry)
        except queue.Full:
            self.dropped += 1

    def drain(self, write):
        for _ in range(1024):
            try:
                entry = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                write(entry, "observations")
            except OSError:
                self.dropped += 1

    def start(self, open_response, domains):
        def listen():
            while True:
                try:
                    with open_response("/logs?level=debug", streaming=True) as response:
                        self.state = "listening"
                        for raw in response:
                            try:
                                line = json.loads(raw).get("payload", "")
                                if isinstance(line, str) and (entry := parse_event(line, domains)):
                                    self.add(**entry)
                            except (ValueError, AttributeError):
                                continue
                except (OSError, ValueError, KeyError, http.client.HTTPException):
                    pass
                self.state = "reconnecting"
                time.sleep(2)
        threading.Thread(target=listen, name="FlClash event stream", daemon=True).start()
