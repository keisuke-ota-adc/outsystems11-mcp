"""The parts analyze_names.py and check_names.py share: the inventory, the rules file and the checks on one name.

A finding's source is "project" (the rules file), "habit" (most names of this module), "official" or "skill".
A rule sets one or more properties for the actions its conditions match. For each property the rule with the
most conditions wins, and the later one of equals. What no rule sets comes from the module's own habit, and
what has no habit either from OutSystems' official guidance, which says little about action names.
"""
import json
import os
import re
from collections import Counter, defaultdict

RULES_FILE = "outsystems-naming.json"
KINDS = ("Server", "Client", "Service", "Screen")
CONDITIONS = ("kinds", "usedBy", "modules", "folders", "public", "function")
PROPERTIES = ("prefix", "suffix", "case", "separator", "order", "boolean")
SOURCES = ("document", "user", "habit", "official")
VALUES = {"case": ("Pascal", "any"), "separator": ("_", "", "any"), "order": ("verb-first", "object-first", "any")}
LANGUAGES = ("english", "romaji", "japanese", "any")
# This skill's own thresholds, not an OutSystems number: enough names to call it a habit, and how many agree.
ENOUGH, AGREE = 5, .8

# Words that open or close an action's name as its verb. Words that are as often a thing as an act in business
# names (Order, Report, List, View, Process, Name, Map, Login, Logout) are left out: they would misread OrderCreate
# as verb first and ClientLogout as object first.
VERBS = set("""abort accept activate add apply approve archive assign attach authenticate authorize build calculate call cancel
change check clean clear clone close collect commit compare complete compute confirm connect convert copy count create
deactivate delete detach disable discard dismiss download draw enable encrypt decrypt ensure evaluate execute export fetch fill filter find finish
format generate get grant handle hide import init initialize insert install invoke load lock mark merge move navigate notify open
parse pause post prepare print publish push put raise read rebuild recalculate receive recover redirect refresh register reject release remove rename reopen
replace reset resolve restore resume retrieve retry return revoke run save schedule search select send set show
sort split start stop store submit subscribe sync synchronize terminate toggle transform translate trigger try unlock unsubscribe update upload
upsert validate verify wait write do""".split())
BOOLEAN = ("Is", "Has", "Can")
HANDLER = re.compile(r"^(.*)On([A-Z]\w*)$")
WIDGET = r"(?:Button|Link|Icon|Container|Input|TextArea|Dropdown|Checkbox|Switch|RadioGroup|RadioButton|ButtonGroup|Form|Table|List|ListItem|Image|Popup|Upload|Expression|Text)"
# These come with OutSystems' mobile app template (seen live 2026-12-23), whose comments and documentation use the names.
TEMPLATE = {"DoLogin", "DoLoginMobile", "DoLogout", "DoLogoutMobile", "SSOLogoutMobile",
            "OfflineDataSync", "OfflineDataSyncConfiguration", "ServerDataSync", "TriggerOfflineDataSync"}
DEFAULT = re.compile(r"^(?:(?:Server|Client|Service|Screen|New)?Action|Function)_?\d*$|^%s\d*On[A-Z]\w*$" % WIDGET)


def plain_type(t):
    """"Boolean (BasicTypes.Boolean:oD0f...)", as the Model API prints a type, -> "Boolean"."""
    return re.sub(r"\s*\([^()]*:[^()]*\)$", "", t)


class Action:
    def __init__(self, f):
        self.id, self.kind, self.owner, self.folder, self.name = f[:5]
        self.public, self.function = f[5] == "1", f[6] == "1"
        self.outputs = [plain_type(t) for t in f[7].split(",") if t]
        self.uses, self.description, self.key = int(f[8]), "", ""
        self.events, self.timers, self.referrers, self.params, self.calls, self.sql, self.flow, self.js = [], [], [], [], [], [], "", []
        self.detailed = False

    @property
    def path(self):
        return self.owner + "/" + self.name if self.owner else self.name

    @property
    def place(self):
        return self.owner or self.folder

    @property
    def timer_only(self):
        return bool(self.timers) and self.uses <= len(self.timers)

    @property
    def boolean(self):
        return self.function and self.outputs == ["Boolean"]

    @property
    def writes(self):
        out = [n for k, n in self.calls if k == "entity" and re.match(r"(Create|Update|Delete)", n)]
        return out + ["SQL " + n for n, t in self.sql if re.search(r"\b(insert|update|delete|merge|truncate)\b", t, re.I)]


