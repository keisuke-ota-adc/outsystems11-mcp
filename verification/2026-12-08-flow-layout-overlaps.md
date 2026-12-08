# Flow layout overlaps — verified 2026-12-08

Service Studio 11.55.100.65504 (MCP contract 2), a Mobile module. Every check ran as a
throw-probe inside an edit session: nothing was saved or merged, and each session ended with
`discardedChanges: false`.

| # | Claim | Result |
| --- | --- | --- |
| L1 | A node created with no position sits at the origin (0, 0) | DIFFERS — it sits at Start's default spot, (3196, 800), on top of Start |
| L2 | `ConnectedBelow` / `Below` / `ToTheRightOf` default separation | 1773 units |
| L3 | Example pattern: exception handler created with no position, its chain built with `ConnectedBelow` | Handler on Start, its End on the first node below Start (exact same coordinates) |
| L4 | The layout pass in `examples/LayoutActionFlow.cs` (before this change) leaves unreached nodes where they are | VERIFIED — a comment and an unwired Assign stayed at (3196, 800) while Start moved to (3200, 800); the same-cell check passed |
| L5 | The one-row local insert, used to insert an If with True / False branches that merge back | The True branch landed exactly on the shifted node it merges into |
| L6 | `node.Into(connector)` on a straight flow | Wires source → node → old target, puts the node in the old target's slot, moves the nodes after it down about 1,800 units; 0 overlaps |
| L7 | `Into` on an If | Wires the old target as the **False** branch; True stays empty |
| L8 | Shift by *k* rows (k = 2) and place the If and its branches explicitly | 0 overlaps |
| L9 | Distance check (half a grid cell, 914 × 685) | Catches the 4-unit Start / comment overlap that an equal-coordinate check misses |
| L10 | Exception handler placed with `ToTheRightOf(startNode, 3546)`, no layout pass | 0 overlaps |
| L11 | The edited `LayoutActionFlow.cs` on a flow with a For Each, an If, an exception handler, two comments and an unwired Assign | Check passes; the comments and the unwired Assign are parked in their own column |
| L12 | `CreateNode<IAssignNode>("X")` sets the Assign's `Label` | DIFFERS — `Label` stays empty. `IAssignNode` has `Label`, not `Name` |
