#!/usr/bin/env python3
"""Build the applyModelApiCode lambda for tidying an action flow, ready to paste as `code`.

The lambda itself lives in one place, the servicestudio-mcp-oml skill's
examples/TidyActionFlow.cs, which sits next to this skill both in the fork's repository and
in the skills directory. This script fills in its settings, drops the comments, and prints it.

Usage:
    python build_lambda.py --action "Home/OnReady"             # preview one action
    python build_lambda.py --action "Home/A" "Home/B"           # preview several in one call
    python build_lambda.py --action "Home/OnReady" --apply     # move its nodes (after the user agrees)
    python build_lambda.py --action "Home/A" "Home/B" --apply   # several at once: all move, or none if one is refused
    python build_lambda.py --screen Home                        # preview every action of a screen, summary only

Options:
    --light            keep the developer's layout; fix only what overlaps or points up
    --labels           with --apply, also set the suggested If labels (ask the user first)
    --no-keep-spacing  use the default spacing instead of measuring the flow's own
    --false-down       for an If with no reason to prefer a branch, send False down
    --lambda PATH      use another TidyActionFlow.cs

Pass the imports this script prints on stderr with the code; the lambda uses the short type names
they bring into scope.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LAMBDA = os.path.normpath(os.path.join(HERE, "..", "..", "servicestudio-mcp-oml", "examples", "TidyActionFlow.cs"))
IMPORTS = ["OutSystems.Model", "OutSystems.Model.Enumerations", "OutSystems.Model.Logic",
           "OutSystems.Model.Logic.Nodes", "OutSystems.Model.UI.Mobile"]
PROBE_THROW = 'throw new Exception("PROBE:\\n" + string.Join("\\n", lines));'


def set_setting(code, name, value):
    pattern = re.compile(r"^(\s*(?:var|bool|int)\s+" + name + r"\s*=\s*)[^;]*;", re.M)
    code, n = pattern.subn(lambda m: m.group(1) + value + ";", code, count=1)
    if n != 1:
        sys.exit(f"setting '{name}' not found in the lambda")
    return code


def strip_comments(code):
    out = []
    for line in code.splitlines():
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        # A trailing comment: only cut when no string literal sits after the "//".
        k = line.find("//")
        if k > 0 and line[k:].count('"') == 0 and line[:k].count('"') % 2 == 0:
            line = line[:k].rstrip()
        out.append(line)
    return "\n".join(out)


def shorten(code):
    """Drop the namespaces IMPORTS covers, and indent one space per level, to keep the paste small."""
    # The host also imports OutSystems.Model.BusinessProcesses.Nodes, which has its own Start, End and
    # Comment nodes: those three keep their full name (CS0104 otherwise; seen 2026-12-18 on 11.55.101).
    code = re.sub(r"OutSystems\.Model\.Logic\.Nodes\.(?!(?:IStartNode|IEndNode|ICommentNode)\b)", "", code)
    for ns in ("OutSystems.Model.UI.Mobile.", "OutSystems.Model.Logic."):
        code = re.sub(re.escape(ns) + r"(?!Nodes\.)", "", code)
    out = []
    for line in code.splitlines():
        body = line.lstrip(" ")
        out.append(" " * ((len(line) - len(body)) // 4) + body)
    return "\n".join(out)


def cs_string(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = ap.add_mutually_exclusive_group(required=True)
    target.add_argument("--action", nargs="+", help='"Screen/Action", "Block/Action", or a server or client action name; several preview in one call')
    target.add_argument("--screen", help="preview every screen action of this screen (summary only)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--light", action="store_true")
    ap.add_argument("--labels", action="store_true")
    ap.add_argument("--no-keep-spacing", action="store_true")
    ap.add_argument("--false-down", action="store_true")
    ap.add_argument("--lambda", dest="lambda_path", default=DEFAULT_LAMBDA)
    a = ap.parse_args()

    if not os.path.exists(a.lambda_path):
        sys.exit(f"lambda not found: {a.lambda_path}\nInstall the fork's servicestudio-mcp-oml skill next to this one.")
    if a.screen and (a.apply or a.labels):
        sys.exit("--screen only previews; apply the actions the user agreed to with --action")
    if a.labels and not a.apply:
        sys.exit("--labels only takes effect with --apply; the preview always lists the suggestions")

    src = open(a.lambda_path, encoding="utf-8").read()
    code = src[src.index("eSpace =>"):]
    code = set_setting(code, "apply", "true" if a.apply else "false")
    code = set_setting(code, "light", "true" if a.light else "false")
    code = set_setting(code, "keepSpacing", "false" if a.no_keep_spacing else "true")
    code = set_setting(code, "setIfLabels", "true" if a.labels else "false")
    code = set_setting(code, "trueDown", "false" if a.false_down else "true")

    if a.action and len(a.action) == 1:
        code = set_setting(code, "actionPath", cs_string(a.action[0]))
    else:
        # Survey: run the body once per screen action and report only the summary lines.
        code = re.sub(r"^\s*var actionPath = [^;]*;.*$\n", "", code, count=1, flags=re.M)
        head, body = code.split("    var act = Find(actionPath);", 1)
        if PROBE_THROW not in body:
            sys.exit("the lambda's PROBE line changed; update build_lambda.py")
        body = body.rstrip()
        assert body.endswith("}")
        body = body[:-1].rstrip()   # the lambda's closing brace
        if a.screen:
            # Survey: summary lines only.
            body = body.replace(PROBE_THROW, 'report.AddRange(lines.Where(l => !l.StartsWith("N|") && !l.StartsWith("E|") && !l.StartsWith("R|")));')
            screen = cs_string(a.screen)
            paths = ("    var paths = new List<string>();\n"
                     + "    foreach (var f0 in eSpace.MobileFlows) foreach (var fn0 in f0.Nodes)\n"
                     + f"        if (fn0 is OutSystems.Model.UI.Mobile.IMobileScreen s0 && s0.Name == {screen}) foreach (var a0 in s0.ScreenActions) paths.Add(s0.Name + \"/\" + a0.Name);\n"
                     + f"    if (paths.Count == 0) throw new Exception(\"SCREEN NOT FOUND OR WITHOUT ACTIONS: \" + {screen});\n")
        elif a.apply:
            # Several actions applied in one call. A refused tidy throws, so nothing is saved for any of them.
            paths = "    var paths = new List<string> { " + ", ".join(cs_string(x) for x in a.action) + " };\n"
        else:
            # Several actions: full preview lines for each, one ACTION block after another.
            body = body.replace(PROBE_THROW, "report.AddRange(lines);")
            paths = "    var paths = new List<string> { " + ", ".join(cs_string(x) for x in a.action) + " };\n"
        code = (head
                + "    var report = new List<string>();\n"
                + paths
                + "    foreach (var actionPath in paths) {\n"
                + "    var act = Find(actionPath);"
                + body + "\n    }\n"
                + ("" if a.apply else '    throw new Exception("PROBE:\\n" + string.Join("\\n", report));\n')
                + "}")

    print("imports: " + str(IMPORTS).replace("'", '"'), file=sys.stderr)
    print(shorten(strip_comments(code)))


if __name__ == "__main__":
    main()
