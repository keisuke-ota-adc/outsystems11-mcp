### 5.3 Tips and Best Practices

#### Model API naming vs. Public OutSystems Documentation naming

The Model API sometimes uses different naming conventions than the Public OutSystems Documentation:

* An OutSystems Module is referred to as an "eSpace" in the Model API and represented by `IESpace` objects (from the `OutSystems.Model` namespace).
* UI-related objects usually have "Mobile" in their interface names in the Model API, while in the Public OutSystems Documentation they are often referred to as "UI": e.g., screens are represented by `IMobileScreen` objects (from the `OutSystems.Model.UI.Mobile` namespace), UI widgets are represented by `IMobileWidget` objects (from the `OutSystems.Model.UI.Mobile.Widgets` namespace), UI flows are represented by `IMobileFlow` objects (from the `OutSystems.Model.UI.Mobile` namespace), etc.
* App Settings are referred to as "SiteProperties" in the Model API and represented by `ISiteProperty` objects (from the `OutSystems.Model.Data` namespace).

#### Service Studio property labels vs. model property names

Users name properties the way Service Studio's Properties pane shows them. The read tools (`getIntegrations`, `getSerializedObject*`, `getDataModel`, …) return the model's internal property names and enum values, never the display label. When a property the user names isn't in the output, don't report that it doesn't exist: find the property whose meaning fits, say which one you matched, and confirm with the user.

| Service Studio label | Where | Model property | Values (label → model) |
|---|---|---|---|
| API Consumer | Exposed REST API, Advanced | `IRestService.Interoperability` | ODC → `Yes`; External system or other → `No` |
| API Producer | Consumed REST API, Advanced | `IRestClient.Interoperability` | ODC → `Yes`; External system or other → `No` |
| "Changed by", "modified by", "last edited by", "who touched" (user wording) | Any screen, block, action, entity, … | `LastModifiedBy`, `LastModifiedDate` (also `CreatedBy`, `LastMergedBy`, `LastMergedDate`) | Short username (e.g. `pvo`) and a timezone-less date; `null` / `0001-01-01T00:00:00` when not recorded. Only `runQuery` returns them (SKILL.md § 2, "Who changed it") |

A property hidden in the Properties pane (e.g. API Consumer while the `ShowInteroperability` feature toggle is off) still shows up in the read output with its current value.

#### Per-style namespace map (Reactive / Mobile vs. Traditional Web)

The "Mobile" naming above applies to Reactive Web and Mobile modules. **Traditional Web modules use a parallel namespace tree under `OutSystems.Model.UI.Web`** with `Web`-prefixed interface names:

