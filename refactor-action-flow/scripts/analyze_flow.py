#!/usr/bin/env python3
"""Diagnose one action flow and list the parts worth extracting, from the PROBE text of InspectActionFlow.cs.

Usage:
    python analyze_flow.py probe.txt

Prints, for the agent to read: the flow as a list of nodes, the findings (official OutSystems guidance and
TrueChange messages) and the extraction candidates C1, C2… with the values that would go in and out.
Which candidates to propose, and their names, is the agent's judgement: see SKILL.md.

A candidate always has one way in. It is one of
  part    one way out: the flow goes on at the same node whichever path was taken inside
  tail    no way out: every path inside ends the flow, so the caller only needs an End after the call
  repeat  the same run of nodes in several places
Each says how to cut it out: "Extract to Action", or "copy and paste" when Service Studio refuses the range.
"""
import re
import sys
from collections import defaultdict

SCREEN_LIMIT, OTHER_LIMIT = 20, 40   # "Long undocumented flow" in the O11 code patterns: more nodes than this
MIN_NODES, MIN_REPEAT = 4, 2         # this skill's own choice, not OutSystems guidance

ENDS = {"End", "RaiseError", "WebDestination", "Destination", "ExternalSiteDestination", "Download"}
DATA = {"DataSet", "AdvancedQuery", "Aggregate", "SQL"}
SERVER = {"ExecuteAction", "ExecuteServerAction"}
LIST_WRITES = {"ListAppend", "ListAppendAll", "ListClear", "ListInsert", "ListRemove", "ListSort"}
KIND = {"DataSet": "Aggregate", "AdvancedQuery": "SQL", "RaiseError": "Raise Exception", "ErrorHandler": "Exception Handler",
        "WebDestination": "Destination", "FeedbackMessage": "Message", "ExecuteAction": "Server Action",
        "ExecuteClientAction": "Client Action", "JavascriptNode": "JavaScript", "ForEach": "For Each"}
HOW = {"extract": "Extract to Action", "paste": "copy and paste (Extract to Action refuses it: it doesn't end in one single exit)"}


class Node:
    def __init__(self, i, type_, label, x, y, disabled, size="0", key=""):
        self.size, self.key = size, key
        self.id, self.type, self.label, self.x, self.y, self.disabled = i, type_, label, int(x), int(y), disabled == "1"
        self.out, self.into = [], []          # (node id, edge kind)
        self.exprs, self.uses = [], []        # (role, text), (role, type, name, owner, node id, text of the expression)
        self.calls = self.calls_type = self.text = None
        self.own_label, self.reminder, self.messages = None, False, []


