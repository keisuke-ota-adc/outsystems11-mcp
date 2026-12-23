---
name: tidy-action-flow
description: Tidy the action flows of an OutSystems 11 module open in Service Studio, through the servicestudio MCP server, so the normal path reads top to bottom. Survey a screen's actions, preview a tidy with the reason for every move, and apply it only after the user agrees. Use when the user asks to tidy, arrange, clean up, straighten or lay out an action flow or a screen's actions ("Home の OnReady を整えて", "Home 画面のアクションを整列して", "tidy Home/OnReady"), or asks which flows are hard to read. Not for building new logic. Needs the fork's servicestudio-mcp-oml skill installed next to it.
---

# Tidy action flows

This skill re-places the nodes of an existing action flow by fixed rules so that the normal path is one
column from top to bottom, abnormal branches sit to the side, and nothing overlaps. It only moves nodes
(and, if the user agrees, sets If labels); it never changes what the flow does.

It is a fork prototype (keisuke-ota-adc/outsystems11-mcp). The rules and how they were verified are in
the servicestudio-mcp-oml skill: `reference/model-api-tips.md` § "Tidying an existing flow on request".
Follow that skill's contract for everything else (session token, edit session, merge).

## Ground rules

- **Never tidy unasked.** A tidy replaces the developer's layout. Only touch the actions the user named,
  or the actions of the screen they named.
- **Preview before applying, and apply only after the user agrees** to that action's preview.
- **Labels change what the developer reads.** Set the suggested If labels only if the user agrees to them.
- **Merge only after applying what the user agreed to.** Tell the user that merged changes are unsaved in
  Service Studio: closing the module without saving brings the old layout back.
- If `applyModelApiCode` answers `OML_TOOL_CODE_REJECTED` (MCP contract 6 and later), stop: this lambda
  still uses local functions and `while` loops, which that sandbox rejects. Tell the user.

## Steps

The lambda is built by `scripts/build_lambda.py` (in this skill's folder) from the servicestudio-mcp-oml
skill's `examples/TidyActionFlow.cs`. Run it with Python, paste what it prints on stdout as the `code` of
`applyModelApiCode`, and pass the list it prints on stderr as `imports`. Don't edit the printed code by hand.

1. **Connect.** `createSessionToken` once per session (the user approves it in Service Studio),
   `listOpenModules`, then `startOmlEditSession` on the module. A preview is a throw-probe: it saves
   nothing, but it needs the edit session.

2. **Survey (when the user names a screen, or asks which flows need it).**
   `python scripts/build_lambda.py --screen Home` → run it. The `PROBE:` text has, per action:
   `ACTION|path`, `M|before|overlaps|upward|crossings|through`, `M|after|…`, `C|moved|total`,
   `S|colW|rowH|source`, `W|width|height|width-after|height-after` (the area the flow spans), a `D|…`
   line per If (which branch goes down and why) and an `L|…` line per suggested If label. Give the user
   a short table: action, before → after, nodes that would move, and the size change when the flow grows.
   An action whose `before` is all zeros is already readable: say so and leave it alone unless asked.

3. **Preview.** `python scripts/build_lambda.py --action "Home/OnReady"` → run it. Pass several actions
   (`--action "Home/A" "Home/B"`) to preview them in one call: the `PROBE:` text then holds one block per
   action, each starting at its `ACTION|` line. Save the text after `PROBE:` to a file (unescape `\u003E`,
   `\u0022` and the like, and the `\uXXXX` of non-ASCII labels), then draw it:
   `python scripts/render_preview.py preview.html probe.txt`. The page is one HTML file that loads nothing
   from the network. It switches between before, after and side by side, draws the main path in blue, marks
   piles of nodes, upward lines and lines through nodes, and lists the If decisions, the reasons for the
   moves and the label suggestions; clicking a node shows its reason. Show the page to the user.
   The label suggestions are mechanical (the condition, lightly reworded). When one only repeats the
   condition, propose a clearer label in the user's language instead (`Start.Result.IsSuccess?` →
   `開始できた?`), and set it with your own `applyModelApiCode` call once the user agrees, not with
   `--labels`.
   If the developer's layout is mostly fine, also offer `--light`: it keeps their layout and moves only the
   nodes that overlap or sit above the node before them. `--light` can't fix a flow drawn in one column.

4. **Apply what the user agreed to.** `python scripts/build_lambda.py --action "Home/OnReady" --apply`
   (add `--light` and/or `--labels` as agreed) → run it. Pass several actions to apply them in one call;
   if any of them is refused, the lambda throws and nothing is saved for any of them. A clean run returns
   `mutatedOmlPath`. If it throws `TIDY refused (<action>)`, nothing moved: report the counts it gives.
   Before merging, you can read the positions back with a short probe to confirm them.

5. **Merge and finish.** `omlMerge` with the last `mutatedOmlPath`, then `endOmlEditSession` once the user
   is done with the module. Tell the user what moved and that it's unsaved until they save in Service Studio.

## Options of build_lambda.py

| Option | Effect |
| --- | --- |
| `--action PATH…` | One action (`Screen/Action`, `Block/Action`, or a server or client action name), or several to preview or apply in one call |
| `--screen NAME` | Every screen action of that screen, summary lines only (no apply) |
| `--apply` | Move the nodes instead of previewing |
| `--light` | Keep the developer's layout; fix only overlaps and lines pointing up |
| `--labels` | With `--apply`, set the suggested If labels |
| `--no-keep-spacing` | Use 1828 × 1371 instead of the flow's own spacing |
| `--false-down` | For an If with no reason to prefer a branch, send False down |

## Limits

- Action flows only: server, client, screen and block actions of Mobile and Reactive modules
  (`--screen` reads `MobileFlows`). Not BPT (Process) flows, not screen flows.
- Only node positions can be set; the Model API has no connector routing, and node sizes are estimated
  (1500 × 560), so "lines through nodes" is approximate.
- Verified on Service Studio 11.55.101.65529 (MCP contract 3) on 2026-12-18: survey of a 12-action
  screen, a 4-action preview, and those 4 actions applied in one call and merged.
