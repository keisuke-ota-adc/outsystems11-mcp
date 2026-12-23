"""Offline tests: python -B -m unittest discover -s rename-actions/tests

The module is made up; no module's content belongs in this file.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import build_inventory   # noqa: E402
import naming            # noqa: E402
import check_names      # noqa: E402
from analyze_names import questions   # noqa: E402
from naming import Habits, Inventory, Rules, expected, form_findings, kept, meaning_findings   # noqa: E402


def module(*actions, more=()):
    """actions: (kind, name) or (kind, name, {field: value})."""
    lines = ["MODULE|Sample|*|1"]
    for n, (kind, name, *rest) in enumerate(actions, 1):
        k = dict(owner="", folder="", public=0, function=0, outputs="", uses=1, rows=()) | (rest[0] if rest else {})
        lines.append("|".join(map(str, ["A", n, kind, k["owner"], k["folder"], name, k["public"], k["function"], k["outputs"], k["uses"]])))
        lines += [r.replace("@", str(n)) for r in k["rows"]] + ["F|%d|Start > End" % n]
    return Inventory("\n".join(lines + list(more)))


def servers(*names):
    return [("Server", n) for n in names]


def codes(inv, rules, name):
    a = next(a for a in inv.actions.values() if a.name == name)
    return {(c, s) for c, s, _ in meaning_findings(a, inv) + form_findings(a, a.name, expected(a, inv, rules, Habits(inv, rules)), rules)}


OBJECT_FIRST = servers("OrderCreate", "OrderDelete", "CustomerCreate", "CustomerUpdate", "ProductImport")
SV = {"rules": [{"kinds": ["Server"], "prefix": "SV_", "case": "Pascal", "source": "document"}, {"usedBy": "Timer", "prefix": "TM_", "source": "document"}]}


class Names(unittest.TestCase):
    def test_words(self):
        self.assertEqual(naming.words("GetHTTPOrder2_By"), ["Get", "HTTP", "Order", "2", "By"])
        self.assertEqual(naming.words("chkInpt"), ["chk", "Inpt"])

    def test_word_order(self):
        self.assertEqual(naming.order_of("OrderCreate", naming.VERBS), "object-first")
        self.assertEqual(naming.order_of("CreateOrder", naming.VERBS), "verb-first")
        self.assertEqual(naming.order_of("StampAndPrint", naming.VERBS), "verb-first")
        for n in ("OrderSummary", "ClientLogout", "LoginSSO", "PhoneMapConfigs"):   # misread in the first live run
            self.assertIsNone(naming.order_of(n, naming.VERBS), n)

    def test_default_names(self):
        for n in ("Action1", "ServerAction2", "Button2OnClick", "ButtonOnClick"):
            self.assertTrue(naming.DEFAULT.match(n), n)
        for n in ("SaveOnClick", "ActionPlanCreate", "FormatMoney", "ListAppendOnce"):
            self.assertFalse(naming.DEFAULT.match(n), n)


class ProjectFirst(unittest.TestCase):
    def test_the_projects_prefix_beats_the_official_one(self):
        inv = module(*OBJECT_FIRST, ("Server", "TM_SendMail", {"rows": ["M|@|Daily"]}), ("Server", "SendDigest", {"rows": ["M|@|Weekly"]}))
        self.assertEqual(codes(inv, Rules(SV), "TM_SendMail"), set())
        self.assertIn(("F3", "project"), codes(inv, Rules(SV), "SendDigest"))
        self.assertIn(("F3", "official"), codes(inv, Rules(), "SendDigest"))

    def test_an_action_the_rules_dont_cover_gets_the_official_case_only(self):
        inv = module(*OBJECT_FIRST, ("Service", "getOrderInfo"))
        self.assertEqual(codes(inv, Rules(SV), "getOrderInfo"), {("F1", "official")})

    def test_any_silences_a_habit(self):
        inv = module(*OBJECT_FIRST, ("Server", "UpsertOrder"))
        self.assertEqual(codes(inv, Rules(), "UpsertOrder"), {("F4", "habit")})
        self.assertEqual(codes(inv, Rules({"rules": [{"order": "any", "source": "user"}]}), "UpsertOrder"), set())

    def test_too_few_names_make_no_habit(self):
        inv = module(*OBJECT_FIRST[:3], ("Server", "UpsertOrder"))
        self.assertEqual(codes(inv, Rules(), "UpsertOrder"), set())

    def test_the_rule_with_more_conditions_wins(self):
        rules = Rules({"rules": [{"kinds": ["Server"], "folders": ["Api*"], "prefix": "", "source": "user"}, {"kinds": ["Server"], "prefix": "SV_", "source": "document"}]})
        inv = module(("Server", "OrderCreate", {"folder": "ApiOrders"}), ("Server", "OrderDelete"))
        self.assertEqual(codes(inv, rules, "OrderCreate"), set())
        self.assertEqual(codes(inv, rules, "OrderDelete"), {("F3", "project")})

    def test_verbs_of_the_project_tell_the_order(self):
        rules = Rules({"verbs": ["Touroku"], "rules": [{"order": "object-first", "prefix": "SV_", "source": "document"}]})
        inv = module(("Server", "SV_JuchuTouroku"), ("Server", "SV_TourokuJuchu"))
        self.assertEqual(codes(inv, rules, "SV_JuchuTouroku"), set())
        self.assertEqual(codes(inv, rules, "SV_TourokuJuchu"), {("F4", "project")})

    def test_a_broken_rules_file_says_what_is_wrong(self):
        for bad, text in (({"rules": [{"kinds": ["Servr"], "prefix": "A", "source": "user"}]}, "Servr"), ({"rules": [{"prefx": "A", "source": "user"}]}, "prefx"),
                          ({"rules": [{"prefix": "A"}]}, "source"), ({"language": "klingon"}, "language")):
            with self.assertRaisesRegex(SystemExit, text):
                Rules(bad)


    def test_types_as_the_model_api_prints_them(self):
        rules = Rules({"rules": [{"function": True, "boolean": ["Is"], "source": "user"}]})
        inv = module(("Client", "StockAvailable", {"function": 1, "outputs": "Boolean (BasicTypes.Boolean:oD0f_30)"}), ("Client", "StockLabel", {"function": 1, "outputs": "Text (BasicTypes.Text:uROO+1)"}))
        self.assertEqual(codes(inv, rules, "StockAvailable"), {("F5", "project")})
        self.assertEqual(codes(inv, rules, "StockLabel"), set())

    def test_an_event_handler_may_have_an_underscore(self):
        inv = module(*[("Screen", n, {"owner": "Home"}) for n in ("SaveOrder", "DeleteOrder", "RefreshList", "ShowError", "HideError", "OnAfterFetch_GetOrders", "Sync_Orders")])
        self.assertEqual(codes(inv, Rules(), "OnAfterFetch_GetOrders"), set())
        self.assertEqual(codes(inv, Rules(), "Sync_Orders"), {("F1", "habit")})


class Meaning(unittest.TestCase):
    def test_a_read_that_writes(self):
        inv = module(("Server", "GetStock", {"rows": ["K|@|entity|UpdateProduct"]}), ("Server", "GetOrder", {"rows": ["K|@|entity|GetProduct"]}),
                     ("Server", "GetOrCreateCart", {"rows": ["K|@|entity|CreateCart"]}), ("Server", "GetRows", {"rows": ["Q|@|Clean|DELETE FROM {Row}"]}))
        self.assertIn(("M3", "skill"), codes(inv, Rules(), "GetStock"))
        self.assertIn(("M3", "skill"), codes(inv, Rules(), "GetRows"))
        self.assertEqual(codes(inv, Rules(), "GetOrder") | codes(inv, Rules(), "GetOrCreateCart"), set())

    def test_a_number_counts_only_with_a_clash(self):
        inv = module(("Server", "GetOrder2"), ("Server", "HashSha256"), more=["T|entity|GetOrder,CreateOrder"])
        self.assertEqual(codes(inv, Rules(), "GetOrder2"), {("M4", "skill")})
        self.assertEqual(codes(inv, Rules(), "HashSha256"), set())

    def test_names_to_leave(self):
        inv = module(("Screen", "OnReady", {"owner": "Home", "rows": ["L|@|OnReady"]}), ("Server", "DEPRECATED_Old"), ("Server", "Proc01"), ("Server", "DoLogin"), ("Server", "Other"))
        rules = Rules({"exceptions": [{"name": "Proc01"}]})
        self.assertEqual([bool(kept(a, inv, rules)) for a in inv.actions.values()], [True, True, True, True, False])

    def test_javascript_calls_reach_the_right_action(self):
        inv = module(("Screen", "Go", {"owner": "Home"}), ("Screen", "Go", {"owner": "Other"}), ("Client", "Print"), ("Server", "Print2"),
                     more=["J|Home|OnReady|.Go();", "J|Home|OnReady|[\"Print\"]()"])
        self.assertEqual([bool(a.js) for a in inv.actions.values()], [True, False, True, False])


class Asking(unittest.TestCase):
    def ask(self, inv, rules):
        return " ".join(t for _, t in questions(inv, rules, Habits(inv, rules)))

    def split(self):
        return module(*OBJECT_FIRST[:4], *servers("CreateProduct", "DeleteProduct", "UpdateProduct"))

    def test_a_split_is_asked_with_counts(self):
        text = self.ask(self.split(), Rules())
        self.assertIn("NO RULES FILE", text)
        self.assertIn("object-first: 4 now, 3 to change", text)

    def test_nothing_is_asked_twice(self):
        rules = Rules({"rules": [{"order": "verb-first", "source": "user"}]}, "rules.json")
        self.assertEqual(self.ask(self.split(), rules), "")

    def test_a_document_nobody_follows(self):
        rules = Rules({"rules": [{"kinds": ["Server"], "prefix": "SV_", "source": "document"}]}, "rules.json")
        self.assertIn("DOCUMENT AND MODULE DISAGREE", self.ask(module(*OBJECT_FIRST), rules))


class Proposal(unittest.TestCase):
    def setUp(self):
        self.inv = module(*OBJECT_FIRST, ("Server", "Action1"), ("Server", "Lookup", {"public": 1}), more=["T|entity|GetOrder"])
        self.skip = [{"id": str(i), "why": "ok"} for i in range(1, 6)]

    def build(self, new, codes=("M1",), skip=None, rules=None, inv=None):
        items = [dict(id="6", new=new, codes=list(codes), does="d", why="w"), dict(id="7", new="CustomerSearch", codes=["M2"], does="d", why="w")]
        return check_names.build(inv or self.inv, rules or Rules(), dict(items=items, skip=self.skip if skip is None else skip))

    def test_nothing_is_chosen_for_the_user(self):
        d = self.build("OrderCancel")
        self.assertFalse([k for i in d["items"] for k in i if k in ("on", "checked", "default")])
        text = check_names.markdown(d)
        self.assertIn("**1. `Action1` → `OrderCancel`**", text)
        self.assertIn("注意：Public です", text)
        self.assertIn("そのままでよい名前（5 個）", text)

    def test_refusals(self):
        for new, text in (("getorder", "taken by GetOrder"), ("OrderCreate", "taken by OrderCreate"), ("Action2", "default name"), ("Order Cancel", "letters, digits"),
                          ("CustomerSearch", "proposed twice")):
            with self.assertRaisesRegex(SystemExit, text):
                self.build(new)
        with self.assertRaisesRegex(SystemExit, "breaks the project's rules"):
            self.build("OrderCancel", rules=Rules({"rules": [{"prefix": "SV_", "source": "user"}]}))
        with self.assertRaisesRegex(SystemExit, "Missing: ProductImport"):
            self.build("OrderCancel", skip=self.skip[:4])
        with self.assertRaisesRegex(SystemExit, "neither the rules nor the habits"):
            self.build("OrderCancel", codes=("F5",))

    def test_every_rule_can_be_described(self):
        rules = Rules({"language": "romaji", "rules": [dict(prefix="A_", suffix="V1", case="any", separator="_", order="verb-first", boolean=["Is"], source="user"),
                                                       dict(usedBy="Timer", prefix="TM_", public=False, function=False, folders=["x"], modules=["y"], source="habit")]})
        self.assertEqual(len(check_names.rule_lines(rules, Habits(self.inv, rules))), 3)
        self.assertEqual(len(check_names.official_differences(rules)), 3)

    def test_the_tools_whole_response_can_be_read(self):
        with tempfile.TemporaryDirectory() as d:
            files = [os.path.join(d, n) for n in ("inv.txt", "p.json")]
            text = "PROBE:\nMODULE|S|*|0\nA|1|Server|||Action1|0|0||0\nD|1||k\nF|1|Start"
            with open(files[0], "w", encoding="utf-8") as f:
                json.dump({"result": json.dumps({"exceptionMessage": text})}, f)   # wrapped twice
            with open(files[1], "w", encoding="utf-8") as f:
                json.dump({"items": [dict(id="1", new="OrderCreate", codes=["M1"], does="d", why="w")]}, f)
            out = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, "check_names.py"), *files], check=True, cwd=d, capture_output=True)
            self.assertIn("`Action1` → `OrderCreate`", out.stdout.decode("utf-8"))


class Lambda(unittest.TestCase):
    def test_scope_is_quoted_and_the_subset_is_kept(self):
        code = build_inventory.build('A"B\\')
        self.assertIn('var scope = "A\\"B\\\\";', code)
        self.assertNotRegex(code, r"\b(while|for|try|do)\b\s*[({]|Enumerable\.|System\.|Console|Regex")
        self.assertTrue(code.rstrip().endswith("}"))
        self.assertIsNone(re.search(r"\.Name = |Create[A-Z]\w*\(|Delete\(|Save\(", code))


if __name__ == "__main__":
    unittest.main()
