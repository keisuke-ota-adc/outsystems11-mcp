#!/usr/bin/env python3
"""Render the PROBE output of examples/TidyActionFlow.cs as a before/after HTML page.

Usage:
    python render_preview.py out.html probe1.txt [probe2.txt ...]

Each probe file holds the text after "PROBE:" for one action or several (each starting at its
ACTION line): the ACTION, M, N and E lines, plus the
optional C, S, D, R and L lines: nodes moved, spacing, the branch each If sends down,
the reason each moved node moved, and suggested If labels).
The drawing places each node at its Model API position and joins connectors with
straight lines. Studio draws nodes and connectors its own way, so read it as a
check of placement (overlaps, direction, branches), not as a screenshot.
"""
import html
import sys

SCALE = 0.045          # px per Model API unit
NODE_W, NODE_H = 1500, 560
NEAR_X, NEAR_Y = 914, 685
PAD = 40

COLORS = {
    "Start": "#2f7d4f", "End": "#555", "If": "#b5651d", "Switch": "#b5651d",
    "ForEach": "#6b4fa3", "ErrorHandler": "#b03030", "Comment": "#c9a227",
}


def split_actions(path):
    """One probe file may hold several actions; each starts at its ACTION line."""
    blocks, cur = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("ACTION|") and cur:
                blocks.append(cur)
                cur = []
            cur.append(line)
    if cur:
        blocks.append(cur)
    return blocks


def parse(lines):
    action, metrics, nodes, edges = "", {}, {}, []
    extra = {"C": None, "S": None, "W": None, "D": [], "R": [], "L": []}
    if True:
        for line in lines:
            p = line.rstrip("\n").split("|")
            if p[0] == "ACTION":
                action = p[1] + "  (" + p[2] + ")"
            elif p[0] == "M":
                metrics[p[1]] = dict(overlaps=int(p[2]), upward=int(p[3]), crossings=int(p[4]),
                                     through=int(p[5]) if len(p) > 5 else None)
            elif p[0] == "N":
                label = p[3].split(" (")[0]
                nodes[p[1]] = dict(type=p[2], label=label, b=(int(p[4]), int(p[5])), a=(int(p[6]), int(p[7])))
            elif p[0] == "E":
                edges.append((p[1], p[2], p[3]))
            elif p[0] in ("C", "S", "W"):
                extra[p[0]] = p[1:]
            elif p[0] in ("D", "R", "L"):
                extra[p[0]].append((p[1], "|".join(p[2:])))
    return action, metrics, nodes, edges, extra


def reasons(nodes, extra):
    """The judgement behind the preview: spacing, If directions, moved nodes, label suggestions."""
    def name(i):
        return html.escape(nodes[i]["label"] if i in nodes else i)
    out = []
    if extra["C"]:
        out.append(f'<p>動かすノード：{extra["C"][0]} / {extra["C"][1]}</p>')
    if extra["S"]:
        out.append(f'<p>列の幅 {extra["S"][0]}、行の高さ {extra["S"][1]}（{html.escape(extra["S"][2])}）</p>')
    if extra["W"] and len(extra["W"]) >= 4:
        bw, bh, aw, ah = (int(v) for v in extra["W"][:4])
        out.append(f"<p>フローの大きさ（幅 × 高さ）：{bw} × {bh} → {aw} × {ah}</p>")
    if extra["D"]:
        out.append("<h3>If ごとの判断</h3><ul>" + "".join(
            f"<li>{name(i)}：{html.escape(w.split('|')[0])}（{html.escape('|'.join(w.split('|')[1:]))}）</li>" for i, w in extra["D"]) + "</ul>")
    if extra["R"]:
        out.append("<h3>動かしたノードと理由</h3><ul>" + "".join(
            f"<li>{name(i)}：{html.escape(w)}</li>" for i, w in extra["R"]) + "</ul>")
    if extra["L"]:
        out.append("<h3>Label の提案（同意したときだけ設定）</h3><ul>" + "".join(
            f"<li>{name(i)} → {html.escape(w)}</li>" for i, w in extra["L"]) + "</ul>")
    return '<div class="why">' + "".join(out) + "</div>" if out else ""


