---
name: refactor-action-flow
description: Propose how to refactor one long or hard-to-read action flow of an OutSystems 11 module open in Service Studio - which parts to extract into their own actions, with names, inputs, outputs and reasons, on a page that outlines each part - then, once the user agrees, extract them over MCP, check the result and tidy it. Use when the user says an action or flow is too long, asks to split it into sub-actions, asks for a refactoring proposal or a review of one flow ("LoginSSO のフローが長いので分け方を提案して", "このアクションをサブアクション化したい", "提案 1 と 3 を切り出して"). Not for moving nodes only (tidy-action-flow) or building new logic. Needs the fork's servicestudio-mcp-oml and tidy-action-flow skills installed next to it.
---

# Propose extractions from an action flow

A long flow is easier to read when parts with one purpose become actions of their own. This skill reads one
flow, proposes those parts on a page, and extracts the ones the user agrees to.

It is a fork prototype (keisuke-ota-adc/outsystems11-mcp). Follow the servicestudio-mcp-oml skill's contract
for everything else (session token, edit session, merge).

## Ground rules

- **Extract only with `scripts/build_extract.py`.** Its lambda copies the nodes as they are and refuses, saving nothing,
  when the flow has changed since it was read or the module would get a new error. Don't write an extraction by hand and
  don't edit the lambda: if it refuses, tell the user why.
- **No name, no proposal.** Propose a part only if a name can say what it does (`ShowLoginError`,
  `ApplyDiscount`). `Step2`, `ProcessData` or a name with "And" means the part has no single purpose: leave
  it out, and say why under `skip`. An empty proposal is a valid result.
- **Keep official guidance and this skill's own choices apart.** The findings marked `official` come from
  OutSystems' guidance, `truechange` from Service Studio. The candidate ranking is this skill's own. Don't
  present it as an OutSystems rule. 20 and 40 nodes say when to start considering an extraction, not when one is required.
- **Extract nothing before the user agrees** to the item: its range, name, parameters and description.
- **A module's content stays on the machine.** Don't publish the probe text or the page.

## 1. Read the flow

1. `createSessionToken` once per session, `listOpenModules`, `startOmlEditSession`. Reading is a throw-probe:
   it saves nothing, but it needs the edit session.
2. `python scripts/build_lambda.py "Home/OnReady"` (`Screen/Action`, `Block/Action`, or the name of a server,
   client or service action). Paste what it prints on stdout as the `code` of `applyModelApiCode`, and the
   list on stderr as `imports`. Don't edit the code by hand.
3. Save the text after `PROBE:` to a file, with the JSON escapes undone (`\u0022`, `\u003E`, …).
4. End the edit session (`endOmlEditSession`) when the user will take a while to decide: an open session goes on
   showing the module as it was when it started. The proposal survives this, because nodes are found by key.

## 2. Decide what to propose

`python scripts/analyze_flow.py probe.txt` prints the flow in reading order with its expressions, the
findings, and the candidates `C1`, `C2`… Candidates always have one way in:

| Kind | Meaning |
| --- | --- |
| `part` | One way out: every path inside goes on at the same node |
| `tail` | Every path inside ends the flow, such as one branch of an If down to its Ends |
| `repeat` | The same run of nodes in several places. `differs at` lists the expressions that become inputs |

`can't be extracted over MCP` means the user would have to do it by hand; prefer another range. `cut out with` matters
only then: it says which way Service Studio allows.

Read the flow, not only the candidates. For each one decide:

- **Is it one purpose?** Name it: a verb and an object, in the language and style of the module's other actions.
- **Is it a better boundary than its neighbours?** Give `nodes` instead of `candidate` to move the edge, for
  example to where a comment starts a new section. The scripts refuse a range that can't be one action.
- **Are few values passed?** More than about four inputs and outputs usually means the cut is in the wrong place.
- **Does it nest?** A `repeat` inside a `tail` is fine. The page orders the inner one first.

Say so under `caution` when a range has one of these:

- `CommitTransaction` or `AbortTransaction`: they act on the whole request's transaction. The new action's
  Description has to say so ("[commit transaction]").
- A Destination node: it needs to stay in a screen action.
- A `ConsecutiveServerInteractions` warning: the fix is one Server Action that wraps the server calls. Extracting
  a part of a client flow doesn't do that, so describe it separately.

These are not problems, so don't warn about them: an exception that the new action doesn't handle reaches the
caller's Exception Handler, and server actions share the request's transaction.

## 3. Show the proposal

Write `proposal.json`, in the user's language except for names:

```json
{
  "summary": "One sentence: what stays in the action and what moves out.",
  "extract": [
    {"candidate": "C3", "name": "ShowLoginError", "description": "…", "why": "…", "inputs": ["Message"]},
    {"nodes": ["12", "13", "14", "15"], "name": "ApplyDiscount", "description": "…", "why": "…",
     "caution": "…", "names": {"GetOrder.List.Current": "Order"}, "descriptions": {"Order": "The order to change."}}
  ],
  "skip": [{"candidate": "C2", "why": "…"}],
  "findings": {"truechange:SomeCode": "The message, in the user's language"}
}
```

