#!/usr/bin/env python3
"""Compare a module's action names with the project's rules and the module's own habits.

Usage:
    python analyze_names.py inventory.txt [outsystems-naming.json]

inventory.txt is the PROBE text of InventoryActions.cs. Without a second argument the rules come from
outsystems-naming.json in the current folder, if there is one. Prints the rules in force, what to ask the
user, and the findings: all of the module as counts, the actions in scope one by one.
"""
import sys
from collections import Counter

from naming import AGREE, ENOUGH, PROPERTIES, Habits, expected, form_findings, is_handler, kept, load, meaning_findings, order_of, read, words

MOST_QUESTIONS = 3


def questions(inv, rules, habits):
    """[(names affected, text)], the most useful first. Only what neither the rules nor the names answer."""
    out, scope = [], {a.id for a in inv.scoped()} or set(inv.actions)
    if not rules.path:
        found = ["%s: %s %s" % (g, p, shown(v)) for g, h in habits.found.items() for p, v in h.items() if worth_saying(p, v)]
        out.append((10 ** 6, "NO RULES FILE. Ask if a naming document exists. If not, ask if these habits may become the rules: %s" % ("; ".join(found) or "none found")))
    for s in habits.split:
        if not any(a.id in scope for v in s["by"].values() for a in v):
            continue
        total = sum(map(len, s["by"].values()))
        options = ["%s: %d now, %d to change, e.g. %s" % (shown(k), len(v), total - len(v), ", ".join(a.name for a in v[:3]))
                   for k, v in sorted(s["by"].items(), key=lambda kv: -len(kv[1])) if v]
        out.append((total - max(map(len, s["by"].values())), "SPLIT %s of %s actions\n    - %s\n    - leave them as they are" % (s["prop"], s["group"], "\n    - ".join(options))))
    against, checked = Counter(), Counter()
    sample = {}
    for a in inv.actions.values():
        if kept(a, inv, rules):
            continue
        want = {p: v for p, v in rules.of(a, inv.module, sources=True).items() if v[1] == "document"}
        bad = {p for p in want if form_findings(a, a.name, {p: want[p]}, rules)}
        for p in want:
            checked[a.kind, p] += 1
            if p in bad:
                against[a.kind, p] += 1
                sample.setdefault((a.kind, p), []).append(a.name)
    for k, n in against.items():
        if checked[k] >= ENOUGH and n * 2 > checked[k]:
            out.append((n, "DOCUMENT AND MODULE DISAGREE on %s of %s actions: %d of %d don't follow the document, e.g. %s. Ask which one counts." % (k[1], k[0], n, checked[k], ", ".join(sample[k][:3]))))
    mixed = [a.name for a in inv.actions.values() if not a.name.isascii()]
    if rules.language is None and mixed and len(mixed) < len(inv.actions):
        out.append((min(len(mixed), len(inv.actions) - len(mixed)), "LANGUAGE is mixed: %d of %d names aren't in Latin letters, e.g. %s" % (len(mixed), len(inv.actions), ", ".join(mixed[:3]))))
    return sorted(out, key=lambda q: -q[0])


def shown(v):
    return "none" if v == "" else "/".join(v) if isinstance(v, list) else v


def worth_saying(prop, value):
    return value != "any" and not (prop == "prefix" and value == "")


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    inv, rules = read(sys.argv[1]), load(sys.argv[2] if len(sys.argv) == 3 else None)
    habits = Habits(inv, rules)
    print("MODULE %s: %d actions (%s)" % (inv.module, len(inv.actions), ", ".join("%d %s" % (n, k) for k, n in Counter(a.kind for a in inv.actions.values()).most_common())))
    print("RULES %s" % (rules.path or "none"))
    for r in rules.rules:
        print("  " + ", ".join("%s=%s" % (k, shown(v)) for k, v in r.items()))
    print("\nHABITS (own threshold: %d names or more, %d%% alike)" % (ENOUGH, AGREE * 100))
    for g, props in habits.counts.items():
        for p in PROPERTIES:
            if p in props and sum(map(len, props[p].values())) >= 3:
                n = {k: len(v) for k, v in props[p].items()}
                print("  %-24s %-9s %-13s %s" % (g, p, shown(habits.found[g][p]) if p in habits.found[g] else "undecided", ", ".join("%s %d" % (shown(k), v) for k, v in n.items())))

    ask = questions(inv, rules, habits)
    print("\nASK THE USER (once, before proposing names)" if ask else "\nNOTHING TO ASK about the rules")
    for _, q in ask[:MOST_QUESTIONS]:
        print("  * " + q)
    if ask[MOST_QUESTIONS:]:
        print("UNDECIDED (goes into undecided, don't ask)")
        for _, q in ask[MOST_QUESTIONS:]:
            print("  * " + q)

    places, rows, still = Counter(), [], []
    for a in inv.actions.values():
        why = kept(a, inv, rules)
        if why:
            still.append((a, why))
            continue
        found = meaning_findings(a, inv) + form_findings(a, a.name, expected(a, inv, rules, habits), rules)
        rows.append((a, found))
        if found:
            places[a.place or "(no folder)"] += 1
    print("\nFOUND BY SCRIPT per screen, block or folder: " + (", ".join("%s %d" % x for x in places.most_common()) or "nothing"))

    known = rules.verbs | rules.allowed
    vocabulary = Counter(w for a in inv.actions.values() for w in {x for x in words(a.name) if len(x) > 1 and not x.isdigit()} if w.lower() not in known and w not in ("On", "Click", "Or", "And", "By", "For", "To", "With"))
    print("\nWORDS (look for typos, abbreviations and other languages): " + ", ".join("%s %d" % x if x[1] > 1 else x[0] for x in vocabulary.most_common(150)))

    if not inv.scoped():
        print("\nNo action in scope. Ask where to start, then run build_inventory.py with that screen, folder or action.")
        return
    print("\nIN SCOPE \"%s\": judge every one of them, also those without a finding" % inv.scope)
    for a, found in sorted(rows, key=lambda r: (r[0].place, r[0].name)):
        if not a.detailed:
            continue
        flags = [w for w, on in (("public", a.public), ("function", a.function), ("called from JavaScript in " + ", ".join(sorted(set(a.js))), a.js),
                                 ("timer " + ", ".join(a.timers), a.timers), ("handles " + ", ".join(a.events), a.events)) if on]
        print("\n#%s %s [%s%s] %s" % (a.id, a.path, a.kind, ", folder " + a.folder if a.folder else "", "; ".join(flags)))
        for code, source, text in found:
            print("  %s (%s) %s" % (code, source, text))
        order = order_of(a.name, rules.verbs)
        if order and not is_handler(a):
            print("  order: " + order)
        print("  description: " + (a.description or "none"))
        print("  in/out: " + (", ".join("%s %s %s" % (p["dir"], p["name"], p["type"]) for p in a.params) or "none"))
        print("  used %d times: %s" % (a.uses, ", ".join(sorted({r[3] for r in a.referrers})) or "nowhere in this module"))
        if a.writes:
            print("  writes: " + ", ".join(sorted(set(a.writes))))
        print("  nodes: " + a.flow)
    for a, why in still:
        if a.detailed:
            print("\n#%s %s: leave it, %s" % (a.id, a.path, why))


if __name__ == "__main__":
    main()