def panel(title, m, nodes, edges, key):
    xs = [n[key][0] for n in nodes.values()]
    ys = [n[key][1] for n in nodes.values()]
    minx, miny = min(xs) - NODE_W, min(ys) - NODE_H
    w = (max(xs) - minx + NODE_W) * SCALE + PAD
    h = (max(ys) - miny + NODE_H) * SCALE + PAD

    def pt(n):
        x, y = nodes[n][key]
        return (x - minx) * SCALE + PAD / 2, (y - miny) * SCALE + PAD / 2

    out = [f'<svg width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           '<path d="M0,0 L10,5 L0,10 z" fill="#888"/></marker></defs>']
    for s, t, k in edges:
        (x1, y1), (x2, y2) = pt(s), pt(t)
        color = {"T": "#2f7d4f", "F": "#b03030", "C": "#6b4fa3"}.get(k, "#999")
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="1.5" marker-end="url(#arr)"/>')
        if k:
            out.append(f'<text x="{(x1 + x2) / 2 + 4:.1f}" y="{(y1 + y2) / 2:.1f}" font-size="10" fill="{color}">{k}</text>')
    hw, hh = NODE_W * SCALE / 2, NODE_H * SCALE / 2
    for nid, n in nodes.items():
        x, y = pt(nid)
        c = COLORS.get(n["type"], "#3d6fb6")
        if n["type"] in ("If", "Switch"):
            out.append(f'<polygon points="{x:.1f},{y - hh:.1f} {x + hw:.1f},{y:.1f} {x:.1f},{y + hh:.1f} {x - hw:.1f},{y:.1f}" fill="#fff" stroke="{c}" stroke-width="1.5"/>')
        elif n["type"] in ("Start", "End"):
            out.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{hw * 0.6:.1f}" ry="{hh:.1f}" fill="{c if n["type"] == "End" else "#fff"}" stroke="{c}" stroke-width="1.5"/>')
        else:
            fill = "#fff8dc" if n["type"] == "Comment" else "#fff"
            out.append(f'<rect x="{x - hw:.1f}" y="{y - hh:.1f}" width="{2 * hw:.1f}" height="{2 * hh:.1f}" rx="4" fill="{fill}" stroke="{c}" stroke-width="1.5"/>')
        label = html.escape(n["label"][:22])
        tc = "#fff" if n["type"] == "End" else "#222"
        out.append(f'<text x="{x:.1f}" y="{y + 3:.1f}" font-size="9" text-anchor="middle" fill="{tc}">{label}</text>')
    # Red badge where several nodes sit on top of each other.
    seen = set()
    for a, na in nodes.items():
        if a in seen:
            continue
        group = [b for b, nb in nodes.items()
                 if abs(na[key][0] - nb[key][0]) < NEAR_X and abs(na[key][1] - nb[key][1]) < NEAR_Y]
        if len(group) > 1:
            seen.update(group)
            x, y = pt(a)
            out.append(f'<circle cx="{x + hw:.1f}" cy="{y - hh:.1f}" r="10" fill="#d62728"/>'
                       f'<text x="{x + hw:.1f}" y="{y - hh + 4:.1f}" font-size="11" text-anchor="middle" fill="#fff">{len(group)}</text>')
    out.append("</svg>")
    cap = f'重なり {m["overlaps"]} 組 ・ 上向きの線 {m["upward"]} 本 ・ 線の交差 {m["crossings"]} か所'
    if m.get("through") is not None:
        cap += f' ・ ノードを通る線 {m["through"]} 本'
    return f'<figure><figcaption><b>{title}</b><br>{cap}</figcaption>{"".join(out)}</figure>'


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    parts = []
    for block in (b for path in sys.argv[2:] for b in split_actions(path)):
        action, m, nodes, edges, extra = parse(block)
        if "before" not in m or not nodes:
            continue
        parts.append(f'<section><h2>{html.escape(action)}</h2><div class="row">'
                     + panel("整える前", m["before"], nodes, edges, "b")
                     + panel("整えた後（プレビュー）", m["after"], nodes, edges, "a")
                     + "</div>" + reasons(nodes, extra) + "</section>")
    page = ('<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><title>Tidy preview</title><style>'
            'body{font-family:system-ui,sans-serif;margin:24px;color:#222}'
            '.row{display:flex;gap:32px;align-items:flex-start;flex-wrap:wrap}'
            'figure{margin:0;border:1px solid #ddd;border-radius:8px;padding:12px;background:#fafafa}'
            'figcaption{font-size:13px;margin-bottom:8px}h2{font-size:16px;margin-top:32px}'
            '.note{font-size:12px;color:#666}.why{font-size:13px;margin-top:12px}.why h3{font-size:14px;margin:12px 0 4px}</style></head><body>'
            '<h1 style="font-size:18px">フローの整列のプレビュー</h1>'
            '<p class="note">ノードは Model API の座標に置き、つながりは直線で結んでいます。Service Studio の実際の描き方とは異なります。'
            '赤い丸の数字は、同じ位置に重なっているノードの数です。T は If の True、F は False の線です。</p>'
            + "".join(parts) + "</body></html>")
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(page)
    print("wrote", sys.argv[1])


if __name__ == "__main__":
    main()
