"""Manage the authenticated FlClash loopback controller for local route diagnostics."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from FlClashPolicy import APP, ROOT, write_file


def change(enable):
    path = ROOT / "shared_preferences.json"
    stamp = APP / "controller-owner.json"
    known = json.loads(stamp.read_text("utf-8")) if stamp.exists() else None
    previous = path.read_bytes()
    prefs = json.loads(previous.decode("utf-8-sig"))
    config = json.loads(prefs["flutter.config"])
    patch = config["patchClashConfig"]
    address = patch.get("external-controller", "")
    secret = patch.get("secret", "")
    digest = hashlib.sha256(secret.encode()).hexdigest()
    if enable:
        if address or secret:
            if known and address == "127.0.0.1:9090" and digest == known["digest"]:
                return
            raise RuntimeError("Existing controller settings were preserved.")
        token = secrets.token_urlsafe(40)
        patch.update({"external-controller":"127.0.0.1:9090", "secret":token})
        write_file(stamp,json.dumps({"digest":hashlib.sha256(token.encode()).hexdigest()}).encode())
    elif known and address == "127.0.0.1:9090" and digest == known["digest"]:
        patch.update({"external-controller":"", "secret":""})
    else:
        return
    prefs["flutter.config"] = json.dumps(config,ensure_ascii=False,separators=(",",":"))
    if path.read_bytes()!=previous:
        raise RuntimeError("FlClash updated its preferences concurrently. Retry.")
    write_file(path,json.dumps(prefs,ensure_ascii=False).encode())
    if not enable:
        stamp.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["enable"],["remove"]):
        raise SystemExit("Use enable or remove.")
    change(sys.argv[1]=="enable")