class Inventory:
    def __init__(self, text):
        self.module, self.scope, self.actions, self.taken, self.foreign = "", "", {}, {}, {}
        scripts = []
        for line in text.replace("\r", "").split("\n"):
            f = line.split("|")
            row, f = f[0].strip(), f[1:]
            a = self.actions.get(f[0]) if f else None
            if row == "MODULE":
                self.module, self.scope = f[0], f[1]
            elif row == "A":
                self.actions[f[0]] = Action(f)
            elif row == "T":
                for n in f[1].split(","):
                    if n:
                        (self.foreign if f[0] == "ref" else self.taken)[n.lower()] = (n, f[0])
            elif row == "J":
                scripts.append(f)
            elif a:
                if row == "L":
                    a.events.append(f[1])
                elif row == "M":
                    a.timers.append(f[1])
                elif row == "D":
                    a.description, a.key = f[1], f[2]
                elif row == "I":
                    a.params.append(dict(dir=f[1], name=f[2], type=plain_type(f[3]), description=f[4]))
                elif row == "U":
                    a.referrers.append(f[1:5])
                elif row == "K":
                    a.calls.append((f[1], f[2]))
                elif row == "Q":
                    a.sql.append((f[1], f[2]))
                elif row == "F":
                    a.flow, a.detailed = f[1], True
        if not self.module:
            raise SystemExit("no MODULE line: this isn't the text after \"PROBE:\" of InventoryActions.cs")
        # $actions.Name() and $actions["Name"](): the module's client actions, and those of the same screen or block.
        for owner, name, rest in scripts:
            m = re.match(r"\s*(?:\.\s*(\w+)|\[\s*[\"'](\w+)[\"'])", rest)
            for a in self.actions.values():
                if m and a.name == (m[1] or m[2]) and (a.kind == "Client" or (a.kind == "Screen" and a.owner == owner)):
                    a.js.append(owner + "/" + name if owner else name)

    def scoped(self):
        return [a for a in self.actions.values() if a.detailed]

    def clash(self, name, action):
        """What already has this name, or None. Names that differ in case only count as the same."""
        low = name.lower()
        for a in self.actions.values():
            if a.id != action.id and a.name.lower() == low and (a.owner == action.owner if action.kind == "Screen" else a.kind != "Screen"):
                return a.path
        if action.kind != "Screen" and low in self.taken:
            return self.taken[low][0] + " (%s action)" % self.taken[low][1]
        return None


def read(path):
    """The inventory from a file with the PROBE text, or with the tool's whole JSON response."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    text = text[text.find("PROBE:") + 6 if "PROBE:" in text else 0:]
    # Once more for each time the response was wrapped in JSON: "\\n" is still an escape, not a line break.
    while re.match(r"\\+n", text):
        text = json.loads('"' + re.match(r'(?:[^"\\]|\\.)*', text, re.S)[0] + '"', strict=False)
    return Inventory(text)


def words(name):
    """GetHTTPOrder2 -> Get HTTP Order 2; an underscore separates too."""
    return re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\W\d_a-zA-Z]+", name)


class Rules:
    def __init__(self, data=None, path=""):
        self.data, self.path = data or {}, path
        self.rules, self.exceptions = self.data.get("rules", []), self.data.get("exceptions", [])
        self.language = self.data.get("language")
        self.allowed = {w.lower() for w in self.data.get("allowedWords", [])}
        self.verbs = VERBS | {w.lower() for w in self.data.get("verbs", [])}
        self.check()

    def check(self):
        bad = ["unknown field \"%s\"" % k for k in self.data if k not in ("version", "project", "language", "rules", "allowedWords", "verbs", "exceptions")]
        if self.language not in LANGUAGES + (None,):
            bad.append("language is one of " + ", ".join(LANGUAGES))
        for n, r in enumerate(self.rules, 1):
            bad += ["rule %d: unknown field \"%s\"" % (n, k) for k in r if k not in CONDITIONS + PROPERTIES + ("source", "note")]
            bad += ["rule %d: %s is one of %s" % (n, k, ", ".join(map(repr, v))) for k, v in VALUES.items() if k in r and r[k] not in v]
            bad += ["rule %d: unknown kind \"%s\"" % (n, k) for k in r.get("kinds", []) if k not in KINDS]
            if r.get("source") not in SOURCES:
                bad.append("rule %d: source is one of %s" % (n, ", ".join(SOURCES)))
            if r.get("usedBy", "Timer") != "Timer":
                bad.append("rule %d: usedBy can only be \"Timer\"" % n)
            if not any(k in r for k in PROPERTIES):
                bad.append("rule %d sets nothing: give one of %s" % (n, ", ".join(PROPERTIES)))
        bad += ["exception %d has no name" % n for n, e in enumerate(self.exceptions, 1) if not e.get("name")]
        if bad:
            raise SystemExit("%s:\n  %s" % (self.path or RULES_FILE, "\n  ".join(bad)))

    @staticmethod
    def _like(patterns, text):
        return any(re.fullmatch(re.escape(p).replace(r"\*", ".*"), text, re.I) for p in patterns)

    def _matches(self, r, a, module):
        return (("kinds" not in r or a.kind in r["kinds"]) and ("usedBy" not in r or a.timer_only)
                and ("modules" not in r or self._like(r["modules"], module)) and ("folders" not in r or self._like(r["folders"], a.folder))
                and ("public" not in r or r["public"] == a.public) and ("function" not in r or r["function"] == a.function))

    def of(self, a, module, sources=False):
        """{property: (value, "project")} that the rules set for this action; with `sources`, where each rule came from."""
        out, rank = {}, {}
        for r in self.rules:
            if self._matches(r, a, module):
                n = sum(k in r for k in CONDITIONS)
                for p in PROPERTIES:
                    if p in r and n >= rank.get(p, -1):
                        out[p], rank[p] = (r[p], r["source"] if sources else "project"), n
        return out

    def exception(self, a, module):
        for e in self.exceptions:
            if e["name"] == a.name and e.get("module", module) == module and e.get("owner", a.owner) == a.owner:
                return e.get("reason", "")
        return None


def load(path=None):
    path = path or (RULES_FILE if os.path.exists(RULES_FILE) else None)
    if not path:
        return Rules()
    with open(path, encoding="utf-8-sig") as f:
        return Rules(json.load(f), path)


def kept(a, inv, rules):
    """Why this name isn't up for discussion, or None."""
    if a.name in a.events:
        return "lifecycle handler named after its event"
    if a.name.upper().startswith("DEPRECATED_"):
        return "marked as deprecated"
    if a.kind != "Screen" and a.name in TEMPLATE:
        return "comes with the mobile app template"
    reason = rules.exception(a, inv.module)
    return None if reason is None else "exception in the rules" + (": " + reason if reason else "")


