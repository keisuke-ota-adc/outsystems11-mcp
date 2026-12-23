// Tidy an existing action flow on request: re-place every node by fixed rules so the normal path reads top to bottom, keep comments next to the node they annotated, and refuse to move anything unless the result has no overlapping nodes and no forward edge pointing upward. Preview first (apply = false): nothing is saved, and the PROBE output lists each node's position before and after, with the reason each moved node moved.
// Context: run it only when the user asks to tidy a named action, because it replaces the developer's layout (light = true keeps it and only fixes what overlaps or points up). Typed Model API only. Rules:
//   - Start stays where it is, unless the layout overlaps or points up: then the flow starts at the top (y = 800).
//   - Layout: the flow is split into single-entry single-exit regions (the two sides of an If up to the point where they merge, the conditions of a Switch, the body of a For Each). Each region is laid out on its own and placed beside the others as far left as its cells allow, row by row, so the flow stays compact; a region moves further right, or its last node down to the row above the merge point, only when that keeps a straight line from running through a node. Merge points and loop exits sit below everything their branches or body hold.
//   - If: an If whose branch skips straight to where the other branch merges back sends the skip down and the branch with nodes to the side, so the skip line doesn't run through those nodes. Otherwise, when one branch ends abnormally (every way out of it raises an exception or passes an Error message) or ends normally within three nodes while the other goes on, that branch takes the side and the other goes down, whether it is True or False. Otherwise True goes down and False to the side, as in OutSystems' own templates (trueDown = false swaps them). The side branch starts on the If's row.
//   - A side branch of up to three nodes that ends on its own without branching (a guard) lies on the If's row, left to right.
//   - The main path (Start, then the branch that goes down at each If, For Each exit and Switch Otherwise) is one column; its nodes are placed first. When it ends in an End, that End sits on the lowest row of the flow.
//   - Switch: conditions one column each to the right, in their order, except that conditions whose branch ends abnormally move to the right end; Otherwise down. For Each: body one column right on its row, exit down. Merges below their deepest branch, back in the main column.
//   - Exception-handler chains in their own columns, one empty column clear of the rows they span; a comment linked to a node sits one column left of it (else right of it, else half a row above), where neither it nor its line touches a node or another line; other comments keep their offset from the nearest node; unreachable nodes parked in a column of their own.
//   - keepSpacing: the column width and row height are measured from the flow's own connected nodes (clamped to a readable range), so a tidied flow keeps the density the developer used.
//   - setIfLabels: an If with no label gets a label made from its condition. The preview always lists the suggestions; set it only after the user agrees.
// Verified live 2026-12-08 on Service Studio 11.55.100.65504 (preview only); the happy-path rules, guards, main path, Switch order, spacing, light mode and labels verified 2026-12-18 on 11.55.101.65529; the region layout verified 2026-12-18 on 11.55.101.65529 (186 and 117 nodes: no overlap, upward line, crossing or line through a node).
// Output lines (preview): "ACTION|path|settings", "M|before|overlaps|upward|crossings|lines-through-nodes", "M|after|…", "C|moved|total" (nodes whose position changes), "S|colW|rowH|source" (spacing), "W|width-before|height-before|width-after|height-after" (the area the flow's nodes span), then "N|id|type|label|x0|y0|x1|y1" per node, "E|from|to|kind" per connector (kind T/F = If True/False, C = For Each body, S/O = Switch condition/Otherwise), "D|if-id|which branch goes down|why" per If, "R|id|why" per moved node and "L|if-id|suggested label" per unlabeled If. Crossings count straight lines between node positions, an approximation of what Studio draws.

using OutSystems.Model;
using OutSystems.Model.Enumerations;
using OutSystems.Model.Expressions;
using OutSystems.Model.Factory;
using OutSystems.Model.Types;

