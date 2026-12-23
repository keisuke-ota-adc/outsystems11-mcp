#!/usr/bin/env python3
"""Draw an extraction proposal for one action flow as an HTML page.

Usage:
    python render_proposal.py out.html probe.txt proposal.json

probe.txt is the PROBE text of InspectActionFlow.cs; proposal.json is what the agent decided after reading
analyze_flow.py's output (its fields are in SKILL.md). Every range is checked again here, and the values that
go in and out are worked out from the flow, so the page can't show a range that isn't extractable.

The page is tidy-action-flow's assets/preview.html, which draws flows; both skills are installed together.
"""
import json
import os
import sys
from collections import Counter

from analyze_flow import read
from plan import resolve

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tidy-action-flow", "assets", "preview.html")
COL, ROW = 1828, 1371

FINDINGS = {
    "long-flow": "ノードが {total} 個あり、目安の {limit} 個を超えています。",
    "no-description": "公開しているアクションに Description がありません。",
    "no-parameter-description": "公開しているアクションの Input / Output Parameter に Description がありません：{text}",
    "transaction": "公開しているアクションがトランザクションを確定または取り消しますが、Description に書かれていません。",
    "disabled": "無効にしたノードが残っています。",
    "unreachable": "Start からも Exception Handler からもたどれないノードがあります。",
    "fixed-condition": "条件がいつも True か、いつも False です。通らない分岐があります。",
    "query-in-loop": "For Each の中で Aggregate か SQL を実行しています。繰り返しの回数だけデータベースを読みます。",
    "server-in-loop": "For Each の中で Server Action を呼んでいます。繰り返しの回数だけサーバーと通信します。",
    "empty-test": "リストが空かどうかを Count で調べています。List.Empty を使うほうが速くなります。",
    "no-label": "If か Switch に Label がありません。",
    "reminder": "リマインダーのコメントが残っています：{text}",
    "truechange:ConsecutiveServerInteractions": "このアクションは Server Action を 2 回以上呼んでいます。1 つの Server Action にまとめると、サーバーとの通信が 1 回で済みます。",
}


def down(nodes, edges):
    """For the main path: the branch of each If the developer drew downwards."""
    out = []
    for i, n in nodes.items():
        if n["type"] == "If":
            ways = [e for e in edges if e["s"] == i]
            if ways:
                e = min(ways, key=lambda e: (nodes[e["t"]]["b"][1] <= n["b"][1], abs(nodes[e["t"]]["b"][0] - n["b"][0])))
                out.append(dict(id=i, down="True" if e["k"] == "T" else "False", why=""))
    return out