- `inputs`: names for a repeat's differing expressions, in the order `differs at` lists them.
- `names`: parameter names for the values that `in:` and `out:` list. `places` (a list of `nodes` lists) gives
  a repeat's places by hand.
- A variable the range changes becomes an input and an output. The input is named after it with `In`; name it with
  `"names": {"Total in": "StartTotal"}`.
- `descriptions`: a Description per parameter name. `description` is the new action's own.
- `findings` is only for codes the page has no Japanese text for. Everything but `extract` is optional.

`python scripts/render_proposal.py proposal.html probe.txt proposal.json` checks every range again and draws
the page: the flow as the developer placed it, with each part outlined and numbered, the flow as it would
look afterwards, and per part the reason, inputs, outputs and, folded away, the steps to do it by hand. The page is one file
that loads nothing from the network. Show it to the user, give the numbered list of proposals in the reply too, and ask which ones to extract.

## 4. Extract what the user agreed to

1. Start an edit session, or keep the open one if the user hasn't changed the module since.
2. `python scripts/build_extract.py probe.txt proposal.json --only NAME NAME --apply`, with the same two files the page
   was drawn from. Paste stdout as `code` and the list on stderr as `imports`. Without `--apply` it is a trial that
   reports what every action would look like and saves nothing: use it when you or the user want to see that first.
3. If the result has an `exceptionMessage` starting with `EXTRACT refused`, nothing was saved:
   - *the flow has changed*: read it again, check that the proposal still fits, and draw the page again.
   - *new errors*, or anything else: tell the user what it says. Offer to leave that item out, or to do it by hand.

What it does per item: creates the action next to the original (same screen, block or folder, not public) with its parameters
and description, copies the nodes into it with the comments attached to them, replaces the range with a call and, for outputs,
an Assign behind it, and deletes the originals. For a `repeat`, every place becomes a call.

By hand instead, if the user prefers it: the page has the steps. Extract to Action refuses a range that ends in more than one
place or at a node with no way on, such as a Destination ("Make sure the ending elements have a single exit path"). Those
have to be copied and pasted. Then start a new edit session to see the result.

## 5. Check, tidy, merge

1. Read the original action again with step 1's lambda. Compare it with the page: the calls are where the ranges were, and
   the node count is the one the page promised.
2. Tidy the original and the new actions with the **tidy-action-flow** skill: preview, agreement, apply. The extraction only
   keeps nodes from piling up.
3. `omlMerge` with the last `mutatedOmlPath`, then `endOmlEditSession`. Tell the user the changes are unsaved until they save
   in Service Studio, and that closing the module without saving undoes them.
4. Suggest a run through each path that changed. The module's validation finds broken references, not changed behaviour.

## Where the official findings come from

- [O11 code patterns](https://github.com/OutSystems/docs-product/blob/master/src/monitor-and-troubleshoot/manage-tech-debt/code-patterns/ref-code-patterns.md):
  long undocumented flows (more than 20 nodes in a Preparation or screen action, 40 in others), missing descriptions on
  public elements, public actions managing transactions, disabled code, unreachable logic, queries inside a loop, `List.Empty`, reminders.
- [Platform best practices](https://github.com/OutSystems/docs-product/blob/master/src/onboarding/outsystems-platform-best-practices.md):
  empty Labels and Descriptions, comments on unclear logic.
- [Exception handling](https://github.com/OutSystems/docs-product/blob/master/src/building-apps/handling-exceptions/handling-mechanism.md) and
  [transactions](https://github.com/OutSystems/docs-product/blob/master/src/ref/data/database/handling-transactions.md).

## Limits

- Action flows of Mobile and Reactive modules: server, client, service, screen and block actions. Not
  Preparations, data actions, BPT (Process) flows or screen flows.
- Not extracted over MCP: a range that changes the output of a node outside it, one that uses an input parameter of the
  flow to hold a value of its own, and a `repeat` that hands over the output of one of its nodes. The scripts say so.
- An item that reads outside values in nodes another item takes first has to wait: extract that one, read the flow again.
- Values are followed by name through the flow's variables and node outputs. A list changed by an action other
  than the built-in `List…` ones isn't seen as an output.
- Comments that no connector ties to the range stay in the original action.
- The order of `act.Nodes` changes from call to call (seen 2026-12-23), so the scripts number the nodes by key.
- Verified on Service Studio 11.55.102.15 (MCP contract 5) on 2026-12-23. The whole round, merged: three nested
  extractions from a 35-node screen action, one of them a repeat in four places, then a tidy of the four actions; read
  back from the module after the merge, with no errors. Applied to a working copy that was then thrown away: a server
  action with a For Each, with a variable that goes in and out, the current item and a node's output as inputs, and an
  Output Parameter of the flow. Trial only: handing over the output of a node inside. **Not verified:** running the
  result, block and service actions, and a contract 6 server (the lambdas keep to its C# subset).

`python -B -m unittest discover -s tests` checks the scripts without Service Studio.