| Concept | Reactive / Mobile (`OutSystems.Model.UI.Mobile`) | Traditional Web (`OutSystems.Model.UI.Web`) |
|---|---|---|
| Flow collection on `IESpace` | `eSpace.MobileFlows` | `eSpace.WebFlows` |
| Flow interface | `IMobileFlow` | `IWebFlow` |
| Screen interface | `IMobileScreen` | `IWebScreen` |
| Block interface | `IMobileBlock` | `IWebBlock` |
| Theme (signature) | `IMobileThemeSignature` | `IWebThemeSignature` |
| Email template | `IMobileEmail` | `IWebEmail` (in `OutSystems.Model.UI.Web`; confirmed by `EmailScreen.Generated.cs:15` — `partial class EmailScreen : ... IWebEmail`) |
| External site | `OutSystems.Model.UI.Mobile.IExternalSite` | `OutSystems.Model.UI.Web.IExternalSite` — both interfaces are named `IExternalSite` so the FQN is mandatory whenever both namespaces are in scope (which the host's default imports guarantee — if both were imported in a single file, the unqualified reference is a CS0104 ambiguity error). The Mobile-bound `getExternalSiteNames` can miss a local Web external site for the same reason — when the unqualified `IExternalSite` reference resolves to the Mobile interface, the Web interface is unreachable; use `getExternalSiteNamesTraditional` for Traditional Web. |

`Signature` variants (e.g. `IWebScreenSignature`) catch both local concrete classes (`WebScreen`) AND `Reference*` variants from other modules. Use the non-Signature interface (`IWebScreen`) when you want only local objects.

The MCP host adds `OutSystems.Model.UI`, `OutSystems.Model.UI.Web`, and `OutSystems.Model.UI.Mobile` for `applyModelApiCode` — so all of the interfaces in the table above work unqualified inside an `applyModelApiCode` lambda. See [`../SKILL.md`](../SKILL.md) § 4 for the full default-imports list.

For Traditional descent recipes (find by name, list, mutate, walk widgets, add a session variable) see [`traditional-patterns.md`](traditional-patterns.md). The module's style is exposed on `listOpenModules` → `moduleType` field (`listApps` on early contract 1 builds).

#### Duplicate Interface Names

Some interfaces have the same or similar names but belong to different namespaces and serve different purposes. The following cases are noteworthy:

* `ServiceStudio.Plugin.NRWidgets.IImage` vs. `OutSystems.Model.UI.IImage`: The former represents a UI widget for displaying images (which can be static, from the database, or from a URL), while the latter represents a static image object that was added to the application.
* `OutSystems.Model.Logic.Mobile.Nodes.ISendEmailNode` vs. `OutSystems.Model.Logic.Nodes.ISendEmailNode`: The latter represents a legacy Send Email node in logic flows used in traditional web applications, while the former represents the Send Email node used in mobile and reactive applications (it has an `Email` property pointing at the `IMobileEmail`). Prefer `OutSystems.Model.Logic.Mobile.Nodes.ISendEmailNode` in Reactive/Mobile modules — verified live 2026-09-30, see [`../examples/AddServerActionSendEmail.cs`](../examples/AddServerActionSendEmail.cs).
* `ServiceStudio.Plugin.NRWidgets.ISwitch` vs. `OutSystems.Model.Logic.Node.ISwitchNode`: The former represents a UI widget for toggling between two states, while the latter represents a control structure used in logic flows (i.e., actions).
* `OutSystems.Model.UI.Mobile.IComment` vs. `OutSystems.Model.Logic.Nodes.ICommentNode`: Both represent comment nodes, but they are used in different contexts. The former is used in UI flows, while the latter is used in logic flows (i.e., actions).
* `OutSystems.Model.UI.Mobile.IScreenAggregate` vs. `OutSystems.Model.Logic.Nodes.IAggregateNode`: Both represent aggregates, but they are used in different contexts. The former is used for screen aggregates, while the latter is used to represent an aggregate used in a logic flow (i.e., action).
* `OutSystems.Model.IFlowNode` vs. `OutSystems.Model.UI.IUIFlowNode`: The former represents a generic flow node that can be part of any flow (UI or logic), while the latter specifically represents a flow node within a UI flow.
* **Web vs. Mobile widgets** — `OutSystems.Model.UI.Web.Widgets.ITextWidget` vs. `OutSystems.Model.UI.Mobile.Widgets.ITextWidget` (and likewise `IContent`, `IIfWidget`, `IIfBranchWidget`, `IPlaceholderWidget`, `IPlaceholderContentWidget`): these widget names exist in **both** the Web and Mobile widget namespaces, and the host's default imports bring both into scope — so a bare `ITextWidget` is a `CS0104` ambiguity. Inside a Traditional body, fully-qualify the Web type in `CreateWidget<T>` (e.g. `CreateWidget<OutSystems.Model.UI.Web.Widgets.ITextWidget>()`) and do **not** add `using OutSystems.Model.UI.Mobile.Widgets;`. Relatedly, `CreateWidget<T>` constrains `T : OutSystems.Model.UI.Web.Widgets.IWebWidget`; passing a Reactive `ServiceStudio.Plugin.NRWidgets.*` widget fails `CS0311`. Full recipes: [`traditional-ui-creation.md`](traditional-ui-creation.md#widget-namespace-collisions).

When working with the Model API, always ensure you are using the correct interface from the appropriate namespace for your specific use case.

#### Manipulating Nodes in Logic Flows

In addition to making sure that the flow is logically correct, you should also ensure that the corresponding graph is displayed correctly in Studio when the user opens the action. Model API offers methods (`Above`, `Below`, `ToTheLeftOf`, and `ToTheRightOf`), available in the `OutSystems.Model` namespace, that allow you to specify the relative position of a new node with respect to an existing node. It also offers methods that allow you to simultaneously connect a node to an existing node and define its relative position to the existing node. These methods are: `ConnectedAbove`, `ConnectedBelow`, `ConnectedToTheLeftOf`, and `ConnectedToTheRightOf`, available in the `OutSystems.Model` namespace. You should prefer using these methods over manually setting the Target property of the node, since the latter only connects the node logically but does not take care of the visual representation. However, when connecting a new node to an existing node that does not have a `Target` property (e.g., `IIfNode`, `ISwitchNode`), you cannot use the `Connected*` methods and therefore still need to manually set the connection (e.g., for `IIfNode`, you need to set either the `TrueTarget` or `FalseTarget` property).

> **Layout is a completion gate, not optional polish.** Any action that gained new or spliced nodes must get a full visual layout pass before you merge — see SKILL.md § "Flow layout is a completion gate". What the gate requires, in order:
> 0. **New flow or existing flow?** The full pass in step 1 is for flows you created in this task. For an existing flow you edited, keep the developer's layout and insert locally instead — see "Inserting into an existing flow" below.
> 1. **Lay out the whole touched flow with the branch-aware pass** below, which walks from the action's Start node and assigns `HorizontalPosition` / `VerticalPosition` so that no two nodes share a cell and no forward edge points upward. Service Studio auto-arranges the changed flows before it saves (`Action Flow auto arrange completed` on stderr), but that only clears collisions: it moves a new node that overlaps or crowds another straight down, pushes the existing nodes below it down together, keeping their spacing, until the first is 1300 below the new node, and shifts a flow off the top or left canvas edge. The node it landed on and everything above it stay put, and the merge window lists the pushed nodes as changed (verified 2026-11-24: an Assign dropped on the first Assign of a four-node action went 1300 below it, and the next Assign and the End each moved down 1229, which put that Assign 1300 below the new node; in a Preparation the End moved 1000 for the same reason). It doesn't lay out branches. A fully stacked new four-node action came out as one column 1300 apart, not in flow order: `Assign 3196,800; End 3196,2100; Start 3196,3400; Assign 3196,4700`, with forward edges pointing up (verified 2026-11-23 on the oml-tool sidecar). Earlier releases saved before the arrange and kept none of it (verified 2026-09-30: three manually targeted nodes stayed stacked at one coordinate). `ArrangeAllNodes()` alone doesn't untangle spliced nodes either.
> 2. **Prefer the `Connected*` helpers** over manually setting `Target` — they set both the logical link and the visual position in one step. For nodes with no `Target` (e.g. `IIfNode`, `ISwitchNode`) wire `TrueTarget` / `FalseTarget` / `OtherwiseTarget` yourself, then position explicitly.
> 3. **Verify links before merging.** Read back `node.Connectors.Select(c => c.Target)` (or the relevant `*Target`) and confirm the endpoints are what you intended; report them through the throw-probe ([`lambda-contract.md`](lambda-contract.md) § "Sandbox") rather than deferring the check. (Earlier builds silently dropped `.Target` on a freshly created node; this did not reproduce on 2026-09-30 — manual `Target` / `TrueTarget` / `FalseTarget` / `CycleTarget` all created connectors — but checking costs nothing.)

##### Inserting into an existing flow

Developers lay out their own flows, often with conventions such as True branches going right.
Re-running the full layout pass on their action rearranges all of it. When you add nodes to an
existing flow, make room locally instead. Which recipe depends on what you insert.

**One node with a single outgoing connector (Assign, Run Server Action, …): use `Into`.**
`node.Into(connector)` rewires `source → node → old target`, puts the node in the old target's
slot, and moves the old target and the nodes after it down to make room. Verified 2026-12-08 on
Service Studio 11.55.100.65504: inserting into Start → A → B → End wired A → X → B and moved B and
End down about 1,800 units, 0 overlaps. That test used a straight flow. On a flow with side
branches, run the check below afterwards.

```csharp
var act = eSpace.ServerActions.Named("DoLogout");
var start = act.Nodes.OfType<OutSystems.Model.Logic.Nodes.IStartNode>().Single();
var log = act.CreateNode<OutSystems.Model.Logic.Nodes.IExecuteServerActionNode>("LogMessage")
    .Into(start.Connectors.First());             // between Start and its old target
log.Action = eSpace.References.SelectMany(r => r.ServerActions).First(a => a.Name == "LogMessage");
```

**Don't use `Into` for an If or a Switch.** On an If it wires the old target as the **False**
branch and leaves True empty (verified 2026-12-08). A second `Into` on the If's connector then
lands on the False branch too.

**Several nodes, or a node with branches: make room for every row they take.** Shift the nodes
at or below the insertion row by *k* rows, where *k* is the number of rows the inserted nodes
span, then give each new node explicit coordinates in the freed rows. Shifting by one row is not
enough: with an If and two branches, a one-row shift put the True branch exactly on top of the
node it merges back into (verified 2026-12-08). The *k*-row shift below gave 0 overlaps on the
same flow:

```csharp
var act = eSpace.ServerActions.Named("ValidateOrder");
var a = act.Nodes.OfType<OutSystems.Model.Logic.Nodes.IAssignNode>().Single(n => n.Label == "PrepareOrder"); // insert after this (an Assign has a Label, not a Name)
var b = a.Target;                                                                                           // ...and before this
// Row height = the flow's own spacing; fall back to the 1371 grid. Column width = the Connected* default.
int rowH = b.VerticalPosition - a.VerticalPosition; if (rowH < 0) rowH = -rowH; if (rowH < 600) rowH = 1371;
int colW = 1773;
int x0 = b.HorizontalPosition, y0 = b.VerticalPosition, k = 2;   // the If on one row, its branches on the next
// 1) Shift every node at or below the insertion row by k rows, in all columns, comments included.
foreach (var n in act.Nodes.Where(n => n.VerticalPosition >= y0)) n.VerticalPosition += k * rowH;
// 2) Put the new nodes in the freed rows, then wire them.
var iff = act.CreateNode<OutSystems.Model.Logic.Nodes.IIfNode>();
iff.HorizontalPosition = x0; iff.VerticalPosition = y0;
var valid = act.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>("MarkValid");
valid.HorizontalPosition = x0; valid.VerticalPosition = y0 + rowH;
var invalid = act.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>("MarkInvalid");
invalid.HorizontalPosition = x0 + colW; invalid.VerticalPosition = y0 + rowH;
a.Target = iff; iff.TrueTarget = valid; iff.FalseTarget = invalid; valid.Target = b; invalid.Target = b;
// Then set the If's condition and the assignments as usual.
```

**Check, after either recipe: no two nodes close together.** Compare distances, not equal
coordinates. A developer's layout isn't on a grid, and a node created with no position sits at
Start's default spot, 4 units from where the layout pass puts Start (verified 2026-12-08), so an
equal-coordinate check misses overlaps you can see. Half a grid cell (914 × 685) is the threshold
the layout pass uses:

```csharp
var all = act.Nodes.ToList();
var close = new List<string>();
for (int i = 0; i < all.Count; i++)
    for (int j = i + 1; j < all.Count; j++) {
        int dx = all[i].HorizontalPosition - all[j].HorizontalPosition, dy = all[i].VerticalPosition - all[j].VerticalPosition;
        if (dx > -914 && dx < 914 && dy > -685 && dy < 685) close.Add(all[i].GetType().Name + "~" + all[j].GetType().Name);
    }
if (close.Count > 0) throw new Exception("LAYOUT-CHECK failed: overlapping " + string.Join(",", close));
```

Inserting into a branch works the same way: use the branch node's position as `y0`, and restrict
the shift to nodes in that branch's column and the columns to its right if the other branches
should stay put. Don't require "no upward edge" on a flow you didn't draw, because existing
layouts can contain intentional quirks.

##### Walking a flow — typed, no reflection

Reflection is rejected by the MCP code sandbox, and none is needed:

- `node.Connectors` — outgoing `IActionConnector`s; each has a typed `Target` (`IActionNode`). `node.IncomingConnectors` for the reverse.
- Branch-specific targets live on the node type: `IIfNode.TrueTarget` / `FalseTarget`, `ISwitchNode.OtherwiseTarget` (+ `Conditions`), `IForEachNode.CycleTarget` (loop body) / `Target` (exit).
- Positions are `IFlowNode.HorizontalPosition` / `VerticalPosition` (settable `int`s).
- `node.GetType().Name` is allowed if you need to print a node's kind (the concrete RaiseException node reports `RaiseError`; SQL reports `AdvancedQuery`; exception handlers `ErrorHandler`; the End of a Traditional screen action `UpdateScreen`).

##### The validated layout pass

Full lambda: [`../examples/LayoutActionFlow.cs`](../examples/LayoutActionFlow.cs). It was verified live on 2026-10-17 on a flow with an If whose branches merge, a 3-way Switch, a For Each and an exception handler: 0 overlapping nodes, 0 upward edges, 0 line crossings. The earlier first-slot BFS gave 6 overlaps and 6 crossings on the same flow. It stacked all Switch branches and the loop body on one cell, and dragged the merge point into the False column. The pass follows these rules:

- Grid units are **1828 × 1371**, origin **(3200, 800)**.
- **Branch-aware successors.** The roles come from the node type, not the order of `Connectors`:
  - **If:** `TrueTarget` straight down, `FalseTarget` one column right.
  - **Switch:** condition *i* goes *i* columns right, in `Conditions` order; `OtherwiseTarget` goes straight down.
  - **For Each:** `CycleTarget` one column right **on the For Each's row**; `Target` (the exit) goes straight down.
- **Find the back edges first** (a DFS from Start: an edge to a node still on the stack is a loop-back) and ignore them for placement. The sandbox allows no recursion or `while` loop ([`../SKILL.md`](../SKILL.md) § 1.1), so the example keeps the DFS stack in a `List` and drives it, and the placement pass, with `foreach` over a list sized to the worst case. That way loops can't inflate depth. A naive "relax to max depth" over all edges pushed For Each flows about 100k units off the canvas (depth 81+ observed).
- **Place nodes in topological order over the forward edges.** row = max over predecessors, so a merge sits below its deepest branch. column = min over predecessors, so a merge returns to the main column.
- **Collision shift.** If the target cell is taken, move one column right until it's free, and let the node's successors follow it.
- **Exception-handler paths aren't reachable from Start.** Place each handler chain with the same rules, starting two columns right of everything placed so far.
- **Park the nodes the walk never reached** (comments, unwired nodes) one per row in a column right of everything placed. Don't leave them where they are: a node created with no position sits at Start's default spot ((3196, 800) on Service Studio 11.55.100.65504, verified 2026-12-08), so it stays stacked on Start. Don't default them to (0, 0) either. An unwired node is also a TrueChange error (`RequiredConnector_In` / `_Out`); parking only keeps it visible.
- **Final check before you merge, over every node of the action:** no two nodes closer than half a grid cell (914 × 685), and no forward edge points upward. The example throws `LAYOUT-CHECK failed` otherwise. An equal-coordinate check is not enough: once the pass moves Start to (3200, 800), a node left at (3196, 800) is 4 units away and passes it (verified 2026-12-08).
- The positions are a node layout only. Connectors have no waypoint or bend API, so in a very dense flow a crossing can still remain.

##### Tidying an existing flow on request (prototype)

When the user asks to tidy a named action ("tidy Home/OnReady", "clean up this flow"), use
[`../examples/TidyActionFlow.cs`](../examples/TidyActionFlow.cs). Don't run it unasked: it replaces
the developer's layout, unlike the local insert above. The Model API has no arrange call for action
flows (`ArrangeAllNodes()` belongs to `IUIFlow`, the screen flow), and connectors expose only
`Source` and `Target`, so the tidy moves nodes and can't route lines.

1. **Preview.** Set `actionPath` and run it with `apply = false`. It saves nothing and throws
   `PROBE:` with each node's position before and after, plus four counts per layout: overlapping
   nodes, upward forward edges, line crossings and lines running through a node. It also says why:
   which branch each If sends down and why (`D|`), why each moved node moved (`R|`), how many nodes
   move (`C|`), the spacing used (`S|`), the width and height the flow spans before and after (`W|`),
   and a label for each If that has none (`L|`).
2. **Show the user.** Save the text after `PROBE:` to a file and draw it with
   `python render_preview.py out.html probe.txt`, in the fork's `tidy-action-flow` skill. The page
   lists the reasons under the before/after drawings.
3. **Apply** only after the user agrees: same lambda with `apply = true`, then `omlMerge`. It refuses
   and moves nothing if the result has an overlap or an upward edge, or more crossings or lines
   through nodes than before.

Settings at the top of the lambda:

| Setting | Default | Effect |
| --- | --- | --- |
| `light` | `false` | `true` keeps the developer's layout and moves only the nodes that overlap another or sit above the node before them, straight down. Use it on a flow that is mostly fine; it can't untangle a flow drawn in one column (the lines keep running through the nodes in between) |
| `keepSpacing` | `true` | Measures the column width and row height from the flow's connected nodes (clamped to 1700–3600 and 1100–2600) and keeps them. Only a layout with no overlap and no upward line is measured; otherwise the defaults (1828 × 1371) apply |
| `setIfLabels` | `false` | `true` also sets each suggested If label when applying. Labels change what the developer reads, not just where it sits: ask the user first |
| `trueDown` | `true` | The direction for an If with no reason to prefer a branch |

How the layout pass places nodes: the flow is split into single-entry single-exit regions (the two
sides of an If up to the point where they merge, the conditions of a Switch, the body of a For Each),
as in structured graph drawing. Each region is laid out on its own and placed beside the others as far
left as its cells allow, row by row (a contour, as in Reingold–Tilford tree drawing), so the flow stays
compact. A region moves further right, or its last node down to the row above the merge point, only
when that keeps a straight line from running through a node; lines can't be routed, so they need a
clear corridor. Merge points and loop exits sit below everything their branches or body hold. Parts
that aren't single-entry single-exit (a line into the middle of another branch) go below their
lowest placed predecessor.

Rules on top of the layout pass:

- Start keeps its position, unless the layout overlaps or points up; then the flow starts at the top.
- **Which branch of an If goes down.** An If whose branch skips straight to where the other branch
  merges back sends the skip down and the branch with nodes to the side, so the skip line doesn't
  run through those nodes. Otherwise a branch that ends abnormally (every way out of it raises an
  exception or passes an Error message), or that ends normally within three nodes while the other
  branch goes on, takes the side and the other branch goes down, whether it is True or False, so the
  normal path reads top to bottom. A call to a client action of the module that can only end after an
  Error message (an extracted `ShowError`) counts as that message (verified 2026-12-23 on
  11.55.102.15). Otherwise `trueDown`. The side branch starts on the If's row, as
  in OutSystems' own templates.
- **Guards.** A side branch of up to three nodes that ends on its own without branching lies on its
  If's row, left to right, so a run of input checks doesn't push the main path aside.
- **Main path.** The main path (Start, then the branch that goes down at each If, For Each exit and
  Switch Otherwise) is one column and is placed first. When it ends in an End, that End sits on the
  lowest row, so "reach the bottom" reads as "succeeded".
- **Switch.** Conditions go one column each to the right in their order, except that conditions whose
  branch ends abnormally move to the right end; Otherwise goes down.
- A comment linked to a node sits one column left of it, or right of it, or half a row above, wherever
  neither it nor its line touches a node or another line; if anything would land left of x = 300, the
  whole flow moves right (not in light mode).
- Exception-handler paths take their own columns, one empty column clear of the rows they span, so
  they sit beside the narrow top of a flow rather than past its widest part.

Region layout, verified 2026-12-18 on Service Studio 11.55.101.65529 (overlaps / upward / crossings /
lines through nodes; width × height in Studio units):

| Flow | Before | After |
| --- | --- | --- |
| Test action, 186 nodes (35 Ifs, 3 loops, 3 Switches), stacked by the host's auto-arrange | 3630 / 82 / 0 / 9295 | 0 / 0 / 0 / 0, 20108 × 116535 |
| The same action tidied by the earlier node-by-node pass | 0 / 0 / 4 / 23, 16452 × 108309 | 0 / 0 / 0 / 0, 20108 × 116535 (22 % wider, 8 % taller) |
| Test action, 117 nodes | 0 / 67 / 0 / 1130 | 0 / 0 / 0 / 0, 7312 × 104196 |
| The template login action (35 nodes) | 0 / 0 / 0 / 0, 11658 × 27657 | 0 / 0 / 0 / 0, 8228 × 27435 |
| 12 screen actions of a sample app (3–13 nodes) | 10 unchanged; one 0 / 0 / 0 / 2, one 0 / 0 / 0 / 1 | All 0 / 0 / 0 / 0. Those two widen by one to three columns: a branch moves right so a diagonal line clears a node's corner, and a guard lies on its If's row |

Earlier rules, verified 2026-12-18 on Service Studio 11.55.101.65529, in a working copy (nothing merged):

| Flow | Result |
| --- | --- |
| Test action: two guards (Error message, early End), a Switch whose first condition raises, unlabeled Ifs, three Ends | Before 0 / 8 / 0 / 42, after 0 / 0 / 0 / 0. Guards on their If's row, the raising condition moved to the right end, main path in one column with its End lowest. Applied with `setIfLabels`: the positions survived the save unchanged and the Ifs got `GetUserId() is null?` and `Not False?` |
| The template login action (35 nodes, 5 Ifs) | Spacing measured as 2057 × 1829; 0 / 0 / 0 / 0 before and after. With `light = true`, 0 of 35 nodes move |
| A 5-node action laid out in reverse order by the host's auto-arrange | `light = true` moves 3 nodes straight down, keeps Start and the first Assign; 0 / 1 / 0 / 5 becomes 0 / 0 / 0 / 0 |

Verified 2026-12-08 on Service Studio 11.55.100.65504, preview only (nothing applied or merged):

| Action | Before (overlaps / upward / crossings / through) | After |
| --- | --- | --- |
| A screen's OnReady built through MCP, 13 nodes, 12 of them stacked on Start | 66 / 2 / 0 / 143 | 0 / 0 / 0 / 2 |
| An OutSystems template login action, 35 nodes, 5 Ifs, a handler, 2 comments | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |

The two remaining "through" lines are a diagonal merge line clipping the corner of the box the
check assumes (1500 × 560 units). The real node size isn't readable from the Model API, so treat
that count as approximate.

The relative helpers `Above`, `Below`, `ToTheLeftOf`, `ToTheRightOf` and `ConnectedAbove`, `ConnectedBelow`, `ConnectedToTheLeftOf`, `ConnectedToTheRightOf` all exist (verified 2026-10-17), although the generated `docs/` list only `ConnectedBelow`. `ConnectedBelow` defaults to a 1773-unit separation, so the layout pass's grid overrides build-time positions; run it last. `Into(connector)` (listed in `docs/`) splices a node into an existing connector and makes room below it; see "Inserting into an existing flow" for when to use it.

**Give every node you create a position.** A node created with no position, and not placed with a relative helper, sits at Start's default spot. That includes an exception handler, which no `Connected*` call can reach from the main flow. Place it with `ToTheRightOf(startNode, 3546)` (two 1773-unit columns), so its chain stays clear of the main column and a For Each body (verified 2026-12-08: 0 overlaps without running the layout pass).

Applies to server/client/screen actions, service actions and exposed REST methods alike — all expose `Nodes` with typed `Connectors`.

#### Positioning Widgets inside Containers

When a new widget is added to a container, by default it is added to the end of the container's widget collection. However, in many cases, you may want to position the new widget at a specific location within the container to maintain the intended layout and functionality. The Model API provides methods to facilitate this: `MoveBeforeSibling`, `MoveAfterSibling`, `MoveToNewAbsoluteIndex`, and `MoveToNewRelativeIndex`, available in the `OutSystems.Model.IObject` interface.

#### Signature Data Types

For each interface whose corresponding object can be made public elements (e.g., entities, structures, actions, etc.) there is another interface with the same name and the suffix "Signature" (e.g., `IEntity` and `IEntitySignature`). The interface without the "Signature" suffix is used for local objects defined within the eSpace, while the "Signature" version encompasses both local objects and public elements that were imported from other eSpaces and are read-only. Interfaces without the "Signature" suffix inherit from their "Signature" counterparts.