def is_handler(a):
    """SaveOnClick, SaveButton_OnClick, OnAfterFetch_GetOrders: named after an event and where it comes from."""
    return a.kind == "Screen" and bool(HANDLER.match(a.name))


def bare(name, prefix="", suffix=""):
    if prefix and name.startswith(prefix):
        name = name[len(prefix):]
    return name[:-len(suffix)] if suffix and name.endswith(suffix) else name


def order_of(name, verbs):
    w = [x.lower() for x in words(name)]
    if len(w) < 2:
        return None
    if w[0] in verbs or w[1] in ("and", "or"):
        return "verb-first"
    return "object-first" if any(x in verbs for x in w[1:]) else None


def pascal(name):
    return all(re.match(r"[A-Z0-9]|[^\x00-\x7f]", part) for part in name.split("_") if part) and bool(name)


class Habits:
    """What most names of a kind have in common, and where they split."""
    def __init__(self, inv, rules):
        self.found, self.split, self.counts = defaultdict(dict), [], defaultdict(dict)
        groups = defaultdict(list)
        for a in inv.actions.values():
            if not kept(a, inv, rules) and not DEFAULT.match(a.name):
                groups[a.kind + (" run by a timer" if a.timer_only else "")].append(a)
        for g, members in groups.items():
            first = Counter(m[1] for m in (re.match(r"([A-Z][A-Z0-9]{0,4}_|Timer_)", a.name) for a in members) if m)
            prefix, n = first.most_common(1)[0] if first else ("", 0)
            self._vote(g, "prefix", {prefix: [a for a in members if prefix and a.name.startswith(prefix)],
                                     "": [a for a in members if not prefix or not a.name.startswith(prefix)]} if n >= 3 else {"": members}, rules, inv)
            strip = {a.id: bare(a.name, rules.of(a, inv.module).get("prefix", (self.found[g].get("prefix", ""),))[0]) for a in members}
            self._vote(g, "case", {"Pascal": [a for a in members if pascal(strip[a.id])], "other": [a for a in members if not pascal(strip[a.id])]}, rules, inv)
            plain = [a for a in members if not is_handler(a) and len(words(strip[a.id])) > 1]
            self._vote(g, "separator", {"_": [a for a in plain if "_" in strip[a.id]], "": [a for a in plain if "_" not in strip[a.id]]}, rules, inv)
            by = defaultdict(list)
            for a in plain:
                if not a.boolean:
                    by[order_of(strip[a.id], rules.verbs)].append(a)
            by.pop(None, None)
            self._vote(g, "order", by, rules, inv)
            asks = [a for a in members if a.boolean]
            yes = [a for a in asks if words(a.name)[:1] and words(a.name)[0] in BOOLEAN]
            self._vote(g, "boolean", {"yes": yes, "no": [a for a in asks if a not in yes]}, rules, inv)

    def _vote(self, group, prop, by, rules, inv):
        by = {k: v for k, v in by.items() if v}
        total = sum(map(len, by.values()))
        if not total:
            return
        self.counts[group][prop] = {k: [a.path for a in v] for k, v in by.items()}
        value, most = max(by.items(), key=lambda kv: len(kv[1]))
        if total >= ENOUGH and len(most) >= AGREE * total:
            if not (prop == "case" and value == "other"):
                self.found[group][prop] = list(BOOLEAN) if (prop, value) == ("boolean", "yes") else "any" if prop == "boolean" else value
        elif total >= ENOUGH and prop in ("prefix", "separator", "order"):
            open_ones = [a for v in by.values() for a in v if prop not in rules.of(a, inv.module)]
            if open_ones:
                self.split.append(dict(group=group, prop=prop, by={k: [a for a in v if a in open_ones] for k, v in by.items()}))

    def of(self, a):
        return self.found.get(a.kind + (" run by a timer" if a.timer_only else ""), {})


