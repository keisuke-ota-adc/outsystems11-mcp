// Extract ranges of one action flow into new actions, all in one call. scripts/build_extract.py writes the
// data at the top from the probe and the agreed proposal; never fill it in by hand.
//
// For each item: create the action with its parameters, copy the range into it (IObject.Copy keeps the
// connectors and expressions between the copied nodes), rewrite the expressions that read something outside,
// put a call where the range was, and delete the originals. At the end it compares the module's errors with
// those from before, and throws, so nothing is saved, if there is a new one or an expression still points across.
//
// The body keeps to the C# subset of MCP contract 6: no while/for, no local functions, no delegates.
eSpace => {
    //DATA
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
    if (found.Count != 1) throw new Exception("EXTRACT refused: " + found.Count + " actions named " + actionPath);
    var act = found[0];
    var isClient = !(act is OutSystems.Model.Logic.IServerAction || act is OutSystems.Model.Logic.IServiceAction);

    // The flow must be the one the proposal was made from. Nodes are found by key: the order of act.Nodes isn't stable.
    var cur = new Dictionary<string, OutSystems.Model.Logic.Nodes.IActionNode>();   // what stands for each numbered node now
    var numbers = new Dictionary<string, string>();
    foreach (var k in known) numbers[k.key] = k.id;
    foreach (var n in act.Nodes) cur[numbers.ContainsKey(n.Key.ToString()) ? numbers[n.Key.ToString()] : "new " + cur.Count] = n;
    if (cur.Count != known.Count || known.Any(k => !cur.ContainsKey(k.id) || k.shape != cur[k.id].GetType().Name + " "
        + cur[k.id].GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().Sum(x => (x.Text ?? "").Length) + " "
        + string.Join("+", cur[k.id].Connectors.Where(c => c.Target != null).Select(c => numbers.ContainsKey(c.Target.Key.ToString()) ? numbers[c.Target.Key.ToString()] : "new").OrderBy(i => i, StringComparer.Ordinal))))
        throw new Exception("EXTRACT refused: the flow has changed since it was read. Read it again.");
    var oldErrors = new HashSet<string>(eSpace.GetValidationMessages().Where(m => m.Type == OutSystems.Model.ValidationMessageType.Error).Select(m => m.Id + ": " + m.Detail));

    var added = new List<(OutSystems.Model.Logic.Nodes.IActionNode node, List<string> ids)>();   // nodes put in the flow, and what they replace
    var report = new List<string>();
    var created = new List<OutSystems.Model.Logic.IAction>();

    foreach (var item in items) {
        var taken = act is OutSystems.Model.UI.Mobile.IScreenAction
            ? (act.Parent is OutSystems.Model.UI.Mobile.IMobileScreen s0 ? s0.ScreenActions.Any(a => a.Name == item.name) : ((OutSystems.Model.UI.Mobile.IMobileBlock)act.Parent).ScreenActions.Any(a => a.Name == item.name))
            : eSpace.ServerActions.Any(a => a.Name == item.name) || eSpace.ClientActions.Any(a => a.Name == item.name) || eSpace.ServiceActions.Any(a => a.Name == item.name);
        if (taken) throw new Exception("EXTRACT refused: there is already an action named " + item.name);
        OutSystems.Model.Logic.IAction neu = null;
        if (act.Parent is OutSystems.Model.UI.Mobile.IMobileScreen s1) neu = s1.CreateScreenAction(item.name);
        else if (act.Parent is OutSystems.Model.UI.Mobile.IMobileBlock b1) neu = b1.CreateScreenAction(item.name);
        else if (isClient) { var c1 = eSpace.CreateClientAction(item.name); if (act is OutSystems.Model.Logic.IClientAction c0) c1.Folder = c0.Folder; neu = c1; }
        else { var v1 = eSpace.CreateServerAction(item.name); if (act is OutSystems.Model.Logic.IServerAction v0) v1.Folder = v0.Folder; neu = v1; }
        neu.Description = item.description;
        created.Add(neu);

        foreach (var place in places.Where(p => p.item == item.name)) {
            var region = place.ids.Select(k => cur[k]).Concat(added.Where(m => m.ids.All(k => place.ids.Contains(k))).Select(m => m.node)).GroupBy(n => n.Key).Select(g => g.First()).ToList();
            var keys = new HashSet<string>(region.Select(n => n.Key.ToString()));
            var entry = cur[place.entry];
            var x = entry.HorizontalPosition; var y = entry.VerticalPosition;
            var ways = region.SelectMany(n => n.Connectors).Where(c => c.Target != null && !keys.Contains(c.Target.Key.ToString())).ToList();
            var next = ways.Select(c => (OutSystems.Model.Logic.Nodes.IActionNode)c.Target).GroupBy(n => n.Key).Select(g => g.First()).ToList();
            var into = act.Nodes.Where(n => !keys.Contains(n.Key.ToString()) && !(n is OutSystems.Model.Logic.Nodes.ICommentNode)).SelectMany(n => n.Connectors).Where(c => c.Target != null && c.Target.Key.Equals(entry.Key)).ToList();
            var notes = act.Nodes.OfType<OutSystems.Model.Logic.Nodes.ICommentNode>().Where(c => c.Connectors.Any(k => k.Target != null) && c.Connectors.All(k => k.Target == null || keys.Contains(k.Target.Key.ToString()))).ToList();

            if (place.first) {
                // Parameters. A temporary Assign tells the type of what is passed. It has to be in the flow, in front of
                // the range and then behind it: an expression only sees the nodes that run before it.
                var typer = act.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>();
                var typed = typer.CreateAssignment();
                foreach (var c in into) ((OutSystems.Model.Logic.IActionConnector)c).Target = typer;
                typer.Target = entry;
                foreach (var p in ports.Where(p => p.item == item.name).OrderBy(p => p.dir + (p.sets == "" ? "" : "2"))) {
                    if (p.dir == "out" && p.sets != "" && !typer.Target.Key.Equals(next[0].Key)) {
                        foreach (var c in into) ((OutSystems.Model.Logic.IActionConnector)c).Target = entry;
                        foreach (var c in ways) ((OutSystems.Model.Logic.IActionConnector)c).Target = typer;
                        typer.Target = next[0];
                    }
                    typed.SetValue(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.value));
                    var type = typed.Value.Type;
                    if (type == null) throw new Exception("EXTRACT refused: can't tell the type of " + p.value);
                    if (p.dir == "in") { var ip = neu.CreateInputParameter(p.bind); ip.DataType = type; ip.IsMandatory = true; ip.Description = p.description; }
                    else { var op = neu.CreateOutputParameter(p.bind); op.DataType = type; op.Description = p.description; }
                }
                foreach (var c in into) ((OutSystems.Model.Logic.IActionConnector)c).Target = entry;
                foreach (var c in ways) ((OutSystems.Model.Logic.IActionConnector)c).Target = next[0];
                typer.Delete();
                foreach (var v in act.LocalVariables.Where(v => moved.Any(m => m.item == item.name && m.name == v.Name)).ToList()) neu.Copy(v);

                // The ways out lead to an End while the range is copied, so the copy ends there.
                var stop = act.CreateNode<OutSystems.Model.Logic.Nodes.IEndNode>();
                stop.HorizontalPosition = x; stop.VerticalPosition = region.Max(n => n.VerticalPosition) + 1371;
                foreach (var c in ways) ((OutSystems.Model.Logic.IActionConnector)c).Target = stop;
                var from = region.Concat(notes).ToList();
                if (ways.Count > 0) from.Add(stop);
                var copies = neu.Copy(from.Cast<OutSystems.Model.IObjectSignature>()).Cast<OutSystems.Model.Logic.Nodes.IActionNode>().ToList();
                if (copies.Count != from.Count || copies.Where((c, i) => c.GetType() != from[i].GetType()).Any()) throw new Exception("EXTRACT refused: the copy differs from the range");
                stop.Delete();

                var start = neu.CreateNode<OutSystems.Model.Logic.Nodes.IStartNode>();
                start.HorizontalPosition = x; start.VerticalPosition = y - 1371;
                var head = copies[from.FindIndex(n => n.Key.Equals(entry.Key))];
                start.Target = head;
                // Expressions that read a parameter, or something that became one.
                var todo = new List<(OutSystems.Model.Expressions.IExpression x, string text)>();
                foreach (var t in texts.Where(t => t.item == item.name)) {
                    var copy = copies[from.FindIndex(n => n.Key.Equals(cur[t.id].Key))];
                    var all = copy is OutSystems.Model.Logic.Nodes.IAssignNode asg
                        ? asg.Assignments.SelectMany(a => new List<OutSystems.Model.Expressions.IExpression> { a.Value, a.Variable }).ToList()
                        : copy.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().ToList();
                    todo.Add((all.Where(e => e != null && !string.IsNullOrEmpty(e.Text)).ToList()[t.k], t.text));
                }
                foreach (var t in todo) t.x.Text = t.text;

                // A variable that goes in and out is the Output Parameter inside; it starts with the value passed in.
                var both = ports.Where(p => p.item == item.name && p.dir == "in" && p.sets != "").ToList();
                if (both.Count > 0) {
                    var set = neu.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>();
                    set.HorizontalPosition = x; set.VerticalPosition = y - 1371; start.VerticalPosition = y - 2742;
                    start.Target = set; set.Target = head;
                    foreach (var p in both) { var z = set.CreateAssignment(); z.SetVariable(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.sets)); z.SetValue(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.bind)); }
                }
                // The outputs of nodes inside that are read afterwards are handed over on the way out.
                var give = ports.Where(p => p.item == item.name && p.dir == "out" && p.sets != "").ToList();
                if (give.Count > 0) {
                    var last = copies[copies.Count - 1];
                    var set = neu.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>();
                    set.HorizontalPosition = last.HorizontalPosition; set.VerticalPosition = last.VerticalPosition;
                    last.VerticalPosition = last.VerticalPosition + 1371;
                    foreach (var c in copies.Where(n => !(n is OutSystems.Model.Logic.Nodes.ICommentNode)).SelectMany(n => n.Connectors).Where(c => c.Target != null && c.Target.Key.Equals(last.Key)).ToList()) ((OutSystems.Model.Logic.IActionConnector)c).Target = set;
                    set.Target = last;
                    foreach (var p in give) { var z = set.CreateAssignment(); z.SetVariable(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.bind)); z.SetValue(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.value)); }
                }
                foreach (var p in ports.Where(p => p.item == item.name && p.bind != p.name)) {
                    if (p.dir == "in") neu.InputParameters.First(q => q.Name == p.bind).Name = p.name;
                    else neu.OutputParameters.First(q => q.Name == p.bind).Name = p.name;
                }
                var top = neu.Nodes.Min(n => n.VerticalPosition) - 800; var left = neu.Nodes.Min(n => n.HorizontalPosition) - 1371;
                foreach (var n in neu.Nodes) { n.VerticalPosition = n.VerticalPosition - top; n.HorizontalPosition = n.HorizontalPosition - left; }
            }

            // The call, in the range's place.
            OutSystems.Model.Logic.Nodes.IActionNode call = null; var callName = "";
            var args = new List<OutSystems.Model.IArgument>();
            if (isClient) { var c2 = act.CreateNode<OutSystems.Model.Logic.Nodes.IExecuteClientActionNode>(); c2.Action = neu; call = c2; callName = c2.Name; args = c2.Arguments.ToList(); }
            else { var v2 = act.CreateNode<OutSystems.Model.Logic.Nodes.IExecuteServerActionNode>(); v2.Action = neu; call = v2; callName = v2.Name; args = v2.Arguments.ToList(); }
            call.HorizontalPosition = x; call.VerticalPosition = y;
            foreach (var c in into) ((OutSystems.Model.Logic.IActionConnector)c).Target = call;
            foreach (var g in passes.Where(g => g.item == item.name && g.place == place.number)) args.First(a => a.Parameter.Name == g.param).SetValue(OutSystems.Model.Expressions.ExpressionDefinition.Parse(g.text));
            var tail = call; var made = new List<OutSystems.Model.Logic.Nodes.IActionNode> { call };
            var back = ports.Where(p => p.item == item.name && p.dir == "out" && p.sets == "").ToList();
            if (back.Count > 0) {
                var set = act.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>();
                set.HorizontalPosition = x; set.VerticalPosition = y + 1371;
                if (isClient) ((OutSystems.Model.Logic.Nodes.IExecuteClientActionNode)call).Target = set; else ((OutSystems.Model.Logic.Nodes.IExecuteServerActionNode)call).Target = set;
                tail = set; made.Add(set);
                foreach (var p in back) { var z = set.CreateAssignment(); z.SetVariable(OutSystems.Model.Expressions.ExpressionDefinition.Parse(p.value)); z.SetValue(OutSystems.Model.Expressions.ExpressionDefinition.Parse(callName + "." + p.name)); }
            }
            var after = next.FirstOrDefault();
            if (next.Count != 1) {
                after = act.CreateNode<OutSystems.Model.Logic.Nodes.IEndNode>();
                after.HorizontalPosition = x; after.VerticalPosition = tail.VerticalPosition + 1371;
                made.Add(after);
            }
            if (tail is OutSystems.Model.Logic.Nodes.IAssignNode ta) ta.Target = after;
            else if (tail is OutSystems.Model.Logic.Nodes.IExecuteClientActionNode tc) tc.Target = after;
            else if (tail is OutSystems.Model.Logic.Nodes.IExecuteServerActionNode ts) ts.Target = after;
            foreach (var r in rereads.Where(r => r.item == item.name).ToList()) {
                var n = cur[r.id];
                var all = n is OutSystems.Model.Logic.Nodes.IAssignNode asg
                    ? asg.Assignments.SelectMany(a => new List<OutSystems.Model.Expressions.IExpression> { a.Value, a.Variable }).ToList()
                    : n.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().ToList();
                all.Where(e => e != null && !string.IsNullOrEmpty(e.Text)).ToList()[r.k].Text = r.text.Replace("\u0001", callName);
            }

            foreach (var c in notes) c.Delete();
            foreach (var n in region) n.Delete();
            added = added.Where(m => !keys.Contains(m.node.Key.ToString())).ToList();
            foreach (var n in made) added.Add((n, place.ids));
            foreach (var k in place.ids) cur[k] = call;
        }
        foreach (var v in act.LocalVariables.Where(v => moved.Any(m => m.item == item.name && m.name == v.Name && m.drop)).ToList()) v.Delete();
    }

    // Nothing may point from one action into another's nodes or variables.
    foreach (var a in created.Concat(new List<OutSystems.Model.Logic.IAction> { act })) {
        var others = new HashSet<string>(created.Concat(new List<OutSystems.Model.Logic.IAction> { act }).Where(b => !b.Key.Equals(a.Key))
            .SelectMany(b => b.Nodes.Select(n => n.Key.ToString()).Concat(b.LocalVariables.Select(v => v.Key.ToString())).Concat(b.InputParameters.Select(v => v.Key.ToString()))));
        foreach (var n in a.Nodes) foreach (var e in n.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>())
            if (e.Root != null && e.Root.UsedObjects.Any(o => o.Key != null && others.Contains(o.Key.ToString()))) throw new Exception("EXTRACT refused: in " + a.Name + ", \"" + e.Text + "\" reads something in another action");
        report.Add(a.Name + ": " + a.Nodes.Count(n => !(n is OutSystems.Model.Logic.Nodes.ICommentNode)) + " nodes; in " + string.Join(", ", a.InputParameters.Select(p => p.Name + " " + p.DataType.ToString().Split('(')[0].Trim()))
            + "; out " + string.Join(", ", a.OutputParameters.Select(p => p.Name + " " + p.DataType.ToString().Split('(')[0].Trim())) + "; local " + string.Join(", ", a.LocalVariables.Select(v => v.Name)));
        foreach (var n in a.Nodes) report.Add("  " + n.DisplayName + " [" + string.Join(" ; ", n.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().Select(e => e.Text)) + "] -> " + string.Join(", ", n.Connectors.Select(c => c.Target == null ? "nothing" : c.Target.DisplayName)));
    }
    var newErrors = eSpace.GetValidationMessages().Where(m => m.Type == OutSystems.Model.ValidationMessageType.Error).Select(m => m.Id + ": " + m.Detail).Where(m => !oldErrors.Contains(m)).ToList();
    if (newErrors.Count > 0) throw new Exception("EXTRACT refused, new errors:\n" + string.Join("\n", newErrors) + "\n" + string.Join("\n", report));
    if (!apply) throw new Exception("PROBE:\n" + string.Join("\n", report));
}
