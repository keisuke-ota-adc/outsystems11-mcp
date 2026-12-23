// Read-only: report what each node of one action flow reads, writes and calls, so that scripts/analyze_flow.py
// can diagnose the flow and find the parts worth extracting. Nothing is changed: the lambda always throws,
// and the text after "PROBE:" is its output. scripts/build_lambda.py fills in the action's name.
//
// The body keeps to the C# subset of MCP contract 6: no while/for, no local functions, no delegates.
//
// Output lines, fields separated by "|" (a "|" or a line break inside a field is replaced):
//   ACTION|path|kind|public|description      kind = the flow's type name, e.g. ClientScreenActionFlow
//   V|scope|name|type|description            scope = in, out or local
//   N|id|type|label|x|y|disabled|size|key    id = the node's place among the keys: the order of the action's node list
//                                            changes from call to call (seen 2026-12-23 on 11.55.102);
//                                            size = the length of its expressions, to see a later change
//   E|from|to|kind                           T/F If, C For Each body, S/O Switch, blank otherwise
//   K|id|called action|its type              Run Server/Client Action nodes
//   X|id|role|text                           an expression; role = cond, list, value (assigned), var (assigned to) or arg;
//                                            the text is whole, with ␊ for a line break
//   O|id|role|type|name|owner type|node id   an object the expression above it uses; node id when it's a node of this flow
//   T|id|reminder|text                       a comment's text
//   L|id|label                               the Label of an If, Switch, For Each or Assign (blank when missing)
//   M|id|rule|message                        a TrueChange message on a node of this flow
eSpace => {
    var actionPath = "Home/OnReady";   // "Screen/Action", "Block/Action", or a server or client action name

    var parts = actionPath.Split('/');
    var found = new List<OutSystems.Model.Logic.IAction>();
    if (parts.Length == 1) {
        found.AddRange(eSpace.ServerActions.Where(a => a.Name == actionPath));
        found.AddRange(eSpace.ClientActions.Where(a => a.Name == actionPath));
        found.AddRange(eSpace.ServiceActions.Where(a => a.Name == actionPath));
    } else {
        foreach (var f in eSpace.MobileFlows) foreach (var fn in f.Nodes) {
            if (fn is OutSystems.Model.UI.Mobile.IMobileScreen s && s.Name == parts[0]) found.AddRange(s.ScreenActions.Where(a => a.Name == parts[1]));
            if (fn is OutSystems.Model.UI.Mobile.IMobileBlock b && b.Name == parts[0]) found.AddRange(b.ScreenActions.Where(a => a.Name == parts[1]));
        }
    }
    if (found.Count == 0) throw new Exception("ACTION NOT FOUND: " + actionPath);
    if (found.Count > 1) throw new Exception("ACTION NAME IS AMBIGUOUS (" + found.Count + "): " + actionPath);
    var act = found[0];

    var rows = new List<List<string>>();
    var isPublic = (act is OutSystems.Model.Logic.IServerAction sa && sa.Public) || (act is OutSystems.Model.Logic.IClientAction ca && ca.Public)
        || (act is OutSystems.Model.Logic.IServiceAction va && va.Public);
    rows.Add(new List<string> { "ACTION", actionPath, act.GetType().Name, isPublic ? "1" : "0", act.Description });
    foreach (var v in act.InputParameters) rows.Add(new List<string> { "V", "in", v.Name, v.DataType == null ? "" : v.DataType.ToString(), v.Description });
    foreach (var v in act.OutputParameters) rows.Add(new List<string> { "V", "out", v.Name, v.DataType == null ? "" : v.DataType.ToString(), v.Description });
    foreach (var v in act.LocalVariables) rows.Add(new List<string> { "V", "local", v.Name, v.DataType == null ? "" : v.DataType.ToString(), v.Description });

    var nodes = act.Nodes.OrderBy(n => n.Key.ToString(), StringComparer.Ordinal).ToList();
    var ids = new Dictionary<string, string>();
    foreach (var n in nodes) ids[n.Key.ToString()] = ids.Count.ToString();

    foreach (var n in nodes) {
        var id = ids[n.Key.ToString()];
        rows.Add(new List<string> { "N", id, n.GetType().Name, n.DisplayName, n.HorizontalPosition.ToString(), n.VerticalPosition.ToString(), n.IsDisabled ? "1" : "0",
            n.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().Sum(x => (x.Text ?? "").Length).ToString(), n.Key.ToString() });

        // Connectors, in the order TidyActionFlow.cs lists them.
        var to = new List<(OutSystems.Model.IObject t, string k)>();
        if (n is OutSystems.Model.Logic.Nodes.IIfNode i) { to.Add((i.TrueTarget, "T")); to.Add((i.FalseTarget, "F")); }
        else if (n is OutSystems.Model.Logic.Nodes.IForEachNode fe) { to.Add((fe.CycleTarget, "C")); to.Add((fe.Target, "")); }
        else if (n is OutSystems.Model.Logic.Nodes.ISwitchNode sw) { foreach (var c in sw.Conditions) to.Add((c.Target, "S")); to.Add((sw.OtherwiseTarget, "O")); }
        else if (n is OutSystems.Model.Logic.Nodes.ICommentNode cm) { foreach (var c in cm.Connectors) to.Add((c.Target, "")); }
        else foreach (var c in n.Connectors) to.Add((c.Target, ""));
        foreach (var e in to) if (e.t != null && ids.ContainsKey(e.t.Key.ToString())) rows.Add(new List<string> { "E", id, ids[e.t.Key.ToString()], e.k });

        if (n is OutSystems.Model.Logic.Nodes.ICommentNode co) { rows.Add(new List<string> { "T", id, co.IsReminder ? "1" : "0", co.Text }); continue; }
        if (n is OutSystems.Model.Logic.Nodes.IExecuteServerActionNode xs && xs.Action != null) rows.Add(new List<string> { "K", id, xs.Action.Name, xs.Action.GetType().Name });
        if (n is OutSystems.Model.Logic.Nodes.IExecuteClientActionNode xc && xc.Action != null) rows.Add(new List<string> { "K", id, xc.Action.Name, xc.Action.GetType().Name });
        if (n is OutSystems.Model.Logic.Nodes.IIfNode i2) rows.Add(new List<string> { "L", id, i2.Label });
        if (n is OutSystems.Model.Logic.Nodes.ISwitchNode sw2) rows.Add(new List<string> { "L", id, sw2.Label });
        if (n is OutSystems.Model.Logic.Nodes.IForEachNode fe2) rows.Add(new List<string> { "L", id, fe2.Label });
        if (n is OutSystems.Model.Logic.Nodes.IAssignNode as2) rows.Add(new List<string> { "L", id, as2.Label });

        // The expressions, each with its part in the node.
        var exprs = new List<(OutSystems.Model.Expressions.IExpression x, string role)>();
        if (n is OutSystems.Model.Logic.Nodes.IAssignNode asg) foreach (var a in asg.Assignments) { exprs.Add((a.Value, "value")); exprs.Add((a.Variable, "var")); }
        else foreach (var x in n.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>())
            exprs.Add((x, n is OutSystems.Model.Logic.Nodes.IIfNode || n is OutSystems.Model.Logic.Nodes.ISwitchNode ? "cond" : n is OutSystems.Model.Logic.Nodes.IForEachNode ? "list" : "arg"));
        foreach (var x in exprs) {
            if (x.x == null || string.IsNullOrEmpty(x.x.Text)) continue;
            rows.Add(new List<string> { "X", id, x.role, x.x.Text.Replace("\r", "").Replace("\n", "␊") });
            if (x.x.Root == null) continue;
            foreach (var o in x.x.Root.UsedObjects) {
                var key = o.Key == null ? "" : o.Key.ToString();
                rows.Add(new List<string> { "O", id, x.role, o.GetType().Name, o.DisplayName, o.Parent == null ? "" : o.Parent.GetType().Name, ids.ContainsKey(key) ? ids[key] : "" });
            }
        }
        // What a Refresh Data node refreshes isn't an expression.
        if (n is OutSystems.Model.Logic.Nodes.IRefreshDataNode rd && rd.DataSource != null)
            rows.Add(new List<string> { "O", id, "arg", rd.DataSource.GetType().Name, rd.DataSource.DisplayName, rd.DataSource.Parent == null ? "" : rd.DataSource.Parent.GetType().Name, "" });
        foreach (var m in n.GetValidationMessages()) rows.Add(new List<string> { "M", id, m.Id, m.Message + ": " + m.Detail });
    }
    throw new Exception("PROBE:\n" + string.Join("\n", rows.Select(r => r[0] == "X" ? string.Join("|", r) : string.Join("|", r.Select(c => {
        var t = (c ?? "").Replace("|", "/").Replace("\r", " ").Replace("\n", " ");
        return t.Length > 300 ? t.Substring(0, 299) + "…" : t;
    })))));
}
