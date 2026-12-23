"""Offline tests: python -B -m unittest discover -s refactor-action-flow/tests

The flows are made up; no module's content belongs in this file.
"""
import os
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import build_extract     # noqa: E402
import build_lambda      # noqa: E402
import render_proposal   # noqa: E402
from analyze_flow import Flow   # noqa: E402
from plan import outside_strings   # noqa: E402


def var(name, i, role, text, kind="LocalVariable"):
    return ["X|%s|%s|%s" % (i, role, text), "O|%s|%s|%s|%s|UserAction|" % (i, role, kind, name)]


def flow(nodes, edges, more=(), variables=(), kind="UserAction", public="0", description=""):
    """nodes: {id: type}; edges: "1>2 2>3:T"."""
    lines = ["ACTION|Test|%s|%s|%s" % (kind, public, description)] + ["V|%s|%s|Integer|" % v for v in variables]
    lines += ["N|%s|%s|%s%s|0|%d|0" % (i, t, t, i, k * 1371) for k, (i, t) in enumerate(nodes.items())]
    for e in edges.split():
        way, _, k = e.partition(":")
        lines.append("E|%s|%s|%s" % (*way.split(">"), k))
    return Flow("\n".join(lines + list(more)))


def chain(n):
    return {**{"0": "Start"}, **{str(i): "ExecuteAction" for i in range(1, n)}, str(n): "End"}, " ".join("%d>%d" % (i, i + 1) for i in range(n))


class Ranges(unittest.TestCase):
    def setUp(self):
        #  0 Start > 1 If > (T) 2 > 3 > 6,  (F) 4 > 5 > 6 > 7 End
        self.f = flow({"0": "Start", "1": "If", "2": "Assign", "3": "Assign", "4": "Assign", "5": "Assign", "6": "Assign", "7": "End"},
                      "0>1 1>2:T 2>3 3>6 1>4:F 4>5 5>6 6>7")

    def test_branch_and_whole_if_have_one_way_out(self):
        self.assertEqual(self.f.check({"2", "3"}), ("part", "2", "6"))
        self.assertEqual(self.f.check({"1", "2", "3", "4", "5"}), ("part", "1", "6"))

    def test_refused_ranges_say_why(self):
        self.assertIn("ways in", self.f.check({"3", "5", "6"}))
        self.assertIn("ways out", self.f.check({"1", "2"}))
        self.assertIn("Start", self.f.check({"0", "1"}))

    def test_a_range_that_sometimes_ends_the_flow_is_refused(self):
        f = flow({"0": "Start", "1": "If", "2": "End", "3": "Assign", "4": "Assign", "5": "End"}, "0>1 1>2:T 1>3:F 3>4 4>5")
        self.assertIn("end the flow", f.check({"1", "2", "3"}))

    def test_raise_exception_inside_is_allowed(self):
        f = flow({"0": "Start", "1": "If", "2": "RaiseError", "3": "Assign", "4": "Assign", "5": "End"}, "0>1 1>2:T 1>3:F 3>4 4>5")
        self.assertEqual(f.check({"1", "2", "3"}), ("part", "1", "4"))

    def test_a_shared_end_makes_a_tail(self):
        f = flow({"0": "Start", "1": "If", "2": "Assign", "3": "Assign", "4": "End"}, "0>1 1>2:T 2>4 1>3:F 3>4")
        self.assertEqual(f.check({"2"}), ("tail", "2", None))


class Method(unittest.TestCase):
    def test_one_exit_can_be_extracted(self):
        f = flow(*chain(6))
        self.assertEqual(f.method({"2", "3"}), "extract")
        self.assertEqual(f.method({"4", "5", "6"}), "extract")       # the End is left out of the selection

    def test_a_range_that_ends_twice_has_to_be_pasted(self):
        nodes = {"0": "Start", "1": "ExecuteAction", "2": "If", "3": "WebDestination", "4": "Assign", "5": "End"}
        f = flow(nodes, "0>1 1>2 2>3:T 2>4:F 4>5")
        self.assertEqual(f.method({"1", "2", "3", "4", "5"}), "paste")   # both refused by Service Studio 11.55.102
        self.assertEqual(f.method({"1", "2", "3", "4"}), "paste")
        two = flow({**nodes, "3": "Assign", "6": "End"}, "0>1 1>2 2>3:T 3>6 2>4:F 4>5")
        self.assertEqual(two.method({"1", "2", "3", "4"}), "paste")