def result(flow, nodes, edges, items):
    """The flow once every item is extracted, on a compact grid that keeps the developer's columns and rows."""
    nodes = {i: dict(n) for i, n in nodes.items()}
    edges, now = [dict(e) for e in edges], {i: i for i in nodes}
    call = "ExecuteClientAction" if flow.is_client else "ExecuteAction"
    for k, x in enumerate(items):
        for j, p in enumerate(x["places"]):
            new, old = "p%d_%d" % (k, j), {now[i] for i in p["nodes"]}
            x0, y0 = nodes[now[p["entry"]]]["b"]
            for i in now:
                if now[i] in old:
                    now[i] = new
            now[new] = new
            for e in edges:
                e["s"], e["t"] = new if e["s"] in old else e["s"], new if e["t"] in old else e["t"]
            for i in old:
                nodes.pop(i, None)
            edges = [e for e in edges if not (e["s"] == e["t"] == new)]
            edges = [e for n, e in enumerate(edges) if e["s"] != new or (e["s"], e["t"]) not in [(f["s"], f["t"]) for f in edges[:n]]]
            for e in edges:
                if e["s"] == new:
                    e["k"] = ""
            nodes[new] = dict(type=call, label=x["item"]["name"], b=[x0, y0], why="切り出し案 %d のアクションを呼び出すノードです。" % (k + 1), region=k)
            if not any(e["s"] == new for e in edges):
                nodes[new + "e"] = dict(type="End", label="End", b=[x0, y0 + ROW // 2], why="呼び出しのあとで流れを終える End です。")
                now[new + "e"] = new + "e"
                edges.append(dict(s=new, t=new + "e", k=""))
    edges = [e for e in edges if e["s"] in nodes and e["t"] in nodes]
    for axis, step in ((0, COL), (1, ROW)):
        ranks, last, rank = {}, None, -1
        rows = {n["b"][axis] for n in nodes.values() if axis == 0 or n["type"] != "Comment"}
        for v in sorted({n["b"][axis] for n in nodes.values()}):
            if v not in rows and (last is None or v - last > 300):
                ranks[v] = (rank + .5) * step                           # a comment between two rows takes no row
                continue
            if last is None or v - last > 300:
                rank, last = rank + 1, v
            ranks[v] = rank * step
        for n in nodes.values():
            n["b"] = list(n["b"])
            n["b"][axis] = ranks[n["b"][axis]]
    for n in nodes.values():
        n["a"] = n["b"]
    return dict(nodes=nodes, edges=edges, ifs=down(nodes, edges), labels=[], size=None, spacing="",
                regions=[dict(places=[[i for i, n in nodes.items() if n.get("region") == k]]) for k in range(len(items))])


def build(flow, proposal):
    items = resolve(flow, proposal)
    nodes = {}
    for i, n in flow.nodes.items():
        nodes[i] = dict(type=n.type, label=n.label if i not in flow.comments else (n.text or n.label), b=[n.x, n.y], a=[n.x, n.y], detail=[t for _, t in n.exprs])
        if n.type == "Assign":
            nodes[i]["detail"] = ["%s = %s" % (n.exprs[k + 1][1], n.exprs[k][1]) for k in range(0, len(n.exprs) - 1, 2)]
    edges = [dict(s=i, t=t, k=k) for i in flow.logic for t, k in flow.nodes[i].out] + [dict(s=s, t=t, k="") for s, t in flow.links]
    out = []
    for k, x in enumerate(items):
        item, first = x["item"], x["places"][0]
        for p in x["places"]:
            for i in p["nodes"]:
                nodes[i].setdefault("why", "")
                nodes[i]["why"] += "切り出し案 %d「%s」に入ります。" % (k + 1, item["name"])
        ins = [dict(value=p["value"], name=p["name"], type=p["type"]) for p in x["ports"] if p["dir"] == "in" and not p["texts"]]
        differ = [dict(name=p["name"], node=p["node"], texts=p["texts"]) for p in x["ports"] if p["texts"]]
        outs = [dict(value=p["value"], name=p["name"], type=p["type"]) for p in x["ports"] if p["dir"] == "out"]
        out.append(dict(name=item["name"], description=item.get("description", ""), why=item.get("why", ""), caution=item.get("caution", ""),
                        kind="repeat" if len(x["places"]) > 1 else first["kind"], size=first["size"], places=[p["nodes"] for p in x["places"]],
                        entry=first["entry"], exit=first["exit"], ins=ins, outs=outs, moved=first["moved"], differ=differ, method=first["method"], blocked=x["blocked"],
                        pick=[[i for i in p["nodes"] if first["method"] == "paste" or flow.nodes[i].type != "End"] for p in x["places"]]))
    after = result(flow, nodes, edges, items)
    listed = flow.candidates() + flow.repeats()
    skipped = []
    for s in proposal.get("skip", []):
        c = listed[int(s["candidate"][1:]) - 1] if "candidate" in s else {}
        skipped.append(dict(why=s.get("why", ""), nodes=[str(i) for i in s.get("nodes") or c.get("nodes") or sum(c.get("places", []), [])]))
    said = proposal.get("findings", {})
    findings = []
    for code, source, ids, text in flow.findings():
        findings.append(dict(source=source, nodes=ids, text=said.get(code) or FINDINGS.get(code, text).format(total=len(flow.logic), limit=flow.limit, text=text)))
    return dict(mode="proposal", name=flow.path, light=False, nodes=nodes, edges=edges, ifs=down({i: n for i, n in nodes.items() if i in flow.logic}, edges),
                labels=[], size=None, spacing="", regions=[dict(places=p["places"]) for p in out], proposals=out, findings=findings,
                skipped=skipped, summary=proposal.get("summary", ""), result=after if out else None,
                count=[len(flow.logic), sum(n["type"] != "Comment" for n in after["nodes"].values()), flow.limit])


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    if not os.path.exists(TEMPLATE):
        sys.exit("The tidy-action-flow skill isn't installed next to this one: " + os.path.normpath(TEMPLATE))
    with open(sys.argv[3], encoding="utf-8-sig") as f:
        proposal = json.load(f)
    data = build(read(sys.argv[2]), proposal)
    with open(TEMPLATE, encoding="utf-8") as f:
        page = f.read()
    # "<" is escaped so that a label can't close the script element the JSON sits in.
    page = page.replace("フロー整列プレビュー", "切り出しの提案", 1).replace("__DATA__", json.dumps([data], ensure_ascii=False).replace("<", "\\u003c"), 1)
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    kinds = Counter(p["kind"] for p in data["proposals"])
    print("wrote %s: %d nodes -> %d, %s" % (sys.argv[1], data["count"][0], data["count"][1], dict(kinds)))


if __name__ == "__main__":
    main()
