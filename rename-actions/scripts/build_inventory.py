#!/usr/bin/env python3
"""Print the applyModelApiCode lambda that lists the module's actions, ready to paste as `code`.

Usage:
    python build_inventory.py                    # every action, one line each: habits and counts
    python build_inventory.py "Home"             # also the details of one screen, block or folder
    python build_inventory.py "Home/SaveOnClick" # also the details of one screen action
    python build_inventory.py "OrderApprove"     # also the details of one server, client or service action
    python build_inventory.py "*"                # the details of every action: for a small module

The lambda is ../assets/InventoryActions.cs. It only reads. Pass the imports this script prints on
stderr along with the code.
"""
import os
import re
import sys

LAMBDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "InventoryActions.cs")
IMPORTS = ["OutSystems.Model.Data", "OutSystems.Model.Logic", "OutSystems.Model.Logic.Nodes", "OutSystems.Model.UI.Mobile"]


def compact(code):
    """The lambda without comments and wide indents."""
    out = []
    for line in code.splitlines():
        body = line.strip()
        if body and not body.startswith("//"):
            out.append(" " * ((len(line) - len(line.lstrip())) // 4) + body)
    return "\n".join(out)


def build(scope):
    with open(LAMBDA, encoding="utf-8") as f:
        src = f.read()
    code = src[src.index("eSpace =>"):]
    name = '"' + scope.replace("\\", "\\\\").replace('"', '\\"') + '"'
    code, n = re.subn(r'(?m)^(\s*var scope = )"[^"]*";.*$', lambda m: m[1] + name + ";", code, count=1)
    if n != 1:
        sys.exit("the lambda's scope line changed; update build_inventory.py")
    return compact(code)


if __name__ == "__main__":
    if len(sys.argv) > 2 or sys.argv[1:2] in (["-h"], ["--help"]):
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    code = build(sys.argv[1] if len(sys.argv) == 2 else "")
    print("imports: " + str(IMPORTS).replace("'", '"'), file=sys.stderr)
    print(code)
