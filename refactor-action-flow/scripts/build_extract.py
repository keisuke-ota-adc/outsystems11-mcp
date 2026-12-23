#!/usr/bin/env python3
"""Print the applyModelApiCode lambda that extracts the agreed items of a proposal, ready to paste as `code`.

Usage:
    python build_extract.py probe.txt proposal.json                     # a trial: reports, saves nothing
    python build_extract.py probe.txt proposal.json --only NAME NAME    # some of the items
    python build_extract.py probe.txt proposal.json --only NAME --apply

probe.txt and proposal.json are the ones render_proposal.py drew the page from, so what is extracted is what the
user saw. The lambda is ../assets/ExtractActions.cs. Pass the imports this script prints on stderr with the code.
"""
import json
import os
import re
import sys

from analyze_flow import read
from build_lambda import IMPORTS as READ_IMPORTS, compact
from plan import outside_strings, resolve, stop, token

IMPORTS = ["OutSystems.Model", "OutSystems.Model.Expressions"] + READ_IMPORTS
LAMBDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "ExtractActions.cs")


def cs(value):
    """A C# literal."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "new List<string> { " + ", ".join(map(cs, value)) + " }" if value else "new List<string>()"
    out = "".join(c if " " <= c <= "~" and c not in '"\\' else "\\u%04x" % ord(c) if ord(c) < 0x10000 else "\\U%08x" % ord(c) for c in value)
    return '"' + out + '"'


def table(name, shape, rows):
    kind = "List<(%s)>" % ", ".join("%s %s" % f for f in shape)
    return "    var %s = new %s { %s };" % (name, kind, ", ".join("(" + ", ".join(map(cs, r)) + ")" for r in rows))


def data(flow, items, apply):
    S, B, I, L = "string", "bool", "int", "List<string>"
    names = {x["item"]["name"] for x in items}
    done = {}                                                           # node id -> the item that already took it
    places, ports, passes, texts, rereads, moved = [], [], [], [], [], []
    for x in items:
        name, first = x["item"]["name"], x["places"][0]
        if x["blocked"]:
            stop("%s can't be extracted over MCP: %s" % (name, "; ".join(x["blocked"])))
        if len(x["places"]) > 1 and any(p["dir"] == "out" and p["sets"] for p in x["ports"]):
            stop("%s can't be extracted over MCP: its places hand over the output of a node" % name)
        for v in flow.vars:                                             # the copy's expressions find parameters by the variable's name
            for p in x["ports"]:
                if p["name"] == v and p["value"] != v:
                    stop("%s: the parameter %s has the name of another variable of the flow" % (name, v))
        for k, p in enumerate(x["places"]):
            places.append((name, k, k == 0, p["entry"], p["nodes"]))
            passes += [(name, k, q["name"], q["texts"][k] if q["texts"] else q["value"]) for q in x["ports"] if q["dir"] == "in"]
        said = x["item"].get("descriptions", {})
        ports += [(name, q["dir"], q["value"], q["bind"], q["name"], q["sets"], said.get(q["name"], "")) for q in x["ports"]]
        gone_too = set(done) | {i for p in x["places"] for i in p["nodes"]}
        moved += [(name, v, not flow.used_outside(v, gone_too)) for v in first["moved"]]
        fixed = {at: q for q in x["ports"] if q["texts"] for at in [(q["node"], q["k"])] + q.get("also", [])}
        outside = [q for q in x["ports"] if q["dir"] == "in" and not q["texts"] and q["value"] not in flow.vars]
        for i in first["nodes"]:
            for k, (_, text) in enumerate(flow.nodes[i].exprs):
                new = text
                if (i, k) in fixed:
                    new = fixed[i, k]["name"]
                else:
                    for q in sorted(outside, key=lambda q: -len(q["value"])):
                        new = outside_strings(new, q["value"], q["name"])
                bound = any(q["value"] in flow.vars and token(q["value"]).search(text) for q in x["ports"]) or any(token(v).search(text) for v in first["moved"])
                if new != text or bound:
                    if i in done:
                        stop("%s reads values from outside in %s, which is extracted first. Extract %s alone, then read the flow again." % (name, done[i], done[i]))
                    texts.append((name, i, k, new))
        gone = set(first["nodes"])
        for q in x["ports"]:
            if q["dir"] == "out" and q["sets"]:
                for i in flow.logic:
                    for k, (_, text) in enumerate(flow.nodes[i].exprs):
                        if i not in gone and token(q["value"]).search(text):
                            if i in done or any(i in p["nodes"] for y in items if y is not x for p in y["places"]) or any(r[1:3] == (i, k) for r in rereads):
                                stop("%s hands over %s to a node that another item takes. Extract %s alone, then read the flow again." % (name, q["value"], name))
                            rereads.append((name, i, k, outside_strings(text, q["value"], "\x01." + q["name"])))
        for p in x["places"]:
            for i in p["nodes"]:
                done.setdefault(i, name)
    if not all(n.key for n in flow.nodes.values()):
        stop("the probe has no node keys. Read the flow again with this version of InspectActionFlow.cs.")
    known = [(i, n.key, "%s %s %s" % (n.type, n.size, "+".join(sorted([t for t, _ in n.out] + [t for s, t in flow.links if s == i])))) for i, n in flow.nodes.items()]
    return "\n".join([
        "    var apply = %s;" % cs(apply), "    var actionPath = %s;" % cs(flow.path),
        table("known", [(S, "id"), (S, "key"), (S, "shape")], known),
        table("items", [(S, "name"), (S, "description")], [(x["item"]["name"], x["item"].get("description", "")) for x in items]),
        table("places", [(S, "item"), (I, "number"), (B, "first"), (S, "entry"), (L, "ids")], places),
        table("ports", [(S, "item"), (S, "dir"), (S, "value"), (S, "bind"), (S, "name"), (S, "sets"), (S, "description")], ports),
        table("passes", [(S, "item"), (I, "place"), (S, "param"), (S, "text")], passes),
        table("texts", [(S, "item"), (S, "id"), (I, "k"), (S, "text")], texts),
        table("rereads", [(S, "item"), (S, "id"), (I, "k"), (S, "text")], rereads),
        table("moved", [(S, "item"), (S, "name"), (B, "drop")], moved)])


def build(flow, proposal, only, apply):
    items = resolve(flow, proposal)
    missing = set(only) - {x["item"]["name"] for x in items}
    if missing:
        stop("no item named " + ", ".join(sorted(missing)))
    items = [x for x in items if not only or x["item"]["name"] in only]
    if not items:
        stop("nothing to extract")
    with open(LAMBDA, encoding="utf-8") as f:
        src = f.read()
    head, _, body = src[src.index("eSpace =>"):].partition("    //DATA\n")
    def short(code):
        return re.sub(r"OutSystems\.Model\.(?:Expressions\.)?(?!Logic\.|UI\.)", "", re.sub(r";  +//.*", ";", compact(code)))
    return short(head) + "\n" + data(flow, items, apply) + "\n" + short(body)


def main():
    args, apply, only = sys.argv[1:], "--apply" in sys.argv, []
    args = [a for a in args if a != "--apply"]
    if "--only" in args:
        only = args[args.index("--only") + 1:]
        args = args[:args.index("--only")]
    if len(args) != 2:
        sys.exit(__doc__)
    with open(args[1], encoding="utf-8-sig") as f:
        proposal = json.load(f)
    sys.stdout.reconfigure(encoding="utf-8")
    code = build(read(args[0]), proposal, only, apply)
    print("imports: " + str(IMPORTS).replace("'", '"'), file=sys.stderr)
    print(code)


if __name__ == "__main__":
    main()
