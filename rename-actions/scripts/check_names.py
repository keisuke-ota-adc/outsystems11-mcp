#!/usr/bin/env python3
"""Check a naming proposal and print it as Markdown for the chat.

Usage:
    python check_names.py inventory.txt proposal.json [outsystems-naming.json]

inventory.txt is the PROBE text of InventoryActions.cs, proposal.json what the agent decided after reading
analyze_names.py's output (its fields are in SKILL.md). Without a last argument the rules come from
outsystems-naming.json in the current folder, if there is one. A name that is taken or breaks one of the
project's rules is refused, so it can't be proposed. Run it again when the user gives another name.
"""
import json
import re
import sys
from collections import Counter

from naming import DEFAULT, KINDS, Habits, expected, form_findings, kept, load, read

CODES = {
    "M1": ("official", "デフォルトのままの名前です"), "M2": ("official", "名前の意味が分かりません"),
    "M3": ("skill", "名前と動きが違います"), "M4": ("skill", "名前の重複で数字が付いています"),
    "F1": (None, "大文字と小文字、アンダースコアの書き方が違います"), "F2": (None, "言語が違います"),
    "F3": (None, "プレフィックスかサフィックスが違います"), "F4": (None, "語順が違います"), "F5": (None, "Boolean を返す Function の形ではありません"),
}
SOURCE = {"project": "プロジェクトのルール", "habit": "モジュールの習慣", "official": "公式の推奨", "skill": "このスキルの判断"}
KIND = {"Server": "Server Action", "Client": "Client Action", "Service": "Service Action", "Screen": "Screen Action"}
ORDER = {"verb-first": "動詞を先にする", "object-first": "対象を先にする"}


def describe(prop, value):
    """One property in Japanese, or None when it asks for nothing."""
    if value == "any" or (prop == "suffix" and not value):
        return None
    if prop in ("prefix", "suffix"):
        name = "プレフィックス" if prop == "prefix" else "サフィックス"
        return "%s %s を付ける" % (name, value) if value else "%sを付けない" % name
    if prop == "separator":
        return "語のまとまりをアンダースコアで区切る" if value else "アンダースコアを使わない"
    if prop == "boolean":
        return "Boolean を返す Function は %s で始める" % "、".join(value)
    return "PascalCase で書く" if prop == "case" else ORDER[value]


def scope_of(rule):
    bits = ["、".join(KIND[k] for k in rule["kinds"]) if "kinds" in rule else "すべてのアクション"]
    if "usedBy" in rule:
        bits.append("Timer だけが呼ぶもの")
    if "public" in rule:
        bits.append("Public" if rule["public"] else "Public でないもの")
    if "function" in rule:
        bits.append("Function" if rule["function"] else "Function でないもの")
    for k, label in (("modules", "モジュール"), ("folders", "フォルダー")):
        if k in rule:
            bits.append(label + " " + "、".join(rule[k]))
    return "、".join(bits)


def rule_lines(rules, habits):
    from naming import PROPERTIES
    source = {"document": "文書のルール", "user": "ユーザーが決めたルール", "habit": "習慣から決めたルール", "official": "公式の推奨から決めたルール"}
    out = []
    for r in rules.rules:
        text = "、".join(filter(None, (describe(p, r[p]) for p in PROPERTIES if p in r)))
        out.append(dict(scope=scope_of(r), text=text or "決めない（提案しない）", source=source[r["source"]], confirmed=True))
    if rules.language:
        out.append(dict(scope="すべてのアクション", text={"english": "英語で書く", "romaji": "ローマ字の業務用語も使ってよい", "japanese": "日本語も使ってよい", "any": "言語は決めない"}[rules.language], source="プロジェクトのルール", confirmed=True))
    if rules.data.get("allowedWords"):
        out.append(dict(scope="すべてのアクション", text="使ってよい語：" + "、".join(rules.data["allowedWords"]), source="プロジェクトのルール", confirmed=True))
    for g, props in habits.found.items():
        kind, _, timer = g.partition(" ")
        fixed = {p for r in rules.rules if ("kinds" not in r or kind in r["kinds"]) and ("usedBy" not in r or timer) for p in r}
        text = "、".join(filter(None, (describe(p, props[p]) for p in PROPERTIES if p in props and p not in fixed and not (p == "prefix" and not props[p]))))
        if text:
            out.append(dict(scope=KIND[kind] + ("、Timer だけが呼ぶもの" if timer else ""), text=text, source="モジュールの習慣（未確認）", confirmed=False))
    return out


