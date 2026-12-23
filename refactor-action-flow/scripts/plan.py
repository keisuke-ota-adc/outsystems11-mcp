"""What an agreed or proposed extraction does to a flow: its ranges, checked, and its parameters, named.

Shared by render_proposal.py, which shows it, and build_extract.py, which does it.
"""
import re
import sys


def token(value):
    """Finds a value in an expression, not as part of a longer name."""
    return re.compile(r"(?<![\w.])" + re.escape(value) + r"\b")


def outside_strings(text, value, new):
    """Replace a value in an expression, leaving text literals alone."""
    return "".join(p if p.startswith('"') else token(value).sub(lambda m: new, p) for p in re.split(r'("(?:[^"]|"")*")', text))


def ports(flow, item, places, differ):
    """The parameters of the new action:
    dir in/out; value, the caller's expression; name; type if known; texts, what each place passes when that differs;
    bind, the name it has while the nodes are copied, so that the copy's expressions find it."""
    first, names, given = places[0], item.get("names", {}), list(item.get("inputs", []))
    out, used = [], set()

    def add(value, name, **more):
        if not re.fullmatch(r"[^\W\d]\w*", name):
            stop("%s: %s isn't a parameter name" % (item["name"], name))
        if name in used:
            stop("%s: two parameters are named %s. Name them in names or inputs." % (item["name"], name))
        used.add(name)
        out.append({**dict(value=value, name=name, bind=name, type="", texts=[], node="", k=-1, sets=""), **more})

    skip = {(d["node"], d["k"]) for d in differ}
    for v in first["ins"]:
        left = [t for i in first["nodes"] for k, (_, t) in enumerate(flow.nodes[i].exprs) if (i, k) not in skip and token(v).search(t)]
        if differ and not left:
            continue                                                    # only an expression that becomes an input reads it
        last = v.split(".")
        plain = v if v in flow.vars else last[0] + "Item" if last[-1] == "Current" else last[-1]
        if v in flow.vars and v in first["outs"]:                       # it changes inside: the output keeps the variable's name
            add(v, names.get(v + " in") or v + "In", dir="in", bind=v + "In", type=flow.vars[v]["type"], sets=v)
        else:
            var = v in flow.vars
            add(v, names.get(v, plain), dir="in", bind=v if var else names.get(v, plain), type=flow.vars[v]["type"] if var else "")
    for j, d in enumerate(differ):
        same = next((p for p in out if p["texts"] == d["texts"]), None)
        if same:
            same["also"] = same.get("also", []) + [(d["node"], d["k"])]
            continue
        if j >= len(given):
            stop("%s: inputs needs a name for each expression that differs: %s" % (item["name"], " / ".join(d["texts"])))
        add(d["texts"][0], given[j], dir="in", texts=d["texts"], node=d["node"], k=d["k"])
    for v in first["outs"]:
        if v in flow.vars:
            add(v, names.get(v, v), dir="out", bind=v, type=flow.vars[v]["type"])
        else:
            last = v.split(".")
            add(v, names.get(v, last[-1] if last[-1] != "Current" else last[0] + "Item"), dir="out", sets="give")
    return out


def stop(text):
    sys.exit("proposal.json: " + text)


def resolve(flow, proposal):
    """The proposal's items as ranges of node ids, checked against the flow."""
    listed = flow.candidates() + flow.repeats()
    items = []
    for item in proposal.get("extract", []):
        name = item.get("name") or stop("every item needs a name")
        c = {}
        if "candidate" in item:
            k = item["candidate"][1:]
            if not k.isdigit() or not 1 <= int(k) <= len(listed):
                stop("there is no candidate %s" % item["candidate"])
            c = listed[int(k) - 1]
        places = item.get("places") or ([item["nodes"]] if "nodes" in item else c.get("places") or [c.get("nodes") or stop(name + " needs candidate, nodes or places")])
        done = []
        for ids in places:
            ids = {str(i) for i in ids}
            if ids - set(flow.logic):
                stop("%s: not nodes of this flow: %s" % (name, ", ".join(sorted(ids - set(flow.logic)))))
            # Leaving out or adding the End nodes at the edge of a range changes nothing: take the ones only it reaches.
            ids |= {t for i in ids for t, _ in flow.nodes[i].out if flow.nodes[t].type == "End" and all(s in ids for s, _ in flow.nodes[t].into)} if len(places) == 1 else set()
            result = flow.check(ids)
            if isinstance(result, str):
                stop("%s can't be one action: %s" % (name, result))
            done.append(flow.describe(ids))
        differ = flow.differences([d["nodes"] for d in done]) if len(done) > 1 else []
        items.append(dict(item=item, places=done, ports=ports(flow, item, done, differ), blocked=flow.blockers(set(done[0]["nodes"]))))
    # Small ranges first: an inner range has to be extracted before the one around it.
    items.sort(key=lambda x: x["places"][0]["size"])
    for k, x in enumerate(items):
        for y in items[k + 1:]:
            for p in x["places"]:
                for q in y["places"]:
                    common = set(p["nodes"]) & set(q["nodes"])
                    if common and not {i for i in p["nodes"] if flow.nodes[i].type != "End"} <= set(q["nodes"]):
                        stop("%s and %s overlap without one containing the other" % (x["item"]["name"], y["item"]["name"]))
    return items
