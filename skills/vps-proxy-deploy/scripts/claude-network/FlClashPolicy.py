"""Bind ordinary FlClash profiles to a local AI-only exit. Run as the desktop user."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

SCRIPT_ID = 3184200167
LABEL = "ClaudeNetworkGuard local"
GROUP = "Claude-AI"
DOMAINS = (
    "anthropic.com", "claude.ai", "claude.com", "claudeusercontent.com", "claudemcpcontent.com",
    "openai.com", "chatgpt.com", "oaistatic.com", "oaiusercontent.com", "perplexity.ai",
    "grok.com", "x.ai", "gemini.google.com", "aistudio.google.com", "generativelanguage.googleapis.com",
)
PACKAGE = r"(?i)[\\/]WindowsApps[\\/]AnthropicPBC\.Claude_[^\\/]+__fnn82j28hfe8t[\\/]app[\\/]"
RULES = [("PROCESS_PATH_REGEX", PACKAGE), *(("DOMAIN_SUFFIX", d) for d in DOMAINS)]
ROOT = Path(os.environ["APPDATA"]) / "com.follow" / "clash"
APP = Path(os.environ["LOCALAPPDATA"]) / "ClaudeNetworkGuard"
SCRIPT = ROOT / "scripts" / f"{SCRIPT_ID}.js"
TEMPLATE = Path(__file__).with_name("FlClashGuard.js")
SLOT_TABLE = "cng_import_slots"
# Existing rule IDs occupy the first 48 negative bits. SQLite allocates a
# separate block for each new profile, without a Python callback in FlClash.
IMPORT_BASE = 1 << 48
SLOT_SIZE = 1024


def script_output():
    return TEMPLATE.read_bytes()


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".new")
    pending.write_bytes(data)
    os.replace(pending, path)


def add_rules(db, profile, rules, remove=False, slot=None):
    for index, (action, content, target) in enumerate(rules):
        if slot is None:
            key = f"{profile}|{action}|{content}|{target}"
            ident = -int(hashlib.sha256(key.encode()).hexdigest()[:12], 16)
        else:
            ident = -(IMPORT_BASE + slot * SLOT_SIZE + index)
        fields = (profile, action, content, target, f"!cng{index:03}")
        existing = db.execute('SELECT profile_id,rule_action,content,rule_target,"order" FROM rules WHERE id=?', (ident,)).fetchone()
        if remove:
            if existing == fields:
                db.execute("DELETE FROM rules WHERE id=?", (ident,))
            continue
        if existing is not None and existing != fields:
            raise RuntimeError("Conflicting local rule. Existing rules were preserved.")
        if existing is None:
            db.execute('INSERT INTO rules(id,profile_id,rule_action,content,rule_target,"order",custom_exit) VALUES(?,?,?,?,?,?,0)', (ident, *fields))


def scoped_rules():
    for action, content in RULES:
        raw = action.replace("_", "-")
        yield "AND", f"((NETWORK,UDP),({raw},{content}))", "REJECT"
        yield action, content, GROUP
        yield action, content, "REJECT"


def import_schema():
    """Run inside FlClash's own profile write so its Drift read-back sees the binding."""
    def literal(value):
        return "'" + value.replace("'", "''") + "'"

    yield "table", SLOT_TABLE, (
        f"CREATE TABLE {SLOT_TABLE} (slot INTEGER PRIMARY KEY AUTOINCREMENT, "
        "profile_id INTEGER NOT NULL UNIQUE REFERENCES profiles(id) ON DELETE CASCADE)"
    )
    rows = []
    for index, rule in enumerate(scoped_rules()):
        if index >= SLOT_SIZE:
            raise RuntimeError("Too many local rules for the reserved rule IDs.")
        values = ", ".join(literal(v) for v in (*rule, f"!cng{index:03}"))
        rows.append(f"(-({IMPORT_BASE} + NEW.slot * {SLOT_SIZE} + {index}), NEW.profile_id, {values}, 0)")
    name = "cng_import_rules"
    yield "trigger", name, (
        f"CREATE TRIGGER {name} AFTER INSERT ON {SLOT_TABLE} BEGIN "
        'INSERT INTO rules(id,profile_id,rule_action,content,rule_target,"order",custom_exit) VALUES '
        + ",\n".join(rows) + "; END"
    )
    choice = literal(f'$."{GROUP}"')
    stale_script = f"(NEW.script_id IS NOT {SCRIPT_ID} OR NEW.extend_type IS NOT 'script')"
    needs_binding = f"({stale_script} OR json_type(NEW.selected_map, {choice}) IS NULL)"
    for suffix, event in (("insert", "INSERT"), ("update", "UPDATE OF type,script_id,extend_type,selected_map")):
        name = "cng_profile_" + suffix
        when_changed = ""
        default_choice = "'REJECT'"
        if suffix == "update":
            when_changed = f" AND ({needs_binding} OR OLD.script_id IS NOT NEW.script_id OR OLD.type IS NOT NEW.type)"
            # A save from a pre-binding UI can omit the entire guard entry.
            # A deliberate choice reset by a bound UI still returns to REJECT.
            default_choice = (f"CASE WHEN {stale_script} AND OLD.script_id={SCRIPT_ID} "
                              f"THEN coalesce(json_extract(OLD.selected_map,{choice}),'REJECT') ELSE 'REJECT' END")
        yield "trigger", name, f"""CREATE TRIGGER {name} AFTER {event} ON profiles
WHEN NEW.type IN ('url','file') AND (NEW.script_id IS NULL OR NEW.script_id={SCRIPT_ID})
 AND EXISTS (SELECT 1 FROM scripts WHERE id={SCRIPT_ID} AND label={literal(LABEL)}){when_changed}
BEGIN
 INSERT INTO {SLOT_TABLE}(profile_id) SELECT NEW.id
 WHERE NOT EXISTS (SELECT 1 FROM {SLOT_TABLE} WHERE profile_id=NEW.id)
 AND NOT EXISTS (SELECT 1 FROM rules WHERE profile_id=NEW.id AND id BETWEEN -{IMPORT_BASE - 1} AND 0
                 AND "order" GLOB '!cng[0-9][0-9][0-9]');
 UPDATE profiles SET script_id={SCRIPT_ID}, extend_type='script',
 selected_map=CASE WHEN json_type(selected_map,{choice}) IS NULL
                   THEN json_insert(selected_map,{choice},{default_choice}) ELSE selected_map END
 WHERE id=NEW.id AND {needs_binding};
END"""