class Values(unittest.TestCase):
    def ports(self, f, region):
        d = f.describe(set(region))
        return d["ins"], d["outs"], d["moved"]

    def test_in_out_and_moved(self):
        f = flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "Assign", "5": "End"}, "0>1 1>2 2>3 3>4 4>5",
                 var("A", 1, "var", "A") + var("A", 2, "value", "A + 1") + var("Tmp", 2, "var", "Tmp") + var("Tmp", 3, "value", "Tmp") + var("B", 3, "var", "B") + var("B", 4, "value", "B"),
                 [("local", "A"), ("local", "Tmp"), ("local", "B")])
        self.assertEqual(self.ports(f, "23"), (["A"], ["B"], ["Tmp"]))

    def test_a_value_set_before_it_is_read_is_no_input(self):
        f = flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "End"}, "0>1 1>2 2>3 3>4",
                 var("A", 1, "var", "A") + var("A", 2, "var", "A") + var("A", 3, "value", "A"), [("local", "A")])
        self.assertEqual(self.ports(f, "23"), ([], [], ["A"]))       # but the new action needs an A of its own

    def test_setting_one_attribute_keeps_the_rest_as_input(self):
        f = flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "Assign", "5": "End"}, "0>1 1>2 2>3 3>4 4>5",
                 var("R", 1, "var", "R") + var("R", 2, "var", "R.Name") + var("R", 3, "value", "R") + var("R", 4, "value", "R"), [("local", "R")])
        self.assertEqual(self.ports(f, "23"), (["R"], ["R"], []))

    def test_output_parameters_always_go_out(self):
        f = flow({"0": "Start", "1": "Assign", "2": "End"}, "0>1 1>2", var("Total", 1, "var", "Total", "GenericOutputParameter"), [("out", "Total")])
        self.assertEqual(self.ports(f, "1"), ([], ["Total"], []))

    def test_a_running_total_in_a_loop_goes_in_and_out(self):
        f = flow({"0": "Start", "1": "ForEach", "2": "Assign", "3": "Assign", "4": "End"}, "0>1 1>2:C 2>3 3>1 1>4",
                 var("Sum", 2, "value", "Sum + 1") + var("Sum", 2, "var", "Sum"), [("local", "Sum")])
        self.assertEqual(self.ports(f, "23"), (["Sum"], ["Sum"], []))

    def test_node_outputs(self):
        f = flow({"0": "Start", "1": "DataSet", "2": "ForEach", "3": "Assign", "4": "End"}, "0>1 1>2 2>3:C 3>2 2>4",
                 ["X|2|list|DataSet1.List", "O|2|list|DataSet|DataSet1|UserAction|1", "X|3|value|DataSet1.List.Current.Order.Id", "O|3|value|DataSet|DataSet1|UserAction|1"])
        self.assertEqual(self.ports(f, "3")[0], ["DataSet1.List.Current"])
        self.assertEqual(self.ports(f, "23")[0], ["DataSet1.List"])