eSpace => {
    // ---- settings ----
    var actionPath = "Home/OnReady";   // "Screen/Action", "Block/Action", or the name of a server or client action
    bool apply = false;                // false: preview only (throws PROBE); true: move the nodes (then omlMerge)
    bool trueDown = true;              // If with no reason to prefer a branch: true = True down, False right
    bool light = false;                // true: keep the developer's layout; move only nodes that overlap or sit above the node before them
    bool keepSpacing = true;           // true: use the flow's own column width and row height
    bool setIfLabels = false;          // true: give each unlabeled If the suggested label (ask the user first)
    int colW = 1828, rowH = 1371;      // defaults, used when keepSpacing finds nothing to measure

    OutSystems.Model.Logic.IAction Find(string path) {
        var parts = path.Split('/');
        if (parts.Length == 1) {
            var sa = eSpace.ServerActions.FirstOrDefault(a => a.Name == path);
            if (sa != null) return sa;
            var ca = eSpace.ClientActions.FirstOrDefault(a => a.Name == path);
            if (ca != null) return ca;
        } else {
            foreach (var f in eSpace.MobileFlows) foreach (var fn in f.Nodes) {
                IEnumerable<OutSystems.Model.Logic.IAction> owned = null;
                if (fn is OutSystems.Model.UI.Mobile.IMobileScreen s && s.Name == parts[0])
                    owned = s.ScreenActions.OfType<OutSystems.Model.Logic.IAction>().Concat(s.DataActions.OfType<OutSystems.Model.Logic.IAction>());
                else if (fn is OutSystems.Model.UI.Mobile.IMobileBlock b && b.Name == parts[0])
                    owned = b.ScreenActions.OfType<OutSystems.Model.Logic.IAction>().Concat(b.DataActions.OfType<OutSystems.Model.Logic.IAction>());
                var hit = owned?.FirstOrDefault(a => a.Name == parts[1]);
                if (hit != null) return hit;
            }
        }
        throw new Exception("ACTION NOT FOUND: " + path);
    }

    var act = Find(actionPath);
    var nodes = act.Nodes.ToList();
    var id = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    for (int i = 0; i < nodes.Count; i++) id[nodes[i]] = i;
    var bx = nodes.ToDictionary(n => n, n => n.HorizontalPosition);
    var by = nodes.ToDictionary(n => n, n => n.VerticalPosition);
    var why = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, string>();   // reason per node (S8)

    // Raw successors, for reachability only.
    IEnumerable<OutSystems.Model.Logic.Nodes.IActionNode> Next(OutSystems.Model.Logic.Nodes.IActionNode n) {
        if (n is OutSystems.Model.Logic.Nodes.IIfNode i) return new[] { i.TrueTarget, i.FalseTarget }.Where(t => t != null);
        if (n is OutSystems.Model.Logic.Nodes.IForEachNode f) return new[] { f.CycleTarget, f.Target }.Where(t => t != null);
        if (n is OutSystems.Model.Logic.Nodes.ISwitchNode s) return s.Conditions.Select(c => c.Target).Concat(new[] { s.OtherwiseTarget }).Where(t => t != null);
        return n.Connectors.Where(c => c.Target != null).Select(c => c.Target);
    }
    bool Reaches(OutSystems.Model.Logic.Nodes.IActionNode from, OutSystems.Model.Logic.Nodes.IActionNode to, OutSystems.Model.Logic.Nodes.IActionNode avoid) {
        var seen = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode> { avoid };
        var todo = new List<OutSystems.Model.Logic.Nodes.IActionNode> { from };
        while (todo.Count > 0) {
            var x = todo[todo.Count - 1]; todo.RemoveAt(todo.Count - 1);
            if (x == to) return true;
            if (!seen.Add(x)) continue;
            todo.AddRange(Next(x));
        }
        return false;
    }
    HashSet<OutSystems.Model.Logic.Nodes.IActionNode> Reach(OutSystems.Model.Logic.Nodes.IActionNode from, OutSystems.Model.Logic.Nodes.IActionNode avoid) {
        var seen = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();
        var todo = new List<OutSystems.Model.Logic.Nodes.IActionNode> { from };
        while (todo.Count > 0) {
            var x = todo[todo.Count - 1]; todo.RemoveAt(todo.Count - 1);
            if (x == avoid || !seen.Add(x)) continue;
            todo.AddRange(Next(x));
        }
        return seen;
    }
    string Short(OutSystems.Model.Logic.Nodes.IActionNode n) {
        var t = n.ToString().Replace("|", "/").Replace("\n", " ").Replace("\r", " ");
        var k = t.IndexOf(" (");
        if (k > 0 && t.IndexOf("Nodes.", k) > 0) t = t.Substring(0, k);   // drop the internal key "(Nodes.X:…)"
        return t.Length > 40 ? t.Substring(0, 40) : t;
    }

    // ---- S6: the flow's own spacing ----
    // Only a layout that already reads top to bottom is worth copying: one with overlapping nodes or a
    // line pointing up (other than a For Each loop-back) keeps the defaults.
    string spacing = "default";
    var flowNodes = nodes.Where(x => !(x is OutSystems.Model.Logic.Nodes.ICommentNode)).ToList();
    bool readable = !flowNodes.Any(a => flowNodes.Any(b => a != b && Near(bx[a], by[a], bx[b], by[b])))
        && !flowNodes.Any(n => Next(n).Any(t => !(t is OutSystems.Model.Logic.Nodes.IForEachNode) && by[t] < by[n] - 300));
    if (keepSpacing && !readable) spacing = "default: the current layout overlaps or points up, so it isn't measured";
    if (keepSpacing && readable) {
        var dys = new List<int>();
        var dxs = new List<int>();
        foreach (var n in nodes.Where(x => !(x is OutSystems.Model.Logic.Nodes.ICommentNode))) foreach (var t in Next(n)) {
            int dx = bx[t] - bx[n], dy = by[t] - by[n];
            if (dx > -300 && dx < 300 && dy > 0) dys.Add(dy);
            else if (dy > -300 && dy < 300 && dx > 0) dxs.Add(dx);
        }
        if (dys.Count >= 2) {
            int m = dys.OrderBy(v => v).ElementAt(dys.Count / 2);
            rowH = m < 1100 ? 1100 : m > 2600 ? 2600 : m;
            spacing = "measured";
        }
        if (dxs.Count >= 1) {
            int m = dxs.OrderBy(v => v).ElementAt(dxs.Count / 2);
            colW = m < 1700 ? 1700 : m > 3600 ? 3600 : m;
            spacing = "measured";
        }
    }

    // ---- S1: which branch of an If goes down ----
    // An If whose branch goes straight to the point where the other branch merges back is a "skip".
    // Its skip line runs straight down the main column only if the branch with nodes goes to the side;
    // otherwise the straight skip line would run through the other branch's nodes. So for a skip,
    // the branch with nodes takes the side column and the skip goes down, whichever of True/False it is.
    var skipCache = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();   // 0 none, 1 False skips, 2 True skips
    int Skip(OutSystems.Model.Logic.Nodes.IIfNode i) {
        if (!skipCache.ContainsKey(i)) {
            int v = 0;
            if (i.TrueTarget != null && i.FalseTarget != null && i.TrueTarget != i.FalseTarget) {
                if (Reaches(i.TrueTarget, i.FalseTarget, i)) v = 1;
                else if (Reaches(i.FalseTarget, i.TrueTarget, i)) v = 2;
            }
            skipCache[i] = v;
        }
        return skipCache[i];
    }
    // Otherwise, when one branch ends abnormally and the other doesn't, the abnormal branch takes the
    // side column and the other goes down, whether it is True or False. A branch's own nodes are the ones
    // reachable from its target but not from the other target(s). A branch ends abnormally only if every
    // way out of it does: each of its dead ends is a Raise Exception or is reached through an Error
    // message, and it never rejoins the rest of the flow. An abnormal ending found deeper, under a nested
    // If whose other side ends normally, doesn't count. Scores, strongest first: raises an exception (3),
    // shows an error message, itself or in the client action it calls (2), ends normally within three nodes while the other branch goes on longer
    // (1). Equal scores keep trueDown.
    // An error Message, or a call to an action of this module that can only end after showing one
    // (what an extracted "ShowError" action looks like). One level deep; a called server action can't show a Message.
    bool ShowsError(OutSystems.Model.Logic.Nodes.IActionNode n) {
        if (n is OutSystems.Model.Logic.Nodes.IMessageNode m) return m.Type == MessageType.Error;
        if (!(n is OutSystems.Model.Logic.Nodes.IExecuteClientActionNode call && call.Action is OutSystems.Model.Logic.IAction called)) return false;
        var seen = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();
        var todo = called.Nodes.Where(x => x is OutSystems.Model.Logic.Nodes.IStartNode).ToList();
        bool shows = false;
        while (todo.Count > 0) {
            var x = todo[todo.Count - 1]; todo.RemoveAt(todo.Count - 1);
            if (!seen.Add(x)) continue;
            if (x is OutSystems.Model.Logic.Nodes.IMessageNode e && e.Type == MessageType.Error) { shows = true; continue; }
            if (!Next(x).Any() && !(x is OutSystems.Model.Logic.Nodes.IRaiseExceptionNode)) return false;   // a way out without an error
            todo.AddRange(Next(x));
        }
        return shows;
    }
    (bool normal, bool raises, bool errorMsg) Outcome(HashSet<OutSystems.Model.Logic.Nodes.IActionNode> own, OutSystems.Model.Logic.Nodes.IActionNode from) {
        bool rejoins = own.Any(n => Next(n).Any(s => s != from && !own.Contains(s)));
        var errs = own.Where(ShowsError).ToList();
        var ends = own.Where(n => !Next(n).Any() && !(n is OutSystems.Model.Logic.Nodes.IRaiseExceptionNode)).ToList();
        bool normalEnd = ends.Any(e => !errs.Any(m => m == e || Reaches(m, e, from)));
        return (rejoins || normalEnd, own.Any(n => n is OutSystems.Model.Logic.Nodes.IRaiseExceptionNode), errs.Count > 0);
    }
    bool EndsOnItsOwn(HashSet<OutSystems.Model.Logic.Nodes.IActionNode> own, OutSystems.Model.Logic.Nodes.IActionNode from) =>
        !own.Any(n => Next(n).Any(s => s != from && !own.Contains(s)));
    (int score, string why) Abnormal(HashSet<OutSystems.Model.Logic.Nodes.IActionNode> own, HashSet<OutSystems.Model.Logic.Nodes.IActionNode> other, OutSystems.Model.Logic.Nodes.IActionNode from) {
        var o = Outcome(own, from);
        if (!o.normal && o.raises) return (3, "raises an exception");
        if (!o.normal && o.errorMsg) return (2, "shows an error message");
        if (o.normal && EndsOnItsOwn(own, from) && own.Count <= 3 && Outcome(other, from).normal && other.Count > own.Count) return (1, "ends early");
        return (0, "");
    }
    var sideCache = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, (bool tDown, string why)>();
    var guards = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();   // S2: nodes of short side branches, laid left to right
    (bool tDown, string why) Side(OutSystems.Model.Logic.Nodes.IIfNode i) {
        if (!sideCache.ContainsKey(i)) {
            int sk = Skip(i);
            (bool, string) v;
            if (sk == 2) v = (true, "True skips to the merge point");
            else if (sk == 1) v = (false, "False skips to the merge point");
            else if (i.TrueTarget == null || i.FalseTarget == null || i.TrueTarget == i.FalseTarget) v = (trueDown, "default");
            else {
                var rt = Reach(i.TrueTarget, i);
                var rf = Reach(i.FalseTarget, i);
                var ownT = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>(rt.Where(n => !rf.Contains(n)));
                var ownF = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>(rf.Where(n => !rt.Contains(n)));
                var at = Abnormal(ownT, ownF, i);
                var af = Abnormal(ownF, ownT, i);
                if (at.score > af.score) v = (false, "True " + at.why);
                else if (af.score > at.score) v = (true, "False " + af.why);
                else v = (trueDown, at.score == 0 ? "default: neither branch ends abnormally" : "default: both branches score the same (" + at.why + ")");
                // S2: a side branch of up to three nodes that ends on its own, with no branching of its own.
                var side = v.Item1 ? ownF : ownT;
                if (side.Count <= 3 && EndsOnItsOwn(side, i) && side.All(n => Next(n).Count() <= 1)) foreach (var n in side) guards.Add(n);
            }
            sideCache[i] = v;
        }
        return sideCache[i];
    }
    foreach (var i in nodes.OfType<OutSystems.Model.Logic.Nodes.IIfNode>()) Side(i);   // fills guards before placement

    // ---- S5: Switch conditions in their order, abnormal ones at the right end ----
    var switchOrder = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, List<OutSystems.Model.Logic.Nodes.IActionNode>>();
    foreach (var s in nodes.OfType<OutSystems.Model.Logic.Nodes.ISwitchNode>()) {
        var targets = s.Conditions.Where(c => c.Target != null).Select(c => c.Target).Distinct().ToList();
        var all = targets.Concat(new[] { s.OtherwiseTarget }).Where(t => t != null).ToList();
        var reach = all.Distinct().ToDictionary(t => t, t => Reach(t, s));
        var abnormal = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();
        foreach (var t in targets) {
            var own = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>(reach[t].Where(n => reach.Where(kv => kv.Key != t).All(kv => !kv.Value.Contains(n))));
            if (!Outcome(own, s).normal) abnormal.Add(t);
        }
        switchOrder[s] = targets.Where(t => !abnormal.Contains(t)).Concat(targets.Where(t => abnormal.Contains(t))).ToList();
        foreach (var t in abnormal) why[t] = "Switch condition whose branch ends abnormally: moved to the right end";
    }

    // Outgoing edges with their placement offset (target, column offset, row offset) and kind.
    List<(OutSystems.Model.Logic.Nodes.IActionNode t, int dc, int dr, string k)> Succ(OutSystems.Model.Logic.Nodes.IActionNode n) {
        var r = new List<(OutSystems.Model.Logic.Nodes.IActionNode, int, int, string)>();
        if (n is OutSystems.Model.Logic.Nodes.IIfNode i) {
            bool tDown = Side(i).tDown;
            // The side branch starts on the If's row, so its line is horizontal, as in OutSystems' own templates.
            if (i.TrueTarget != null) r.Add((i.TrueTarget, tDown ? 0 : 1, tDown ? 1 : 0, "T"));
            if (i.FalseTarget != null) r.Add((i.FalseTarget, tDown ? 1 : 0, tDown ? 0 : 1, "F"));
        } else if (n is OutSystems.Model.Logic.Nodes.ISwitchNode s) {
            int k = 1;
            foreach (var t in switchOrder[s]) r.Add((t, k++, 1, "S"));
            if (s.OtherwiseTarget != null) r.Add((s.OtherwiseTarget, 0, 1, "O"));
        } else if (n is OutSystems.Model.Logic.Nodes.IForEachNode f) {
            if (f.CycleTarget != null) r.Add((f.CycleTarget, 1, 0, "C"));
            if (f.Target != null) r.Add((f.Target, 0, 1, ""));
        } else {
            bool across = guards.Contains(n);   // S2: a guard continues to the right on its row
            foreach (var c in n.Connectors) if (c.Target != null) r.Add((c.Target, across ? 1 : 0, across ? 0 : 1, ""));
        }
        return r;
    }

    // ---- placement: structured layout, packed by contour ----
    // Graph-drawing view (Sugiyama et al. 1981): step 1 removes the loops' back edges (DFS). Instead of
    // placing node by node and shifting right on a collision (which left long, shallow lines running
    // through other nodes), the flow is split into single-entry single-exit regions: the two sides of an If
    // up to its merge point (its immediate post-dominator), the conditions of a Switch, the body of a For
    // Each. Each region is laid out on its own, then placed next to the others as close as its contour
    // (the cells it uses, row by row) allows, as in Reingold-Tilford tree drawing, so the flow stays
    // compact. A candidate offset is accepted only when no straight line between the nodes in play runs
    // through another node; the lines can't be routed, so they need a clear corridor.
    var back = new HashSet<(OutSystems.Model.Logic.Nodes.IActionNode, OutSystems.Model.Logic.Nodes.IActionNode)>();
    var post = new List<OutSystems.Model.Logic.Nodes.IActionNode>();
    var dfsState = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    void Dfs(OutSystems.Model.Logic.Nodes.IActionNode n) {
        dfsState[n] = 1;
        foreach (var t in Next(n).ToList()) {
            if (!dfsState.ContainsKey(t)) Dfs(t);
            else if (dfsState[t] == 1) back.Add((n, t));
        }
        dfsState[n] = 2;
        post.Add(n);
    }
    var start = nodes.OfType<OutSystems.Model.Logic.Nodes.IStartNode>().Single();
    var handlers = nodes.OfType<OutSystems.Model.Logic.Nodes.IExceptionHandlerNode>().ToList();
    Dfs(start);
    foreach (var h in handlers) if (!dfsState.ContainsKey(h)) Dfs(h);
    var topo = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    for (int i = 0; i < post.Count; i++) topo[post[post.Count - 1 - i]] = i;
    IEnumerable<OutSystems.Model.Logic.Nodes.IActionNode> Fwd(OutSystems.Model.Logic.Nodes.IActionNode n) => Next(n).Where(t => !back.Contains((n, t)));
    var reachCache = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, HashSet<OutSystems.Model.Logic.Nodes.IActionNode>>();
    HashSet<OutSystems.Model.Logic.Nodes.IActionNode> FReach(OutSystems.Model.Logic.Nodes.IActionNode from) {
        if (reachCache.ContainsKey(from)) return reachCache[from];
        var seen = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();
        var todo = new List<OutSystems.Model.Logic.Nodes.IActionNode> { from };
        while (todo.Count > 0) {
            var x = todo[todo.Count - 1]; todo.RemoveAt(todo.Count - 1);
            if (!seen.Add(x)) continue;
            todo.AddRange(Fwd(x));
        }
        reachCache[from] = seen;
        return seen;
    }
    // The merge point of a set of branch heads: the first node, in flow order, that every branch which
    // meets another one reaches. Branches that end on their own (an End, a Raise Exception) don't count.
    OutSystems.Model.Logic.Nodes.IActionNode MergeOf(List<OutSystems.Model.Logic.Nodes.IActionNode> heads) {
        var hs = heads.Where(h => h != null).Distinct().ToList();
        var sets = hs.Select(h => FReach(h)).ToList();
        var live = Enumerable.Range(0, hs.Count).Where(a => Enumerable.Range(0, hs.Count).Any(b => b != a && sets[a].Overlaps(sets[b]))).ToList();
        if (live.Count < 2) return null;
        var common = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>(sets[live[0]]);
        foreach (var k in live.Skip(1)) common.IntersectWith(sets[k]);
        if (common.Count == 0) common = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>(live.SelectMany(k => sets[k]).Where(n => live.Count(k => sets[k].Contains(n)) >= 2));
        return common.Count == 0 ? null : common.OrderBy(n => topo.ContainsKey(n) ? topo[n] : int.MaxValue).First();
    }
    // Does the straight line a-b run through the box of a node centred at c (about 1500 x 560)?
    bool SegHits(double ax0, double ay0, double bx0, double by0, double cx0, double cy0) {
        double x0 = cx0 - 750, x1 = cx0 + 750, y0 = cy0 - 280, y1 = cy0 + 280, t0 = 0, t1 = 1, dx = bx0 - ax0, dy = by0 - ay0;
        foreach (var (p, q) in new[] { (-dx, ax0 - x0), (dx, x1 - ax0), (-dy, ay0 - y0), (dy, y1 - ay0) }) {
            if (p == 0) { if (q < 0) return false; continue; }
            double r = q / p;
            if (p < 0) { if (r > t1) return false; if (r > t0) t0 = r; }
            else { if (r < t0) return false; if (r < t1) t1 = r; }
        }
        return t0 < t1;
    }
    // Lines between the given nodes that run through another of them, in grid cells.
    int Through(List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> pts) {
        var pos = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, (double x, double y)>();
        foreach (var p in pts) pos[p.n] = (p.c * (double)colW, p.r * (double)rowH);
        int count = 0;
        foreach (var p in pts) foreach (var t in Next(p.n)) {
            if (!pos.ContainsKey(t) || t == p.n) continue;
            var a = pos[p.n]; var b = pos[t];
            foreach (var q in pts) {
                if (q.n == p.n || q.n == t) continue;
                var c = pos[q.n];
                if (SegHits(a.x, a.y, b.x, b.y, c.x, c.y)) count++;
            }
        }
        return count;
    }
    var placed = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();
    var exits = new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>();   // exits of the loops being laid out: a body stops there
    // Where to put a region S (cells relative to its entry) next to what is already placed (P): the smallest
    // column offset at which its cells are free and no line in the rows it spans runs through a node, trying a
    // few offsets to the right of the first free one. A branch that ends at a merge point may also have its last
    // node moved down to the row just above that point, so the line back to the main column is short instead of
    // cutting across the other branch (only a node that leads nowhere else in the branch, and never the branch's
    // first node, which stays on its If's row). Compactness first: with no clear offset, the fewest lines through nodes
    // wins, the leftmost on a tie. Returns S's cells in P's coordinates.
    List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> Fit(List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> P, List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> S, int sRow, OutSystems.Model.Logic.Nodes.IActionNode merge, int mergeRow, int from) {
        var occ = new HashSet<(int, int)>(P.Select(p => (p.c, p.r)));
        int lo = sRow - 1, hi = mergeRow >= 0 ? mergeRow : sRow + S.Max(s => s.r) + 1;
        var band = P.Where(p => p.r >= lo && p.r <= hi).ToList();
        var variants = new List<List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>> { S };
        if (merge != null && mergeRow >= 0) {
            int last = mergeRow - 1 - sRow;
            var tails = S.Where(s => s.n != S[0].n && Next(s.n).Contains(merge) && !Next(s.n).Any(t => S.Any(o => o.n == t)) && s.r < last && !S.Any(o => o.c == s.c && o.r > s.r)).Select(s => s.n).ToList();
            if (tails.Count > 0) variants.Add(S.Select(s => tails.Contains(s.n) ? (n: s.n, c: s.c, r: last) : s).ToList());
        }
        int cmin = from;
        while (S.Any(s => occ.Contains((s.c + cmin, s.r + sRow)))) cmin++;
        int best = cmin, bestCount = int.MaxValue;
        var bestV = S;
        for (int c = cmin; c <= cmin + 4 && bestCount > 0; c++)
            foreach (var v in variants) {
                if (v.Any(s => occ.Contains((s.c + c, s.r + sRow)))) continue;
                var pts = band.Concat(v.Select(s => (s.n, s.c + c, s.r + sRow))).ToList();
                if (merge != null && mergeRow >= 0 && !pts.Any(p => p.n == merge)) pts.Add((merge, 0, mergeRow));
                int t = Through(pts);
                if (t < bestCount) { bestCount = t; best = c; bestV = v; }
            }
        return bestV.Select(s => (n: s.n, c: s.c + best, r: s.r + sRow)).ToList();
    }
    // A guard (S2) lies on its If's row, left to right.
    List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> RowOf(OutSystems.Model.Logic.Nodes.IActionNode first) {
        var R = new List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>();
        var cur = first;
        while (cur != null && !placed.Contains(cur) && guards.Contains(cur)) { placed.Add(cur); R.Add((cur, R.Count, 0)); why[cur] = "short branch that ends on its own: kept on its If's row"; cur = Fwd(cur).FirstOrDefault(); }
        return R;
    }
    // Lay out the chain that starts at first and runs until stop (a merge point further out) or its end.
    // Cells are relative: first sits at column 0, row 0. Column 0 is the chain's own main path.
    List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)> Chain(OutSystems.Model.Logic.Nodes.IActionNode first, OutSystems.Model.Logic.Nodes.IActionNode stop) {
        var P = new List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>();
        int rw = 0;
        var cur = first;
        while (cur != null && cur != stop && !placed.Contains(cur) && !exits.Contains(cur)) {
            placed.Add(cur);
            P.Add((cur, 0, rw));
            if (cur is OutSystems.Model.Logic.Nodes.IIfNode i) {
                bool tDown = Side(i).tDown;
                var down = tDown ? i.TrueTarget : i.FalseTarget;
                var side = tDown ? i.FalseTarget : i.TrueTarget;
                if (down == null || side == null || down == side) { cur = down ?? side; rw++; continue; }
                var merge = MergeOf(new List<OutSystems.Model.Logic.Nodes.IActionNode> { down, side });
                var inner = merge ?? stop;
                var D = down == merge ? new List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>() : Chain(down, inner);
                var S = side == merge ? new List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>() : guards.Contains(side) ? RowOf(side) : Chain(side, inner);
                foreach (var d in D) P.Add((d.n, d.c, d.r + rw + 1));
                int bottom = Math.Max(D.Count == 0 ? rw : rw + 1 + D.Max(d => d.r), S.Count == 0 ? rw : rw + S.Max(s => s.r));
                if (S.Count > 0) {
                    foreach (var s in Fit(P, S, rw, merge, merge != null ? bottom + 1 : -1, 1)) { P.Add(s); if (!why.ContainsKey(s.n)) why[s.n] = "side branch of " + Short(i) + ": " + Side(i).why; }
                }
                rw = bottom + 1;
                cur = merge;
                if (merge != null && !why.ContainsKey(merge)) why[merge] = "merge point: below the branches that meet there";
                continue;
            }
            if (cur is OutSystems.Model.Logic.Nodes.IForEachNode f) {
                int bottom = rw;
                if (f.CycleTarget != null && !placed.Contains(f.CycleTarget)) {
                    bool mark = f.Target != null && exits.Add(f.Target);
                    var B = Chain(f.CycleTarget, cur);
                    if (mark) exits.Remove(f.Target);
                    if (B.Count > 0) {
                        foreach (var b in Fit(P, B, rw, null, -1, 1)) { P.Add(b); if (!why.ContainsKey(b.n)) why[b.n] = "For Each body: to the right of its loop"; }
                        bottom = rw + B.Max(b => b.r);
                    }
                }
                rw = bottom + 1;
                cur = f.Target;
                if (cur != null && !why.ContainsKey(cur)) why[cur] = "after the loop: below the whole loop body";
                continue;
            }
            if (cur is OutSystems.Model.Logic.Nodes.ISwitchNode sw) {
                var heads = switchOrder[sw].Where(h => h != null).Distinct().ToList();
                var other = sw.OtherwiseTarget;
                var merge = MergeOf(heads.Concat(new[] { other }).Where(h => h != null).ToList());
                var inner = merge ?? stop;
                var O = (other == null || other == merge) ? new List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>() : Chain(other, inner);
                foreach (var o in O) P.Add((o.n, o.c, o.r + rw + 1));
                var shapes = new List<List<(OutSystems.Model.Logic.Nodes.IActionNode n, int c, int r)>>();
                foreach (var h in heads) if (h != merge && !placed.Contains(h)) shapes.Add(Chain(h, inner));
                int bottom = O.Count == 0 ? rw : rw + 1 + O.Max(o => o.r);
                foreach (var S in shapes) if (S.Count > 0) bottom = Math.Max(bottom, rw + 1 + S.Max(s => s.r));
                int nextCol = 1;   // conditions keep their order left to right: each starts right of the one before
                foreach (var S in shapes) {
                    if (S.Count == 0) continue;
                    var fitted = Fit(P, S, rw + 1, merge, merge != null ? bottom + 1 : -1, nextCol);
                    nextCol = fitted[0].c + 1;
                    foreach (var s in fitted) { P.Add(s); if (!why.ContainsKey(s.n)) why[s.n] = "Switch condition: to the right, in condition order"; }
                }
                rw = bottom + 1;
                cur = merge;
                continue;
            }
            rw++;
            cur = Fwd(cur).FirstOrDefault();
        }
        return P;
    }
    var col = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    var row = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    var main = Chain(start, null);
    foreach (var p in main) { col[p.n] = p.c; row[p.n] = p.r; if (p.c == 0 && !why.ContainsKey(p.n)) why[p.n] = "main path"; }
    // S4: when the main path ends in an End, that End sits on the lowest row of this flow.
    var lastMain = main.Where(p => p.c == 0).OrderBy(p => p.r).LastOrDefault();
    if (lastMain.n is OutSystems.Model.Logic.Nodes.IEndNode && row.Values.Max() > lastMain.r) { row[lastMain.n] = row.Values.Max(); why[lastMain.n] = "main End: on the lowest row"; }
    // Parts the regions don't cover (a line into the middle of another branch, say) are left over:
    // each leftover chain goes below its lowest placed predecessor, as far left as it fits.
    foreach (var n in post.AsEnumerable().Reverse().ToList()) {
        if (placed.Contains(n) || handlers.Contains(n)) continue;
        var pr = col.Keys.Where(m => Fwd(m).Contains(n)).OrderBy(m => row[m]).LastOrDefault();
        if (pr == null) continue;
        var F = Chain(n, null).Select(q => (n: q.n, c: q.c + col[pr], r: q.r)).ToList();
        var all = col.Keys.Select(k => (k, col[k], row[k])).ToList();
        foreach (var q in Fit(all, F, row[pr] + 1, null, -1, 0)) { col[q.n] = q.c; row[q.n] = q.r; why[q.n] = "outside the If/Switch/loop structure: below the node before it"; }
    }
    // Exception-handler paths: their own columns to the right of the main flow, from the top, one empty column
    // clear of the rows they span (so beside the narrow top of a flow rather than past its widest part).
    foreach (var h in handlers) {
        if (placed.Contains(h)) continue;
        var H = Chain(h, null);
        int hRows = H.Max(q => q.r) + 1;
        int c0 = col.Where(kv => row[kv.Key] <= hRows).Select(kv => kv.Value).DefaultIfEmpty(-2).Max() + 2;
        foreach (var p in H) { col[p.n] = p.c + c0; row[p.n] = p.r; why[p.n] = "exception handler path: its own columns to the right"; }
    }
    // Nodes nothing reaches (left unwired) are parked in a column of their own.
    int parkCol = col.Values.Max() + 2, parkRow = 0;
    foreach (var n in nodes)
        if (!col.ContainsKey(n) && !(n is OutSystems.Model.Logic.Nodes.ICommentNode)) {
            col[n] = parkCol; row[n] = parkRow++;
            why[n] = "not reachable from Start: parked in a column of its own";
        }
    // Light mode works through the nodes in flow order.
    var order = nodes.Where(n => col.ContainsKey(n)).OrderBy(n => topo.ContainsKey(n) ? topo[n] : int.MaxValue).ToList();

    // Start keeps its position; everything else hangs off it.
    var ax = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    var ay = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int>();
    foreach (var n in col.Keys) { ax[n] = bx[start] + (col[n] - col[start]) * colW; ay[n] = by[start] + (row[n] - row[start]) * rowH; }

    bool Near(int x1, int y1, int x2, int y2) { int dx = x1 - x2, dy = y1 - y2; return dx > -914 && dx < 914 && dy > -685 && dy < 685; }

    // ---- S7: light mode keeps the developer's layout and fixes only what overlaps or points up ----
    if (light) {
        why.Clear();
        foreach (var n in nodes) { ax[n] = bx[n]; ay[n] = by[n]; }
        var predsAll = nodes.ToDictionary(n => n, n => new List<(OutSystems.Model.Logic.Nodes.IActionNode p, int dr)>());
        foreach (var n in nodes) foreach (var e in Succ(n)) if (!back.Contains((n, e.t))) predsAll[e.t].Add((n, e.dr));
        var done = new List<OutSystems.Model.Logic.Nodes.IActionNode>();
        foreach (var n in order) {
            // Only what the checks count as wrong is fixed: a line pointing up, or two nodes too close.
            // The developer's own directions (a chain drawn left to right, say) stay as they are.
            foreach (var p in predsAll[n].Where(q => done.Contains(q.p))) {
                if (ay[n] < ay[p.p] - 300) { ay[n] = p.dr == 1 ? ay[p.p] + rowH : ay[p.p]; why[n] = "was above the node before it: moved down"; }
            }
            while (done.Any(m => Near(ax[m], ay[m], ax[n], ay[n]))) { ay[n] += rowH; why[n] = "overlapped another node: moved down"; }
            done.Add(n);
        }
    }

    // A comment connected to a node goes one column left of that node, on its row, so its line is
    // short and horizontal (the main column has nothing to its left). When that spot is taken, or its line
    // would run through a node, it tries the right of the node, then half a row above on either side. Any
    // other comment keeps its offset from the nearest node. Either way it then steps outwards until it is clear.
    // In light mode a comment stays where it is unless it overlaps a node.
    foreach (var cm in nodes.Where(n => n is OutSystems.Model.Logic.Nodes.ICommentNode)) {
        var linked = cm.Connectors.Where(c => c.Target != null && col.ContainsKey(c.Target)).Select(c => c.Target).FirstOrDefault();
        var anchor = linked ?? col.Keys.Where(n => !(n is OutSystems.Model.Logic.Nodes.ICommentNode))
            .OrderBy(n => (long)(bx[n] - bx[cm]) * (bx[n] - bx[cm]) + (long)(by[n] - by[cm]) * (by[n] - by[cm])).FirstOrDefault();
        int cx, cy, step;
        if (light) { cx = bx[cm]; cy = by[cm]; step = colW / 2; }
        else if (linked != null) {
            cx = ax[linked] - colW; cy = ay[linked]; step = -colW / 2; why[cm] = "comment: one column left of the node it is linked to";
            foreach (var (ox, oy, w) in new[] { (-colW, 0, "left of"), (colW, 0, "right of"), (-colW, -rowH / 2, "above, left of"), (colW, -rowH / 2, "above, right of") }) {
                int tx = ax[linked] + ox, ty = ay[linked] + oy;
                if (ax.Keys.Any(n => n != cm && Near(ax[n], ay[n], tx, ty))) continue;
                if (ax.Keys.Any(n => n != cm && n != linked && !(n is OutSystems.Model.Logic.Nodes.ICommentNode) && SegHits(tx, ty, ax[linked], ay[linked], ax[n], ay[n]))) continue;
                if (ax.Keys.Any(n => !(n is OutSystems.Model.Logic.Nodes.ICommentNode) && Next(n).Any(t => ax.ContainsKey(t) && SegHits(ax[n], ay[n], ax[t], ay[t], tx, ty)))) continue;
                cx = tx; cy = ty; why[cm] = "comment: " + w + " the node it is linked to";
                break;
            }
        }
        else if (anchor != null) { cx = ax[anchor] + (bx[cm] - bx[anchor]); cy = ay[anchor] + (by[cm] - by[anchor]); step = colW / 2; why[cm] = "comment: keeps its offset from the nearest node"; }
        else { cx = bx[cm]; cy = by[cm]; step = colW / 2; }
        bool moved = false;
        while (ax.Keys.Any(n => n != cm && Near(ax[n], ay[n], cx, cy))) { cx += step; moved = true; }
        if (light && moved) why[cm] = "comment overlapped a node: moved sideways";
        ax[cm] = cx; ay[cm] = cy;
    }
    // Keep every node on the positive side of the canvas: if something landed left of x = 300 or
    // above y = 300 (a comment left of the main column, usually), move the whole flow, Start included.
    // Light mode keeps the developer's coordinates, so it doesn't shift.
    int shiftX = light ? 0 : 300 - ax.Values.Min(), shiftY = light ? 0 : 300 - ay.Values.Min();
    foreach (var n in ax.Keys.ToList()) { if (shiftX > 0) ax[n] += shiftX; if (shiftY > 0) ay[n] += shiftY; }
    // A layout that wasn't readable gives no useful anchor: the host's auto-arrange may have put Start anywhere
    // in its column (y = 85300 for a 186-node flow, 2026-12-18), leaving the canvas above the flow empty.
    // Such a flow starts at the top instead.
    if (!light && !readable) { int top = 800 - ay.Values.Min(); foreach (var n in ax.Keys.ToList()) ay[n] += top; }

    // ---- S9: labels for unlabeled Ifs, made from the condition ----
    string Suggest(string cond) {
        var t = string.Join(" ", cond.Replace("\r", " ").Replace("\n", " ").Replace("\t", " ").Split(' ').Where(w => w.Length > 0));
        t = t.Replace("NullIdentifier()", "null").Replace("NullTextIdentifier()", "null").Replace(" <> ", " is not ").Replace(" = ", " is ");
        if (t.StartsWith("not ")) t = "Not " + t.Substring(4);
        if (t.Length > 36) t = t.Substring(0, 35) + "…";
        return t + "?";
    }
    var labels = nodes.OfType<OutSystems.Model.Logic.Nodes.IIfNode>()
        .Where(i => string.IsNullOrEmpty(i.Label) && i.Condition != null && !string.IsNullOrEmpty(i.Condition.Text))
        .ToDictionary(i => i, i => Suggest(i.Condition.Text));

    // ---- checks ----
    var edges = nodes.SelectMany(n => Succ(n).Select(e => (s: n, t: e.t, k: e.k))).ToList();
    bool Cross(int p1x, int p1y, int p2x, int p2y, int q1x, int q1y, int q2x, int q2y) {
        long d1 = (long)(q2x - q1x) * (p1y - q1y) - (long)(q2y - q1y) * (p1x - q1x);
        long d2 = (long)(q2x - q1x) * (p2y - q1y) - (long)(q2y - q1y) * (p2x - q1x);
        long d3 = (long)(p2x - p1x) * (q1y - p1y) - (long)(p2y - p1y) * (q1x - p1x);
        long d4 = (long)(p2x - p1x) * (q2y - p1y) - (long)(p2y - p1y) * (q2x - p1x);
        return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0));
    }
    string Metrics(string tag, Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int> X, Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int> Y) {
        int ov = 0, up = 0, cr = 0, thru = 0;
        for (int i = 0; i < nodes.Count; i++) for (int j = i + 1; j < nodes.Count; j++)
            if (Near(X[nodes[i]], Y[nodes[i]], X[nodes[j]], Y[nodes[j]])) ov++;
        foreach (var e in edges) if (!back.Contains((e.s, e.t)) && Y[e.t] < Y[e.s] - 300) up++;
        for (int i = 0; i < edges.Count; i++) for (int j = i + 1; j < edges.Count; j++) {
            var p = edges[i]; var q = edges[j];
            if (p.s == q.s || p.s == q.t || p.t == q.s || p.t == q.t) continue;
            if (Cross(X[p.s], Y[p.s], X[p.t], Y[p.t], X[q.s], Y[q.s], X[q.t], Y[q.t])) cr++;
        }
        // A line that runs through a node it doesn't connect (node box ~1500 x 560 around its position).
        foreach (var e in edges) foreach (var n in nodes) {
            if (n == e.s || n == e.t) continue;
            for (int k = 1; k < 20; k++) {
                long px = X[e.s] + (long)(X[e.t] - X[e.s]) * k / 20, py = Y[e.s] + (long)(Y[e.t] - Y[e.s]) * k / 20;
                if (px > X[n] - 750 && px < X[n] + 750 && py > Y[n] - 280 && py < Y[n] + 280) { thru++; break; }
            }
        }
        return "M|" + tag + "|" + ov + "|" + up + "|" + cr + "|" + thru;
    }
    // Width and height the flow covers (node centres, comments left out).
    string Size(Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int> X, Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int> Y) =>
        flowNodes.Count == 0 ? "0|0" : (flowNodes.Max(n => X[n]) - flowNodes.Min(n => X[n])) + "|" + (flowNodes.Max(n => Y[n]) - flowNodes.Min(n => Y[n]));
    var before = Metrics("before", bx, by);
    var after = Metrics("after", ax, ay);
    var am = after.Split('|');
    var movedNodes = nodes.Where(n => ax[n] != bx[n] || ay[n] != by[n]).ToList();

    // No top-level `return`: earlier releases appended eSpace.Save(...) after the last statement, so
    // returning early skipped the save and silently dropped the move (11.55.100.65504, verified
    // 2026-12-08). 11.55.101.65529 saves after the lambda instead (verified 2026-12-18).
    if (apply) {
        var bm = before.Split('|');
        if (am[2] != "0" || am[3] != "0") throw new Exception("TIDY refused (" + actionPath + "), nothing moved: " + after);
        // Crossings and lines through nodes are compared only with a layout that was readable to begin with
        // (no overlap, no upward line). Nodes stacked on one another have zero-length lines that cross nothing,
        // so a stacked flow would "gain" crossings from any layout (seen 2026-12-18: 186 nodes, 0 -> 4).
        bool readableBefore = bm[2] == "0" && bm[3] == "0";
        if (readableBefore && (int.Parse(am[4]) > int.Parse(bm[4]) || int.Parse(am[5]) > int.Parse(bm[5])))
            throw new Exception("TIDY refused (" + actionPath + "), more crossings or lines through nodes than before, nothing moved: " + before + " -> " + after);
        foreach (var n in nodes) { n.HorizontalPosition = ax[n]; n.VerticalPosition = ay[n]; }
        if (setIfLabels) foreach (var kv in labels) kv.Key.Label = kv.Value;
    } else {
        var lines = new List<string> {
            "ACTION|" + actionPath + "|trueDown=" + trueDown + " light=" + light + " keepSpacing=" + keepSpacing,
            before, after,
            "C|" + movedNodes.Count + "|" + nodes.Count,
            "S|" + colW + "|" + rowH + "|" + spacing,
            "W|" + Size(bx, by) + "|" + Size(ax, ay) };
        foreach (var n in nodes) lines.Add("N|" + id[n] + "|" + n.GetType().Name + "|" + Short(n) + "|" + bx[n] + "|" + by[n] + "|" + ax[n] + "|" + ay[n]);
        foreach (var e in edges) lines.Add("E|" + id[e.s] + "|" + id[e.t] + "|" + e.k);
        foreach (var i in nodes.OfType<OutSystems.Model.Logic.Nodes.IIfNode>()) lines.Add("D|" + id[i] + "|" + (Side(i).tDown ? "True down" : "False down") + "|" + Side(i).why);
        foreach (var n in movedNodes) lines.Add("R|" + id[n] + "|" + (why.ContainsKey(n) ? why[n] : "follows the nodes around it"));
        foreach (var kv in labels) lines.Add("L|" + id[kv.Key] + "|" + kv.Value);
        throw new Exception("PROBE:\n" + string.Join("\n", lines));
    }
}
