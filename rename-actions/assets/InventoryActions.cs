// Read-only: list every action of the module with what a naming review needs, so that scripts/analyze_names.py
// can find the module's own habits and the names that stand out. Nothing is changed: the lambda always throws,
// and the text after "PROBE:" is its output. scripts/build_inventory.py fills in the scope.
//
// The body keeps to the C# subset of MCP contract 6: no while/for, no local functions, no delegates.
//
// Every action gets an A row, because the habits come from the whole module. The rows below it are only for the
// actions in scope: a screen, a block, a folder, "Screen/Action", an action name, "*" for all, "" for none.
//
// Output lines, fields separated by "|" (a "|" or a line break inside a field is replaced):
//   MODULE|name|scope|number of screens and blocks
//   A|id|kind|owner|folder|name|public|function|outputs|uses
//                       kind = Server, Client, Service or Screen; owner = the screen or block; outputs = the types;
//                       uses = the number of referrers in this module
//   L|id|event          the action handles this lifecycle event of its screen or block
//   M|id|timer          a timer of the module runs the action
//   T|source|names      names that are taken: entity (its CRUD actions), role, or ref (used from another module)
//   J|owner|action|text what follows each "$actions" in a JavaScript node of that action
//   D|id|description|key
//   I|id|in/out|name|type|description     a parameter
//   U|id|referrer type|name|owner type|owner     where the action is used
//   K|id|kind|name      an action it calls; kind = entity or action
//   Q|id|name|text      the start of a SQL statement
//   F|id|text           its nodes from top to bottom, as "type name"
eSpace => {
    var scope = "";   // "Home", "Home/SaveOnClick", a folder, an action name, "*" or ""

    var rows = new List<List<string>>();
    var all = new List<(OutSystems.Model.Logic.IAction a, string kind, string owner, string folder, bool pub, bool fn)>();
    foreach (var a in eSpace.ServerActions) all.Add((a, "Server", "", a.Folder == null ? "" : a.Folder.Name, a.Public, a.Function));
    foreach (var a in eSpace.ClientActions) all.Add((a, "Client", "", a.Folder == null ? "" : a.Folder.Name, a.Public, a.Function));
    foreach (var a in eSpace.ServiceActions) all.Add((a, "Service", "", a.Folder == null ? "" : a.Folder.Name, a.Public, false));

    var life = new List<(OutSystems.Model.UI.Mobile.Events.IUILifeCycleEvent e, string name)>();
    var owners = 0;
    foreach (var f in eSpace.MobileFlows) foreach (var n in f.Nodes) {
        if (n is OutSystems.Model.UI.Mobile.IMobileScreen s) {
            owners = owners + 1;
            foreach (var a in s.ScreenActions) all.Add((a, "Screen", s.Name, "", false, false));
            life.Add((s.OnInitialize, "OnInitialize")); life.Add((s.OnReady, "OnReady"));
            life.Add((s.OnRender, "OnRender")); life.Add((s.OnDestroy, "OnDestroy"));
        }
        if (n is OutSystems.Model.UI.Mobile.IMobileBlock b) {
            owners = owners + 1;
            foreach (var a in b.ScreenActions) all.Add((a, "Screen", b.Name, "", false, false));
            life.Add((b.OnInitialize, "OnInitialize")); life.Add((b.OnReady, "OnReady")); life.Add((b.OnRender, "OnRender"));
            life.Add((b.OnDestroy, "OnDestroy")); life.Add((b.OnParametersChanged, "OnParametersChanged"));
        }
    }
    rows.Add(new List<string> { "MODULE", eSpace.Name, scope, owners.ToString() });

    // Ids follow the keys: the order of a module's lists may change from call to call.
    var ids = new Dictionary<string, string>();
    var ordered = all.OrderBy(x => x.a.Key.ToString(), StringComparer.Ordinal).ToList();
    foreach (var x in ordered) ids[x.a.Key.ToString()] = (ids.Count + 1).ToString();
    foreach (var x in ordered) rows.Add(new List<string> { "A", ids[x.a.Key.ToString()], x.kind, x.owner, x.folder, x.a.Name, x.pub ? "1" : "0", x.fn ? "1" : "0",
        string.Join(",", x.a.OutputParameters.Select(p => p.DataType == null ? "" : p.DataType.ToString())), x.a.Referrers.Count().ToString() });

    foreach (var e in life) if (e.e != null && e.e.Destination != null && ids.ContainsKey(e.e.Destination.Key.ToString()))
        rows.Add(new List<string> { "L", ids[e.e.Destination.Key.ToString()], e.name });
    foreach (var t in eSpace.Timers) if (t.Action != null && ids.ContainsKey(t.Action.Key.ToString()))
        rows.Add(new List<string> { "M", ids[t.Action.Key.ToString()], t.Name });

    // Names that are taken without being an action of this module.
    var entities = new List<OutSystems.Model.Data.IEntitySignature>();
    entities.AddRange(eSpace.Entities);
    foreach (var r in eSpace.References) entities.AddRange(r.Entities);
    foreach (var en in entities) {
        var crud = new List<OutSystems.Model.Logic.IEntityActionSignature> { en.GetAction };
        if (en is OutSystems.Model.Data.IServerEntitySignature se) crud.AddRange(new[] { se.CreateAction, se.CreateOrUpdateAction, se.UpdateAction, se.GetForUpdateAction, se.DeleteAction, se.CreateOrUpdateAllAction, se.DeleteAllAction });
        if (en is OutSystems.Model.Data.IClientEntitySignature ce) crud.AddRange(new[] { ce.CreateAction, ce.CreateOrUpdateAction, ce.UpdateAction, ce.DeleteAction, ce.CreateOrUpdateAllAction, ce.DeleteAllAction });
        var made = crud.Where(c => c != null).Select(c => c.Name).Distinct().ToList();
        if (made.Count > 0) rows.Add(new List<string> { "T", "entity", string.Join(",", made) });
    }
    foreach (var r in eSpace.Roles) rows.Add(new List<string> { "T", "role",
        string.Join(",", new[] { r.CheckRoleAction, r.CheckRoleClientSideAction, r.GrantRoleAction, r.RevokeRoleAction }.Where(c => c != null).Select(c => c.Name).Distinct()) });
    foreach (var r in eSpace.References) {
        var names = r.ServerActions.Select(a => a.Name).Concat(r.ClientActions.Select(a => a.Name)).Concat(r.ServiceActions.Select(a => a.Name)).Distinct().ToList();
        if (names.Count > 0) rows.Add(new List<string> { "T", "ref", string.Join(",", names) });
    }

    foreach (var x in ordered) foreach (var js in x.a.Nodes.OfType<OutSystems.Model.Logic.Nodes.IJavaScriptNode>())
        foreach (var part in (js.JavaScript ?? "").Split(new[] { "$actions" }, StringSplitOptions.None).Skip(1))
            rows.Add(new List<string> { "J", x.owner, x.a.Name, part.Length > 80 ? part.Substring(0, 80) : part });

    foreach (var x in ordered) {
        if (scope != "*" && (scope == "" || (scope != x.a.Name && scope != x.owner && scope != x.folder && scope != x.owner + "/" + x.a.Name))) continue;
        var id = ids[x.a.Key.ToString()];
        rows.Add(new List<string> { "D", id, x.a.Description, x.a.Key.ToString() });
        foreach (var p in x.a.InputParameters) rows.Add(new List<string> { "I", id, "in", p.Name, p.DataType == null ? "" : p.DataType.ToString(), p.Description });
        foreach (var p in x.a.OutputParameters) rows.Add(new List<string> { "I", id, "out", p.Name, p.DataType == null ? "" : p.DataType.ToString(), p.Description });
        foreach (var r in x.a.Referrers) {
            // The nearest action, screen, block or timer around the referrer.
            OutSystems.Model.IModelObject at = r;
            foreach (var step in new[] { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20 }) {
                if (at.Parent == null || at is OutSystems.Model.Logic.IAction || at is OutSystems.Model.UI.Mobile.IMobileFlowNode || at is OutSystems.Model.Processes.ITimer) break;
                at = at.Parent;
            }
            rows.Add(new List<string> { "U", id, r.GetType().Name, r.DisplayName, at.GetType().Name, (at is OutSystems.Model.UI.Mobile.IScreenAction && at.Parent != null ? at.Parent.DisplayName + "/" : "") + at.DisplayName });
        }
        foreach (var n in x.a.Nodes) {
            if (n is OutSystems.Model.Logic.Nodes.IExecuteServerActionNode xs && xs.Action != null) rows.Add(new List<string> { "K", id, xs.Action is OutSystems.Model.Logic.IEntityActionSignature ? "entity" : "action", xs.Action.Name });
            if (n is OutSystems.Model.Logic.Nodes.IExecuteClientActionNode xc && xc.Action != null) rows.Add(new List<string> { "K", id, xc.Action is OutSystems.Model.Logic.IEntityActionSignature ? "entity" : "action", xc.Action.Name });
            if (n is OutSystems.Model.Logic.Nodes.ISQLNode q) rows.Add(new List<string> { "Q", id, q.Name, q.Statement });
        }
        rows.Add(new List<string> { "F", id, string.Join(" > ", x.a.Nodes.OrderBy(n => n.VerticalPosition).ThenBy(n => n.HorizontalPosition).Take(60).Select(n => n.GetType().Name + " " + (n.DisplayName != null && n.DisplayName.Length > 60 ? n.DisplayName.Substring(0, 59) + "…" : n.DisplayName))) });
    }

    throw new Exception("PROBE:\n" + string.Join("\n", rows.Select(r => string.Join("|", r.Select(c => {
        var t = (c ?? "").Replace("|", "/").Replace("\r", " ").Replace("\n", " ");
        var most = r[0] == "T" || r[0] == "F" ? 4000 : 200;
        return t.Length > most ? t.Substring(0, most - 1) + "…" : t;
    })))));
}