def expected(a, inv, rules, habits):
    """{property: (value, source)} for one action: the rules, then the habit, then the official guidance."""
    out = {p: (v, "habit") for p, v in habits.of(a).items()}
    if a.timer_only and "prefix" not in out:
        out["prefix"] = ("Timer_", "official")
    out.setdefault("case", ("Pascal", "official"))
    out.update(rules.of(a, inv.module))
    return out


def form_findings(a, name, want, rules):
    """[(code, source, text)]: where the shape of `name` differs from what the rules or habits want."""
    out, val = [], lambda p: want[p][0] if p in want else None
    prefix, suffix = val("prefix") or "", val("suffix") or ""
    if prefix and not name.startswith(prefix):
        out.append(("F3", want["prefix"][1], "no prefix %s" % prefix))
    elif prefix == "" and "prefix" in want and want["prefix"][1] == "project":
        m = re.match(r"([A-Z]{2,4}_)", name)
        if m:
            out.append(("F3", want["prefix"][1], "prefix %s, the rule has none" % m[1]))
    if suffix and not name.endswith(suffix):
        out.append(("F3", want["suffix"][1], "no suffix %s" % suffix))
    core = bare(name, prefix, suffix)
    if val("case") == "Pascal" and not pascal(core):
        out.append(("F1", want["case"][1], "not PascalCase"))
    if not is_handler(a) and len(words(core)) > 1:
        sep = val("separator")
        if sep == "" and "_" in core:
            out.append(("F1", want["separator"][1], "has an underscore"))
        elif sep == "_" and "_" not in core:
            out.append(("F1", want["separator"][1], "no underscore between the parts"))
        order = order_of(core, rules.verbs)
        if val("order") in ("verb-first", "object-first") and order and order != val("order") and not a.boolean:
            out.append(("F4", want["order"][1], "%s, expected %s" % (order, val("order"))))
    if a.boolean and isinstance(val("boolean"), list) and not (words(core)[:1] and words(core)[0] in val("boolean")):
        out.append(("F5", want["boolean"][1], "a Boolean function that doesn't start with " + "/".join(val("boolean"))))
    if rules.language in ("english", "romaji") and not name.isascii():
        out.append(("F2", "project", "not written in Latin letters"))
    return out


def meaning_findings(a, inv):
    out = []
    if DEFAULT.match(a.name):
        out.append(("M1", "official", "default name"))
    m = re.match(r"(.*?\D)\d+$", a.name)
    if m and inv.clash(m[1], a) and not DEFAULT.match(a.name):
        out.append(("M4", "skill", "the number probably comes from a clash with " + inv.clash(m[1], a)))
    if a.writes and words(a.name)[:1] and words(a.name)[0] in ("Get", "Fetch", "Load", "Read", "Find", "Search", "List", "Is", "Has", "Can", "Check") \
            and not set(words(a.name)) & {"Create", "Update", "Delete", "Save", "Upsert", "Insert", "Reserve", "Register"}:
        out.append(("M3", "skill", "reads by its name, but writes: " + ", ".join(sorted(set(a.writes)))))
    return out