def official_differences(rules):
    """Said once at the top instead of on every action."""
    out = []
    if rules.language in ("romaji", "japanese", "any"):
        out.append("公式の推奨は英語ですが、このプロジェクトのルールでは%sことにしています。" % {"romaji": "ローマ字の業務用語も使ってよい", "japanese": "日本語も使ってよい", "any": "言語を決めない"}[rules.language])
    for r in rules.rules:
        if r.get("usedBy") == "Timer" and r.get("prefix", "Timer_") != "Timer_":
            out.append("Timer から呼ぶアクションの公式の推奨は Timer_ ですが、このプロジェクトのルールでは %s です。" % (r["prefix"] or "プレフィックスなし"))
        if r.get("case") == "any":
            out.append("公式の推奨は PascalCase ですが、このプロジェクトのルールでは%sの書き方を決めていません。" % scope_of(r))
    return out


def used_from(a):
    out = Counter()
    for kind, _, owner_kind, owner in a.referrers:
        out[("Timer " if "Timer" in owner_kind else "") + owner] += 1
    return ["%s%s" % (k, "（%d か所）" % n if n > 1 else "") for k, n in sorted(out.items())]


def build(inv, rules, proposal):
    habits, bad, items, new = Habits(inv, rules), [], [], {}
    for n, x in enumerate(proposal.get("items", []), 1):
        a, name, codes = inv.actions.get(str(x.get("id"))), x.get("new", ""), x.get("codes", [])
        say = lambda text: bad.append("item %d (%s -> %s): %s" % (n, a.path if a else x.get("id"), name, text))
        if not a:
            say("no action has this id")
            continue
        if kept(a, inv, rules):
            say("leave it, " + kept(a, inv, rules))
        if not a.detailed:
            say("not in scope: run build_inventory.py with its screen or folder and read what it does first")
        if not codes or [c for c in codes if c not in CODES]:
            say("codes needs one or more of " + ", ".join(CODES))
            continue
        if not x.get("does") or not x.get("why"):
            say("does and why are required")
        if name == a.name:
            say("the name doesn't change")
        if not re.match(r"[^\W\d]\w*$", name):
            say("a name has letters, digits and underscores, and starts with a letter")
        if DEFAULT.match(name):
            say("that is a default name")
        if inv.clash(name, a):
            say("taken by " + inv.clash(name, a))
        space = (a.owner if a.kind == "Screen" else "", name.lower())
        if space in new:
            say("proposed twice, also for " + new[space])
        new[space] = a.path
        want = expected(a, inv, rules, habits)
        notes = []
        for code, source, text in form_findings(a, name, want, rules):
            if source == "project":
                say("%s breaks the project's rules: %s" % (code, text))
            else:
                notes.append(text)
                print("note: %s -> %s differs from the module's %s: %s" % (a.path, name, source, text), file=sys.stderr)
        now = {c: s for c, s, _ in form_findings(a, a.name, want, rules)}
        found = []
        for c in codes:
            source = CODES[c][0] or now.get(c) or ("project" if c == "F2" and rules.language else "official" if c == "F2" else "")
            if not source:
                say("%s: neither the rules nor the habits ask for this" % c)
                continue
            found.append(dict(code=c, text=CODES[c][1], source=source))
        caution = [x["caution"]] if x.get("caution") else []
        if a.public:
            caution.append("Public です。このモジュールを使う側のモジュールは調べていません。")
        if a.js:
            caution.append("JavaScript（%s）が $actions で名前を使っています。名前を変えたら、JavaScript の中も確かめてください。" % "、".join(sorted(set(a.js))))
        if name.lower() in inv.foreign and a.kind != "Screen":
            caution.append("他のモジュールから参照しているアクションにも %s があります。" % inv.foreign[name.lower()][0])
        strong = any(f["code"][0] == "M" or f["source"] == "project" for f in found)
        items.append(dict(id=a.id, place=a.place or "フォルダーなし", kind=KIND[a.kind], old=a.name, new=name, owner=a.owner if a.kind == "Screen" else "", found=found,
                          does=x.get("does", ""), why=x.get("why", ""), caution=caution, strong=strong,
                          description=x.get("description", ""), uses=a.uses, used=used_from(a), timers=a.timers))
    seen = {str(x.get("id")) for x in proposal.get("items", [])}
    skipped = []
    for s in proposal.get("skip", []):
        a = inv.actions.get(str(s.get("id")))
        if not a or str(s["id"]) in seen:
            bad.append("skip: %s" % ("no action has the id %s" % s.get("id") if not a else a.path + " is also under items"))
            continue
        seen.add(a.id)
        skipped.append(dict(name=a.path, why=s.get("why", "")))
    left = [a.path for a in inv.scoped() if a.id not in seen and not kept(a, inv, rules)]
    if left:
        bad.append("say something about every action in scope, under items or skip. Missing: " + ", ".join(left))
    if bad:
        raise SystemExit("proposal refused:\n  " + "\n  ".join(bad))
    kept_ones = [dict(name=a.path, why={"lifecycle": "ライフサイクルのイベントと同じ名前です", "marked": "非推奨の目印が付いています", "comes": "モバイルアプリのテンプレートに入っているアクションです"}.get(kept(a, inv, rules).split()[0], "ルールのファイルで例外にしています"))
                 for a in inv.scoped() if kept(a, inv, rules)]
    items.sort(key=lambda i: (not i["strong"], i["place"], KINDS.index(i["kind"].split()[0]), i["old"]))
    return dict(module=inv.module, scope=inv.scope, total=len(inv.actions), read=len(inv.scoped()), summary=proposal.get("summary", ""), items=items,
                skipped=skipped, kept=kept_ones, rules=rule_lines(rules, habits), official=official_differences(rules), undecided=proposal.get("undecided", []))


