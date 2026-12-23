#!/usr/bin/env python3
"""Render the PROBE output of examples/TidyActionFlow.cs as a before/after HTML page.

Usage:
    python render_preview.py out.html probe1.txt [probe2.txt ...]

Each probe file holds the text after "PROBE:" for one action or several (each starting at its
ACTION line). The line formats are listed at the top of TidyActionFlow.cs.

This script turns the probe text into JSON, with the lambda's English reasons put into Japanese, and
places it in ../assets/preview.html, which does the drawing. The page is one file and loads nothing
from the network, so a module's names stay on the machine.
"""
import json
import os
import re
import sys

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "preview.html")

# The reasons TidyActionFlow.cs gives, in Japanese. A reason missing here is shown as the lambda wrote it.
BRANCH = {
    "raises an exception": "例外を投げて終わる",
    "shows an error message": "Error のメッセージを出して終わる",
    "ends early": " 3 ノード以内で終わる",
    "skips to the merge point": "途中のノードを通らずに合流点へ進む",
}
REASONS = {
    "main path": "本線：Start と同じ列に、流れの順で並べます",
    "flow order": "流れの順：前のノードに続けて置きます",
    "main End: on the lowest row": "本線の End：フローのいちばん下の行に置きます",
    "merge point: below the branches that meet there": "合流点：集まる分岐の下に置きます",
    "short branch that ends on its own: kept on its If's row": "短く終わる分岐：If と同じ行に並べます",
    "For Each body: to the right of its loop": "For Each の中身：For Each の右に置きます",
    "after the loop: below the whole loop body": "ループを抜けた先：For Each の中身の下に置きます",
    "Switch condition: to the right, in condition order": "Switch の条件：条件の順に右へ置きます",
    "Switch condition whose branch ends abnormally: moved to the right end": "異常で終わる Switch の条件：右端に寄せます",
    "outside the If/Switch/loop structure: below the node before it": "If・Switch・For Each の外にあるノード：前のノードの下に置きます",
    "exception handler path: its own columns to the right": "例外ハンドラーの流れ：右の別の列に置きます",
    "not reachable from Start: parked in a column of its own": "Start からたどれないノード：別の列に置きます",
    "was above the node before it: moved down": "前のノードより上にあったノード：下へ動かします",
    "overlapped another node: moved down": "ほかのノードと重なっていたノード：下へ動かします",
    "comment: one column left of the node it is linked to": "コメント：つながっているノードの左に置きます",
    "comment: keeps its offset from the nearest node": "コメント：いちばん近いノードとの位置関係を保ちます",
    "comment overlapped a node: moved sideways": "ノードと重なっていたコメント：横へ動かします",
    "follows the nodes around it": "まわりのノードに合わせて動かします",
}


def branch_reason(text):
    """Why an If sends this branch down: "False ends early", "default: ..."."""
    if text == "default" or text == "default: neither branch ends abnormally":
        return "異常で終わる分岐がないので、標準の向きにします。"
    m = re.fullmatch(r"default: both branches score the same \((.*)\)", text)
    if m:
        return f"True も False も{BRANCH.get(m[1], m[1])}ので、標準の向きにします。"
    m = re.fullmatch(r"(True|False) (.*)", text)
    if m and m[2] in BRANCH:
        return f"{m[1]} 側は{BRANCH[m[2]]}ためです。"
    return text


def node_reason(text):
    m = re.fullmatch(r"side branch of (.*): (default.*|(?:True|False) .*)", text)
    if m:
        return f"「{m[1]}」の横に置く分岐です。{branch_reason(m[2])}"
    m = re.fullmatch(r"comment: (.*) the node it is linked to", text)
    if m and text not in REASONS:
        return "コメント：つながっているノードのそばに置きます"
    return REASONS.get(text, text)


def spacing_text(col, row, source):
    if source == "measured":
        why = "整える前のフローの間隔を引き継ぎます"
    elif source.startswith("default:"):
        why = "整える前のフローに重なりか上向きの線があるため、標準の間隔を使います"
    else:
        why = "標準の間隔を使います"
    return f"列の幅は {col}、行の高さは {row} です。{why}。"


def split_actions(path):
    """One probe file may hold several actions; each starts at its ACTION line."""
    blocks = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if line.startswith("ACTION|"):
                blocks.append([])
            if blocks:
                blocks[-1].append(line.rstrip("\r\n"))
    return blocks


def parse(lines):
    """One action's probe lines as the object assets/preview.html draws, or None for a summary-only probe."""
    a = {"name": "", "light": False, "nodes": {}, "edges": [], "ifs": [], "labels": [], "size": None, "spacing": ""}
    for line in lines:
        p = line.split("|")
        rest = "|".join(p[2:])
        if p[0] == "ACTION":
            a["name"], a["light"] = p[1], "light=True" in rest
        elif p[0] == "M":
            a[p[1]] = dict(overlaps=int(p[2]), upward=int(p[3]), crossings=int(p[4]),
                           through=int(p[5]) if len(p) > 5 else None)
        elif p[0] == "N":
            a["nodes"][p[1]] = dict(type=p[2], label=re.sub(r" \(Nodes\..*", "", p[3]),
                                    b=[int(p[4]), int(p[5])], a=[int(p[6]), int(p[7])])
        elif p[0] == "E":
            a["edges"].append(dict(s=p[1], t=p[2], k=p[3]))
        elif p[0] == "S":
            a["spacing"] = spacing_text(p[1], p[2], "|".join(p[3:]))
        elif p[0] == "W":
            a["size"] = [int(v) for v in p[1:5]]
        elif p[0] == "D":
            a["ifs"].append(dict(id=p[1], down=p[2].split(" ")[0], why=branch_reason("|".join(p[3:]))))
        elif p[0] == "R" and p[1] in a["nodes"]:
            a["nodes"][p[1]]["why"] = node_reason(rest)
        elif p[0] == "L":
            a["labels"].append(dict(id=p[1], text=rest))
    return a if a["nodes"] and "before" in a and "after" in a else None


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    actions = [a for path in sys.argv[2:] for a in map(parse, split_actions(path)) if a]
    if not actions:
        sys.exit("No action with N lines found. Run the lambda with --action; --screen gives summary lines only.")
    with open(TEMPLATE, encoding="utf-8") as f:
        page = f.read()
    # "<" is escaped so that a label can't close the script element the JSON sits in.
    data = json.dumps(actions, ensure_ascii=False).replace("<", "\\u003c")
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        f.write(page.replace("__DATA__", data, 1))
    print("wrote", sys.argv[1])


if __name__ == "__main__":
    main()