def import_slots(db, remove):
    definitions = list(import_schema())
    # Check every name before altering anything, including during rollback.
    for kind, name, sql in definitions:
        row = db.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (name,)).fetchone()
        if row is not None and row != (kind, sql):
            raise RuntimeError(f"Another definition occupies {name}.")
        if row is None and not remove:
            db.execute(sql)
    slots = {}
    if db.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (SLOT_TABLE,)).fetchone():
        slots = dict(db.execute(f"SELECT profile_id,slot FROM {SLOT_TABLE}"))
    if remove:
        for kind, name, _ in reversed(definitions):
            db.execute(f"DROP {kind} IF EXISTS {name}")
    return slots


def change(db, remove=False, seed=None):
    owned = db.execute("SELECT label FROM scripts WHERE id=?", (SCRIPT_ID,)).fetchone()
    if owned is not None and owned != (LABEL,):
        raise RuntimeError("The local script identifier is already in use.")
    if remove:
        slots = import_slots(db, remove=True)
        for pid, tx in db.execute("SELECT id,selected_map FROM profiles WHERE script_id=?", (SCRIPT_ID,)).fetchall():
            selected = json.loads(tx)
            selected.pop(GROUP, None)
            db.execute("UPDATE profiles SET script_id=NULL, extend_type='standard', selected_map=? WHERE id=?",
                       (json.dumps(selected, ensure_ascii=False), pid))
        for (pid,) in db.execute("SELECT id FROM profiles").fetchall():
            add_rules(db, pid, scoped_rules(), remove=True, slot=slots.get(pid))
        add_rules(db, None, ((a,c,"REJECT") for a,c in RULES), remove=True)
        db.execute("DELETE FROM scripts WHERE id=?", (SCRIPT_ID,))
        return
    expected = script_output()
    if SCRIPT.exists() and SCRIPT.read_bytes() != expected:
        raise RuntimeError("A different script already occupies the local extension path.")
    if not SCRIPT.exists():
        write_file(SCRIPT, expected)
    if not owned:
        db.execute("INSERT INTO scripts(id,label,last_update_time) VALUES(?,?,?)", (SCRIPT_ID,LABEL,int(time.time())))
    slots = import_slots(db, remove=False)
    add_rules(db, None, ((a,c,"REJECT") for a,c in RULES))
    active = None
    if seed is not None:
        active = json.loads(json.loads((ROOT/"shared_preferences.json").read_text("utf-8-sig"))["flutter.config"])["currentProfileId"]
    for pid, typ, attached, extension, selections in db.execute("SELECT id,type,script_id,extend_type,selected_map FROM profiles").fetchall():
        if typ not in ("url","file") or attached not in (None,SCRIPT_ID):
            continue
        add_rules(db, pid, scoped_rules(), slot=slots.get(pid))
        selected = json.loads(selections)
        if attached == SCRIPT_ID and extension == "script" and GROUP in selected:
            continue
        if GROUP not in selected:
            selected[GROUP] = seed if seed is not None and str(pid) == str(active) else "REJECT"
            selections = json.dumps(selected, ensure_ascii=False)
        db.execute("UPDATE profiles SET script_id=?, extend_type='script', selected_map=? WHERE id=?",
                   (SCRIPT_ID, selections, pid))


def run(remove=False, seed=None):
    dbfile = ROOT/"database.sqlite"
    if not dbfile.is_file():
        raise RuntimeError("FlClash profile database is unavailable.")
    with sqlite3.connect(dbfile.as_uri()+"?mode=rw",uri=True,timeout=4) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        change(db,remove,seed)
    if remove and SCRIPT.exists() and SCRIPT.read_bytes()==script_output():
        SCRIPT.unlink()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("bind","remove"))
    args=parser.parse_args()
    run(remove=args.action=="remove")