def markdown(d):
    """The proposal as text for the chat. It states facts only: nothing is chosen for the user."""
    path = lambda i: (i["owner"] + "/" if i["owner"] else "") + i["old"]
    out = ["%s の %s：%d 個のアクションを調べ、%d 個に名前の案があります。まだ何も変更していません。" % (d["module"], d["scope"], d["read"], len(d["items"]))]
    if d["summary"]:
        out.append(d["summary"])
    if d["rules"]:
        out += ["", "**使ったルール**", ""] + ["- %s：%s（%s）" % (r["scope"], r["text"], r["source"]) for r in d["rules"]]
        out += ["- " + t for t in d["official"]]
    if d["undecided"]:
        out += ["", "**決まっていないこと**", ""] + ["- " + t for t in d["undecided"]]
    for n, i in enumerate(d["items"], 1):
        out += ["", "**%d. `%s` → `%s`**（%s、%s）" % (n, path(i), i["new"], i["kind"], "直すことを勧める" if i["strong"] else "そろえるなら"), "",
                "- 問題：" + "、".join("%s（%s）" % (f["text"], SOURCE[f["source"]]) for f in i["found"]),
                "- 処理：" + i["does"], "- 理由：" + i["why"],
                "- 使っている場所：" + ("、".join(i["used"]) or "このモジュールの中では使っていません")]
        out += ["- Description の案：" + i["description"]] if i["description"] else []
        out += ["- 注意：" + c for c in i["caution"]]
    left = d["skipped"] + d["kept"]
    if left:
        out += ["", "**そのままでよい名前（%d 個）**" % len(left), ""] + ["- `%s`：%s" % (s["name"], s["why"]) for s in left]
    return "\n".join(out)


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    with open(sys.argv[2], encoding="utf-8-sig") as f:
        proposal = json.load(f)
    print(markdown(build(read(sys.argv[1]), load(sys.argv[3] if len(sys.argv) == 4 else None), proposal)))


if __name__ == "__main__":
    main()
