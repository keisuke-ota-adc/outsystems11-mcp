#!/usr/bin/env python3
"""Print the applyModelApiCode lambda that reads one action flow, ready to paste as `code`.

Usage:
    python build_lambda.py "Home/OnReady"        # Screen/Action or Block/Action
    python build_lambda.py "OrderApprove"        # a server, client or service action of the module

The lambda is ../assets/InspectActionFlow.cs. It only reads. Pass the imports this script prints on
stderr along with the code.
"""
import os
import re
import sys

LAMBDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "InspectActionFlow.cs")
IMPORTS = ["OutSystems.Model.Logic", "OutSystems.Model.Logic.Nodes", "OutSystems.Model.UI.Mobile"]


def compact(code):
    """The lambda without comments, wide indents and the namespaces that IMPORTS covers."""
    # ICommentNode, IStartNode and IEndNode keep their full names: the host also imports the BPT nodes, which have
    # their own (CS0104 otherwise). So does IScreenAction, which the traditional web screens have too.
    code = re.sub(r"OutSystems\.Model\.Logic\.Nodes\.(?!(?:IComment|IStart|IEnd)Node\b)", "", code)
    code = re.sub(r"OutSystems\.Model\.(?:UI\.Mobile|Logic)\.(?!Nodes\.|IScreenAction\b)", "", code)
    out = []
    for line in code.splitlines():
        body = line.strip()
        if body and not body.startswith("//"):
            out.append(" " * ((len(line) - len(line.lstrip())) // 4) + body)
    return "\n".join(out)


def build(path):
    with open(LAMBDA, encoding="utf-8") as f:
        src = f.read()
    code = src[src.index("eSpace =>"):]
    name = '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'
    code, n = re.subn(r'(?m)^(\s*var actionPath = )"[^"]*";.*$', lambda m: m[1] + name + ";", code, count=1)
    if n != 1:
        sys.exit("the lambda's actionPath line changed; update build_lambda.py")
    return compact(code)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    code = build(sys.argv[1])
    print("imports: " + str(IMPORTS).replace("'", '"'), file=sys.stderr)
    print(code)