class Candidates(unittest.TestCase):
    def test_a_short_flow_has_none(self):
        self.assertEqual(flow(*chain(4)).candidates(), [])

    def test_loops_are_not_cut(self):
        nodes = {"0": "Start", "1": "ForEach", **{str(i): "ExecuteAction" for i in range(2, 9)}, "9": "ExecuteAction", "10": "End"}
        f = flow(nodes, "0>1 1>2:C " + " ".join("%d>%d" % (i, i + 1) for i in range(2, 8)) + " 8>1 1>9 9>10")
        body = {str(i) for i in range(2, 9)}
        for c in f.candidates():
            got = set(c["nodes"])
            self.assertTrue(got <= body or body | {"1"} <= got, got)

    def test_repeats(self):
        nodes = {"0": "Start", "1": "If", "2": "Assign", "3": "FeedbackMessage", "4": "End", "5": "Assign", "6": "FeedbackMessage", "7": "End"}
        more = var("Busy", 2, "value", "False") + var("Busy", 2, "var", "Busy") + ['X|3|arg|"A"'] + var("Busy", 5, "value", "False") + var("Busy", 5, "var", "Busy") + ['X|6|arg|"B"']
        r = flow(nodes, "0>1 1>2:T 2>3 3>4 1>5:F 5>6 6>7", more).repeats()
        self.assertEqual([x["places"] for x in r], [[["2", "3"], ["5", "6"]]])
        self.assertEqual(r[0]["differ"], [dict(node="3", k=0, texts=['"A"', '"B"'])])

    def test_a_long_flow_is_quick(self):
        f, t = flow(*chain(250)), time.time()
        f.candidates()
        self.assertLess(time.time() - t, 20)


class Findings(unittest.TestCase):
    def codes(self, f):
        return {c for c, *_ in f.findings()}

    def test_limits(self):
        self.assertIn("long-flow", self.codes(flow(*chain(25), kind="ClientScreenActionFlow")))
        self.assertNotIn("long-flow", self.codes(flow(*chain(25))))
        self.assertIn("long-flow", self.codes(flow(*chain(45))))

    def test_logic(self):
        f = flow({"0": "Start", "1": "ForEach", "2": "DataSet", "3": "If", "4": "End", "5": "Assign"}, "0>1 1>2:C 2>1 1>3 3>4:T 3>4:F",
                 ["L|3|", "X|3|cond|DataSet2.Count = 0"], public="1")
        self.assertEqual(self.codes(f), {"no-description", "query-in-loop", "empty-test", "no-label", "unreachable"})