class Flow:
    def __init__(self, text):
        self.nodes, self.vars, self.path, edges = {}, {}, "", []
        for line in text.splitlines():
            p = line.rstrip("\r").split("|")
            n = self.nodes.get(p[1]) if len(p) > 1 else None
            if p[0] == "ACTION":
                self.path, self.kind, self.public, self.description = p[1], p[2], p[3] == "1", p[4]
            elif p[0] == "V":
                self.vars[p[2]] = dict(scope=p[1], type=re.sub(r" \(.*", "", p[3]), description=p[4])
            elif p[0] == "N":
                self.nodes[p[1]] = Node(*p[1:9])
            elif p[0] == "E":
                edges.append(p[1:4])
            elif n and p[0] == "K":
                n.calls, n.calls_type = p[2], p[3]
            elif n and p[0] == "T":
                n.reminder, n.text = p[2] == "1", p[3]
            elif n and p[0] == "L":
                n.own_label = p[2]
            elif n and p[0] == "X":
                n.exprs.append((p[2], line.rstrip("\r").split("|", 3)[3].replace("␊", "\n")))
            elif n and p[0] == "O":
                n.uses.append((p[2], p[3], p[4], p[5], p[6], n.exprs[-1][1] if n.exprs else ""))
            elif n and p[0] == "M":
                n.messages.append((p[2], p[3]))
        if not self.path or not self.nodes:
            sys.exit("No ACTION and N lines found. Pass the text after PROBE: of InspectActionFlow.cs.")
        self.comments = {i for i, n in self.nodes.items() if n.type == "Comment"}
        self.notes = defaultdict(list)        # node id -> the comments linked to it
        self.links = [(s, t) for s, t, _ in edges if s in self.comments]
        for s, t, k in edges:
            if s in self.comments:
                self.notes[t].append(self.nodes[s].text)
            else:
                self.nodes[s].out.append((t, k))
                self.nodes[t].into.append((s, k))
        self.logic = [i for i in self.nodes if i not in self.comments]
        self.roots = [i for i in self.logic if self.nodes[i].type in ("Start", "ErrorHandler")]
        self.is_screen = self.kind == "ClientScreenActionFlow"
        self.is_client = self.kind.startswith("Client")
        self.limit = SCREEN_LIMIT if self.is_screen or self.kind == "Preparation" else OTHER_LIMIT

    def reach(self, starts, stop=()):
        seen, todo = set(), [s for s in starts if s not in stop]
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo += [t for t, _ in self.nodes[i].out if t not in stop]
        return seen

    def loops(self):
        """For Each id -> the nodes of its body."""
        out = {}
        for i in self.logic:
            if self.nodes[i].type == "ForEach":
                body = self.reach([t for t, k in self.nodes[i].out if k == "C"], {i})
                out[i] = {b for b in body if i in self.reach([b])}
        return out

    def order(self):
        """The nodes in reading order: depth first, True and the loop body before what comes after."""
        seen, out = set(), []
        for r in sorted(self.roots, key=lambda i: self.nodes[i].type != "Start") + self.logic:
            todo = [r]
            while todo:
                i = todo.pop()
                if i not in seen:
                    seen.add(i)
                    out.append(i)
                    todo += [t for t, _ in reversed(self.nodes[i].out)]
        return out

    # ---- values ----

    def reads(self, i):
        """The values node i reads that a new action wouldn't see by itself: {name: node id or None}."""
        found, n = {}, self.nodes[i]
        for role, type_, name, _, src, text in n.uses:
            if src:                                                     # a node's output, or a handler's message
                m = re.search(r"\b" + re.escape(name) + r"\.((?:List\.Current)|\w+)", text)
                found[name + "." + m[1] if m else name] = src
            elif self.is_flow_var(name, type_) and not (role == "var" and text == name):
                found[name] = None
        return found

    def is_flow_var(self, name, type_):
        return name in self.vars and type_ in ("LocalVariable", "GenericInputParameter", "GenericOutputParameter", "InputParameter", "OutputParameter")

    def writes(self, i):
        """The flow's variables node i changes, and whether it sets the whole value."""
        found, n = {}, self.nodes[i]
        for role, type_, name, _, src, text in n.uses:
            if not src and self.is_flow_var(name, type_):
                if role == "var" and re.match(re.escape(name) + r"\b", text):
                    found[name] = found.get(name, False) or text == name
                elif n.calls in LIST_WRITES and text == name:
                    found.setdefault(name, False)
        return found

    def live(self, name, start, within=None):
        """Whether a path from start reads the variable before setting all of it."""
        seen, todo = set(), [start]
        while todo:
            i = todo.pop()
            if i in seen or (within is not None and i not in within):
                continue
            seen.add(i)
            if name in self.reads(i):
                return True
            if not self.writes(i).get(name):
                todo += [t for t, _ in self.nodes[i].out]
        return False

    def ports(self, region, entry, exit_):
        """What goes in and out of the region when it becomes an action, and the locals it needs of its own."""
        after = self.reach([exit_]) if exit_ else set()
        again = entry in after                                          # inside a loop: the region runs again
        ins, outs, used = set(), set(), {}
        for i in region:
            used.update(dict.fromkeys(self.writes(i)))
            for name, src in self.reads(i).items():
                if src is None:
                    used[name] = None
                elif src not in region:
                    ins.add(name)
        for i in after - region:
            outs |= {name for name, src in self.reads(i).items() if src in region}
        for name in used:
            written = any(name in self.writes(i) for i in region)
            if self.live(name, entry, region) and (again and written or self.used_outside(name, region)):
                ins.add(name)
            if written and (self.vars[name]["scope"] == "out" or exit_ and self.live(name, exit_)):
                outs.add(name)
        # The loop is outside: the current item goes in, because a list parameter doesn't bring its position along.
        for name in [v for v in ins if v in self.vars and self.vars[v]["type"].endswith("List") and v not in outs]:
            texts = [t for i in region for _, t in self.nodes[i].exprs if re.search(r"(?<![\w.])%s\b" % re.escape(name), t)]
            if texts and all(not re.search(r"(?<![\w.])%s\b(?!\.Current\b)" % re.escape(name), t) for t in texts) and not any(self.nodes[i].type == "ForEach" for i in region):
                ins = ins - {name} | {name + ".Current"}
        ins -= {v for v in ins if v.endswith(".Current") and v[:-len(".Current")] in ins}
        moved = {v for v in used if v not in ins | outs and v + ".Current" not in ins}
        return sorted(ins), sorted(outs), sorted(moved)

    def used_outside(self, name, region):
        return self.vars[name]["scope"] != "local" or any(name in self.reads(i) or name in self.writes(i) for i in self.logic if i not in region)

    # ---- candidates ----

    def check(self, region):
        """(kind, entry, exit) of a set of nodes, or a string saying why it can't be extracted as one action."""
        ends = {i for i in region if self.nodes[i].type == "End"}
        core = region - ends
        if not core:
            return "it has no nodes other than End"
        if core & set(self.roots):
            return "it contains Start or an Exception Handler"
        entries = {i for i in core if any(s not in region for s, _ in self.nodes[i].into) or not self.nodes[i].into}
        exits = {t for i in core for t, _ in self.nodes[i].out if t not in region}
        if len(entries) != 1:
            return "it has %d ways in: %s" % (len(entries), ", ".join(sorted(entries, key=int)))
        entry = entries.pop()
        if self.reach([entry], set(self.nodes) - region) != region:
            return "its nodes aren't all connected"
        stops = {i for i in core if self.nodes[i].type in ENDS and self.nodes[i].type != "RaiseError"}
        real = {t for t in exits if self.nodes[t].type != "End"}
        if not real:
            return "tail", entry, None
        if len(exits) > 1:
            return "it has %d ways out: %s" % (len(exits), ", ".join(sorted(exits, key=int)))
        if stops or ends:
            return "some paths end the flow inside it and others go on to %s" % next(iter(exits))
        return "part", entry, exits.pop()

    def method(self, region):
        """extract when Service Studio's Extract to Action can take the range, else paste.

        It refuses a range that ends in more than one place, or at a node with no way on, such as a Destination:
        "Make sure the ending elements have a single exit path" (seen on 11.55.102, 2026-12-23).
        """
        core = {i for i in region if self.nodes[i].type != "End"}
        exits = {t for i in core for t, _ in self.nodes[i].out if t not in core}
        return "extract" if len(exits) == 1 and all(self.nodes[i].out for i in core) else "paste"

    def size(self, region):
        return sum(self.nodes[i].type != "End" for i in region)

    def describe(self, region):
        kind, entry, exit_ = self.check(region)
        ins, outs, moved = self.ports(region, entry, exit_)
        return dict(kind=kind, entry=entry, exit=exit_, nodes=sorted(region, key=self.rank), ins=ins, outs=outs, moved=moved, size=self.size(region), method=self.method(region))

    @property
    def rank(self):
        if not hasattr(self, "_rank"):
            self._rank = {i: k for k, i in enumerate(self.order())}
        return self._rank.get

    def score(self, c, total):
        """Nodes saved in the caller, less what makes the new action hard to use. This skill's own weighting."""
        entry = self.nodes[c["entry"]]
        branch = any(k for _, k in entry.into) and (c["kind"] == "tail" or len(self.nodes[c["exit"]].into) > 1)
        shape = branch or (c["exit"] and entry.type in ("If", "Switch", "ForEach"))
        # A piece cut out of a straight run is an arbitrary cut, so it has to earn its place with few values.
        return ((c["size"] - 1) / (1 if shape else 2) - 2 * (len(c["ins"]) + len(c["outs"])) + (3 if shape else 0) + (3 if self.notes[c["entry"]] else 0)
                - 2 * max(0, c["size"] - self.limit) - 2 * max(0, c["size"] - int(total * .6)))

    def candidates(self):
        total, found, seen = self.size(set(self.logic)), [], set()
        loops = self.loops()
        for entry in self.logic:
            if entry in self.roots or self.nodes[entry].type in ENDS:
                continue
            below = self.reach([entry])
            for exit_ in [None] + sorted(below - {entry}, key=int):
                region = frozenset(self.reach([entry], {exit_} if exit_ else ()))
                # An End that other paths share stays behind: a call followed by that End does the same.
                region = frozenset(i for i in region if self.nodes[i].type != "End" or all(s in region for s, _ in self.nodes[i].into))
                if region in seen or self.size(region) < MIN_NODES:
                    continue
                seen.add(region)
                if isinstance(self.check(region), str):
                    continue
                if any((f in region) != (b in region) for f, body in loops.items() for b in body if region != body and not region < body):
                    continue                                            # cuts a loop in two
                c = self.describe(region)
                c["score"] = self.score(c, total)
                if c["score"] > 0:
                    found.append(c)
        found.sort(key=lambda c: (-c["score"], self.rank(c["entry"])))
        picked = []
        for c in found:                                                 # the best ones that don't overlap
            if not any(set(c["nodes"]) & set(p["nodes"]) for p in picked):
                picked.append(c)
        return picked

    def signature(self, i):
        n = self.nodes[i]
        if n.type == "Assign":
            return (n.type,) + tuple(t for r, t in n.exprs if r == "var")
        if n.type in ("If", "Switch", "ForEach", "Start", "ErrorHandler") or n.type in ENDS or n.type in DATA:
            return None
        return n.type, n.calls or ("" if n.type == "FeedbackMessage" else n.label)

    def repeats(self):
        """The same straight run of nodes in several places. The expressions that differ become inputs."""
        groups = defaultdict(list)
        for i in self.order():
            run, sig = [], []
            while i and self.signature(i) and i not in run and (not run or len(self.nodes[i].into) == 1):
                run.append(i)
                sig.append(self.signature(i))
                if len(run) >= MIN_REPEAT:
                    groups[tuple(sig)].append(list(run))
                i = self.nodes[i].out[0][0] if len(self.nodes[i].out) == 1 else None
        out, taken = [], set()
        for sig, runs in sorted(groups.items(), key=lambda g: (-len(g[0]) * len(g[1]), -len(g[0]))):
            free = []
            for r in runs:
                if not taken & set(r) and not any(set(r) & set(f) for f in free):
                    free.append(r)
            if len(free) < 2:
                continue
            for r in free:
                taken |= set(r)
            out.append(dict(kind="repeat", places=free, differ=self.differences(free), size=len(sig)))
        return out

    def differences(self, places):
        """The expressions that aren't the same in every place: [{node, k (its number in the node), texts}]."""
        out = []
        for ids in zip(*places):
            for k in range(max(len(self.nodes[i].exprs) for i in ids)):
                texts = [self.nodes[i].exprs[k][1] if k < len(self.nodes[i].exprs) else "" for i in ids]
                if len(set(texts)) > 1:
                    out.append(dict(node=ids[0], k=k, texts=texts))
        return out

    def blockers(self, region):
        """What the range does that parameters can't carry."""
        out = []
        for i in region:
            n = self.nodes[i]
            for role, type_, name, _, src, text in n.uses:
                changed = role == "var" and re.match(re.escape(name) + r"\b", text) or n.calls in LIST_WRITES
                if changed and src and src not in region:
                    out.append("node %s changes the output of node %s, which is outside" % (i, src))
                if changed and self.is_flow_var(name, type_) and re.match(re.escape(name) + r"\.Current\b", text) and self.used_outside(name, region):
                    out.append("node %s changes the current item of %s" % (i, name))
        out += ["it uses %s, a parameter, to hold a value of its own" % v for v in self.describe(region)["moved"] if self.vars[v]["scope"] != "local"]
        return sorted(set(out))

    # ---- findings ----

    def findings(self):
        """(code, official or truechange, node ids, detail)"""
        out, N = [], self.nodes
        total = len(self.logic)
        if total > self.limit:
            out.append(("long-flow", "official", [], "%d nodes, more than %d; %d comments" % (total, self.limit, len(self.comments))))
        if self.public and not self.description:
            out.append(("no-description", "official", [], "the action is public and has no description"))
        bare = [v for v, d in self.vars.items() if d["scope"] != "local" and not d["description"]]
        if self.public and bare:
            out.append(("no-parameter-description", "official", [], ", ".join(bare)))
        calls = [N[i].calls for i in self.logic]
        if self.public and {"CommitTransaction", "AbortTransaction"} & set(calls) and "transaction" not in self.description.lower():
            out.append(("transaction", "official", [i for i in self.logic if N[i].calls in ("CommitTransaction", "AbortTransaction")], "a public action manages the transaction and its description doesn't say so"))
        off = [i for i in self.logic if N[i].disabled]
        if off:
            out.append(("disabled", "official", off, "%d disabled nodes" % len(off)))
        dead = set(self.logic) - self.reach(self.roots)
        if dead:
            out.append(("unreachable", "official", sorted(dead, key=int), "not reachable from Start or an Exception Handler"))
        fixed = [i for i in self.logic if N[i].type in ("If", "Switch") and any(t.strip().lower() in ("true", "false") for _, t in N[i].exprs)]
        if fixed:
            out.append(("fixed-condition", "official", fixed, "a condition is always True or always False"))
        loops = self.loops()
        inside = set().union(*loops.values()) if loops else set()
        queries = [i for i in inside if N[i].type in DATA]
        if queries:
            out.append(("query-in-loop", "official", sorted(queries, key=int), "an Aggregate or SQL inside a For Each"))
        if self.is_client:
            server = [i for i in inside if N[i].type in SERVER]
            if server:
                out.append(("server-in-loop", "official", sorted(server, key=int), "a server request on every turn of a For Each"))
        counts = [i for i in self.logic if any(r == "cond" and re.search(r"\.Count\s*(=|<>|>)\s*0\b|\b0\s*(=|<>|<)\s*\S+\.Count\b", t) for r, t in N[i].exprs)]
        if counts:
            out.append(("empty-test", "official", counts, "tests Count against 0; List.Empty is faster"))
        blank = [i for i in self.logic if N[i].type in ("If", "Switch") and not N[i].own_label]
        if blank:
            out.append(("no-label", "official", blank, "no Label"))
        todo = [i for i in self.comments if N[i].reminder]
        if todo:
            out.append(("reminder", "official", todo, "; ".join(N[i].text for i in todo)))
        seen = defaultdict(list)
        for i in self.logic:
            for id_, text in N[i].messages:
                seen[id_, text].append(i)
        for (id_, text), ids in seen.items():
            out.append(("truechange:" + id_, "truechange", ids, text))
        return out


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    return Flow(text[text.index("ACTION|"):] if "ACTION|" in text else "")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    f = read(sys.argv[1])
    print("FLOW %s (%s)  %d nodes and %d comments; consider extracting above %d" % (f.path, f.kind, len(f.logic), len(f.comments), f.limit))
    for name, v in f.vars.items():
        print("  %s %s: %s %s" % (v["scope"], name, v["type"], v["description"]))
    print("\nNODES in reading order")
    for i in f.order():
        n = f.nodes[i]
        name = KIND.get(n.type, n.type)
        arrows = " ".join("%s%s" % ({"T": "True:", "F": "False:", "C": "Cycle:", "S": "When:", "O": "Otherwise:"}.get(k, ""), t) for t, k in n.out)
        called = " calls %s" % n.calls if n.calls and n.calls != n.label else ""
        print("  %s %s%s%s%s -> %s" % (i, name, " \"%s\"" % n.label if n.label != name else "", called, " [disabled]" if n.disabled else "", arrows or "-"))
        values = [t for r, t in n.exprs]
        if n.type == "Assign":
            values = ["%s = %s" % (values[k + 1], values[k]) for k in range(0, len(values) - 1, 2)]
        for t in values:
            print("       " + t)
        for t in f.notes[i]:
            print("       comment: " + t)
    for i in sorted(f.comments - {s for s, _ in f.links}, key=int):
        print("  %s comment on its own: %s" % (i, f.nodes[i].text))
    print("\nFINDINGS")
    for code, source, ids, text in f.findings():
        print("  %s (%s)%s %s" % (code, source, " nodes " + ",".join(ids) + ":" if ids else "", text))
    print("\nCANDIDATES")
    k = 0
    for c in f.candidates():
        k += 1
        print("  C%d %s, %d nodes: %s" % (k, c["kind"], c["size"], ",".join(c["nodes"])))
        print("     enters at %s, %s" % (c["entry"], "goes on at " + c["exit"] if c["exit"] else "ends the flow"))
        print("     cut out with: " + HOW[c["method"]])
        for b in f.blockers(set(c["nodes"])):
            print("     can't be extracted over MCP: " + b)
        print("     in: %s | out: %s%s" % (", ".join(c["ins"]) or "-", ", ".join(c["outs"]) or "-", " | locals of its own: " + ", ".join(c["moved"]) if c["moved"] else ""))
    for c in f.repeats():
        k += 1
        print("  C%d repeat, %d nodes in %d places: %s" % (k, c["size"], len(c["places"]), " / ".join(",".join(p) for p in c["places"])))
        print("     cut out with: " + HOW[f.method(set(c["places"][0]))])
        for d in c["differ"]:
            print("     differs at %s: %s" % (d["node"], " / ".join(d["texts"])))
    if not k:
        print("  none")


if __name__ == "__main__":
    main()