class Page(unittest.TestCase):
    def test_nested_items_go_inner_first_and_collapse(self):
        f = flow(*chain(12))
        d = render_proposal.build(f, {"extract": [{"nodes": list("23456"), "name": "Outer"}, {"nodes": ["3", "4"], "name": "Inner"}]})
        self.assertEqual([p["name"] for p in d["proposals"]], ["Inner", "Outer"])
        self.assertEqual(d["count"][:2], [13, 9])
        self.assertNotIn("p0_0", d["result"]["nodes"])

    def test_a_tail_gets_its_end(self):
        d = render_proposal.build(flow(*chain(8)), {"extract": [{"nodes": ["5", "6", "7"], "name": "Rest"}]})
        self.assertEqual(d["result"]["nodes"]["p0_0e"]["type"], "End")

    def test_bad_proposals_are_refused(self):
        f = flow(*chain(9))
        for items in ([{"nodes": ["2", "4"], "name": "A"}], [{"nodes": ["2", "3"]}], [{"candidate": "C9", "name": "A"}], [{"nodes": ["77"], "name": "A"}],
                      [{"nodes": ["2", "3"], "name": "A"}, {"nodes": ["3", "4"], "name": "B"}]):
            with self.assertRaises(SystemExit):
                render_proposal.build(f, {"extract": items})

    def test_every_finding_has_japanese_text(self):
        with open(os.path.join(os.path.dirname(render_proposal.__file__), "analyze_flow.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(set(re.findall(r'out\.append\(\("([a-z-]+)", "official"', src)) - set(render_proposal.FINDINGS), set())


class Lambda(unittest.TestCase):
    def test_built_code(self):
        code = build_lambda.build('Home/On"Ready')
        self.assertIn('var actionPath = "Home/On\\"Ready";', code)
        for word in ("while", "for (", "try", "System.", "Save("):
            self.assertNotIn(word, code.replace("OutSystems.", ""))



class Extracting(unittest.TestCase):
    """The data build_extract.py puts at the top of the lambda."""

    def flow(self, nodes, edges, more=(), variables=()):
        f = flow(nodes, edges, more, variables)
        for i, n in f.nodes.items():
            n.key = "key" + i
        return f

    def build(self, f, *items, only=(), apply=False):
        code = build_extract.build(f, dict(summary="s", extract=list(items)), only, apply)
        rows = lambda name: re.search(r"var %s = new List<\(.*?\)> \{ ?(.*?) \};" % name, code)[1]
        return code, rows

    def linear(self):
        # A is changed inside and read later, Tmp lives inside, B is set inside and read before and after.
        return self.flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "Assign", "5": "End"}, "0>1 1>2 2>3 3>4 4>5",
                         var("A", 1, "value", "A") + var("A", 2, "var", "A") + var("A", 2, "value", "A + 1") + var("Tmp", 2, "var", "Tmp")
                         + var("Tmp", 3, "value", "Tmp") + var("A", 4, "value", "A"), [("local", "A"), ("local", "Tmp")])

    def test_a_changed_variable_goes_in_and_out(self):
        _, rows = self.build(self.linear(), dict(name="Do", nodes=["2", "3"], why="w"))
        self.assertIn('("Do", "in", "A", "AIn", "AIn", "A", "")', rows("ports"))
        self.assertIn('("Do", "out", "A", "A", "A", "", "")', rows("ports"))
        self.assertIn('("Do", 0, "AIn", "A")', rows("passes"))
        self.assertEqual(rows("moved"), '("Do", "Tmp", true)')

    def test_a_variable_used_elsewhere_is_copied_not_dropped(self):
        f = self.flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "End"}, "0>1 1>2 2>3 3>4",
                      var("A", 1, "var", "A") + var("A", 2, "var", "A") + var("A", 3, "value", "A"), [("local", "A")])
        self.assertEqual(self.build(f, dict(name="Do", nodes=["2", "3"], why="w"))[1]("moved"), '("Do", "A", false)')

    def test_nothing_is_saved_without_apply(self):
        item = dict(name="Do", nodes=["2", "3"], why="w")
        self.assertIn("var apply = false;", self.build(self.linear(), item)[0])
        self.assertIn("var apply = true;", self.build(self.linear(), item, apply=True)[0])

    def test_only_picks_items(self):
        code, rows = self.build(self.linear(), dict(name="One", nodes=["2"], why="w"), dict(name="Two", nodes=["3"], why="w"), only=["Two"])
        self.assertNotIn('"One"', code)
        with self.assertRaises(SystemExit):
            self.build(self.linear(), dict(name="One", nodes=["2"], why="w"), only=["Three"])

    def test_nodes_are_known_by_key(self):
        _, rows = self.build(self.linear(), dict(name="Do", nodes=["2", "3"], why="w"))
        self.assertIn('("2", "key2", "Assign 0 3")', rows("known"))
        with self.assertRaises(SystemExit):
            build_extract.build(flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "End"}, "0>1 1>2 2>3"), dict(extract=[dict(name="Do", nodes=["1"], why="w")]), [], False)

    def test_an_input_parameter_used_as_a_scratch_variable_is_refused(self):
        f = self.flow({"0": "Start", "1": "Assign", "2": "Assign", "3": "Assign", "4": "End"}, "0>1 1>2 2>3 3>4",
                      var("P", 1, "var", "P", "GenericInputParameter") + var("P", 2, "value", "P", "GenericInputParameter"), [("in", "P")])
        with self.assertRaises(SystemExit):
            self.build(f, dict(name="Do", nodes=["1", "2"], why="w"))

    def test_text_is_escaped(self):
        self.assertEqual(build_extract.cs('a"\n\\é'), '"a\\u0022\\u000a\\u005c\\u00e9"')

    def test_a_value_inside_a_text_literal_stays(self):
        self.assertEqual(outside_strings('"X.Y " + X.Y', "X.Y", "P"), '"X.Y " + P')

    def test_the_lambda_keeps_to_the_contract_6_subset(self):
        code, _ = self.build(self.linear(), dict(name="Do", nodes=["2", "3"], why="w"))
        for bad in (r"\bfor \(", r"\bwhile\b", r"\btry\b", r"\bFunc<", r"\bAction<", r"\bSystem\.", r"\bConsole\b", r"\.GetPropert"):
            self.assertIsNone(re.search(bad, code), bad)


if __name__ == "__main__":
    unittest.main()
