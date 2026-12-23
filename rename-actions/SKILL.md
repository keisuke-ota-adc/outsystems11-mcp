---
name: rename-actions
description: Review the names of the actions (server, client, service and screen actions) of an OutSystems 11 module open in Service Studio and propose better ones in the chat, following the project's own naming rules first, then the module's habits, then OutSystems' guidance; ask the user which naming to follow when none of them settles it, and to decide on every single name. Use when the user asks to check, tidy, unify or propose action names, or to write down a project's naming rules ("アクション名を整えて", "Home 画面のアクションの命名を見直して", "命名ルールに合っているか調べて", "このアクションの名前を提案して"). Proposes only; it doesn't rename over MCP yet. Not for splitting flows (refactor-action-flow), moving nodes (tidy-action-flow) or naming entities, screens and variables. Needs the fork's servicestudio-mcp-oml skill installed next to it.
---

# Propose better action names

A project's own rules decide what a name looks like. Whether the name says what the action does is checked in every
project. This skill reads the module's actions, settles the rules with the user, proposes names in the chat, and has
the user decide on each one.

It is a fork prototype (keisuke-ota-adc/outsystems11-mcp). Follow the servicestudio-mcp-oml skill's contract
for everything else (session token, edit session).

## Ground rules

- **The project's rule wins over OutSystems' guidance.** Don't propose the official form for a name that follows the
  project's rule, and don't mention the difference per action: the proposal says it once at the top.
- **Shape and meaning are separate.** Shape (language, case, prefix, word order) comes from the rules. Meaning (default
  names, names that don't match the behaviour) is checked everywhere, and the new name is written in the project's shape.
- **Ask instead of guessing, but only what changes the proposal** and neither the rules file nor the module answers.
- **Say where a finding comes from.** OutSystems recommends English, meaningful names, PascalCase and `Timer_` for actions
  that timers run. It recommends neither "verb first" nor a CRUD prefix. Never call those official.
- **A person decides on every name.** A rename can reach other modules, JavaScript and documents. Nothing is preselected, and what the user
  didn't answer stays as it is.
- **This version changes nothing in the module.** What a rename over MCP does to call node names, expressions and `$actions` in
  JavaScript isn't verified. Don't write a rename lambda: the user renames in Service Studio.
- **A module's content stays on the machine.** Don't publish the probe text, the rules file or the proposal.

## 1. Read the module

1. `createSessionToken` once per session, `listOpenModules`, `startOmlEditSession`. Reading is a throw-probe:
   it saves nothing, but it needs the edit session.
2. `python scripts/build_inventory.py "Home"`: a screen, block, folder, `Screen/Action` or action name. Without an argument
   it only counts, which is the way to start when the user named no place. Paste stdout as the `code` of
   `applyModelApiCode` and the list on stderr as `imports`. Don't edit the code by hand.
3. Save the response, or the text after `PROBE:`, to a file. Both work. The response holds the output twice, in the message and in the
   stack trace: 68 actions with `*` made 88 KB, one screen of them about half of that. Avoid `*` on a larger module.
4. `endOmlEditSession`. Call the tools one after the other: a read that ran while another one did failed with `Could not find file …-in.oml`.

Every action of the module is in the output, because the habits come from the whole module. Details come only for the scope.
Propose for one place at a time: the user reviews every name.

## 2. Settle the rules

`python scripts/analyze_names.py inventory.txt` prints the rules in force, the module's habits, what to ask, the words in
use and, per action in scope, its findings, callers, writes and nodes. It reads `outsystems-naming.json` from the current
folder, or from the path given as second argument.

Ask what stands under `ASK THE USER`, plus these two that only you can see:

- **Languages are mixed**, for example English and romaji (`JuchuTouroku`), and `language` isn't set.
- **An action has two readings** that lead to different names, and the flow doesn't settle it.

How to ask:

- Once, after reading the module, three questions at most. The rest goes under `undecided` in the proposal.
- Give options with a real name from the module and the number of names to change. The recommended one, usually the
  most frequent, comes first. Always offer "leave them as they are" and "you decide".
- "You decide" means: the most frequent form; if there is none, the official guidance; if it says nothing, no proposal.
- Skip what the user already said in the request ("動詞を先にして").
- If there is a naming document, read it and turn it into rules. Show the rules with an example each and let the user confirm them.

Then write what the user confirmed to `outsystems-naming.json`, in the user's project folder and not in this skill's folder: updating the
skill deletes it. Tell the user where it is and that it can be shared through Git. Run the analysis again with it.

```json
{
  "version": 1,
  "project": "SampleOrders",
  "language": "romaji",
  "rules": [
    {"kinds": ["Server"], "prefix": "SV_", "case": "Pascal", "source": "document"},
    {"usedBy": "Timer", "prefix": "TM_", "source": "document"},
    {"kinds": ["Client"], "order": "any", "source": "user", "note": "Asked on 2026-12-23: leave them"}
  ],
  "allowedWords": ["Juchu", "Chk"],
  "verbs": ["Touroku", "Koushin"],
  "exceptions": [{"name": "SV_Proc01", "module": "SampleOrders_CS", "reason": "The operations manual uses it"}]
}
```

| Field | Values |
| --- | --- |
| `language` | `english`, `romaji` (business terms in romaji are fine), `japanese`, `any` |
| conditions of a rule | `kinds` (`Server`, `Client`, `Service`, `Screen`), `usedBy: "Timer"` (nothing else calls it), `modules` and `folders` (lists, `*` allowed), `public`, `function` (true or false) |
| what a rule sets | `prefix`, `suffix`, `case` (`Pascal`), `separator` (`_` or empty), `order` (`verb-first`, `object-first`), `boolean` (words a Boolean function starts with). `any` for `case`, `separator` and `order` means: decided, don't propose |
| `source` | `document`, `user`, `habit` (the user confirmed the module's habit), `official` |
| `allowedWords`, `verbs` | abbreviations and business terms that are fine; verbs the script doesn't know, so that it can tell the word order |
| `exceptions` | names to leave: `name`, and `module`, `owner` (the screen or block), `reason` if useful |

For each property the rule with more conditions wins, then the later one.

## 3. Decide on names

Go through every action in scope. The scripts find what a pattern can find; these need you:

| Code | Finding | Who finds it |
| --- | --- | --- |
| `M1` | default name (`Action1`, `Button2OnClick`) | script |
| `M2` | a name that doesn't say what the action does: vague words, abbreviations that aren't in `allowedWords`, typos | you |
| `M3` | the name says something else than the flow does, such as a `Get…` that writes | script for reads that write, you for the rest |
| `M4` | a number left over from a name clash (`GetOrder2`) | script |
| `F1` `F3` `F4` `F5` | case or separator, prefix or suffix, word order, Boolean function | script |
| `F2` | another language than the rules ask for | script for non-Latin letters, you for romaji and English |

- **Name what the flow does**, from its nodes, writes, outputs and callers. If the nodes line isn't enough, read the action with
  `getServerAction`, `getClientAction` or `getServiceAction`, or its screen with `getScreen`.
- **No single name, no proposal.** If it needs an "And" or a word like `Process`, the action has no single purpose. Put it under `skip` and suggest
  **refactor-action-flow**.
- **Don't rename for taste.** A name that says what it does and follows the rules goes under `skip`, with a short reason.
- **Handlers** named after the widget and its event (`SaveOnClick`) are fine. For `Button2OnClick`, replace only the widget part.
- The scripts leave out lifecycle handlers named after their event, `DEPRECATED_` actions, the exceptions, and the server and client actions
  of OutSystems' mobile app template (`DoLogin`, `OfflineDataSync`). Leave the template's screens and blocks alone too (`Login`, `Layout`,
  `Menu`, `UserInfo`), unless the user asks for them. Entity actions, REST and SOAP
  methods and actions of other modules never appear.

## 4. Show the proposal

Write `proposal.json`, in the user's language except for names:

```json
{
  "summary": "One or two sentences.",
  "items": [
    {"id": "4", "new": "OrderCalculateTotal", "codes": ["M1"], "does": "What the action does, one sentence.",
     "why": "Why this name.", "description": "Optional: a Description, if it has none.", "caution": "Optional."}
  ],
  "skip": [{"id": "13", "why": "Why no name is proposed."}],
  "undecided": ["What stayed open, and that nothing was proposed for it."]
}
```

`python scripts/check_names.py inventory.txt proposal.json` refuses names that are taken or break the project's rules, and
actions in scope you said nothing about. Fix the proposal, not the check. A `note:` on stderr means that a name differs from a habit or the
official guidance: fine if you meant it. Otherwise it prints the proposal as Markdown: put it in the reply.

Then ask about every name, one question per action:

- With a tool that asks questions (`AskUserQuestion` in Claude Code), up to four actions per call and as many calls as it takes. The user may see only
  the dialog, so each question holds the old and the new name, what the action does, its callers and the cautions.
- Options, in this order: **leave it as it is**, **change it to the new name**, **make it an exception** (never propose it again). The user can type
  another name. "Leave it" comes first because the first option is the one a stray Enter picks. Don't mark any option as recommended.
- Without such a tool, ask for a reply like "1 change, 2 leave, 3 exception, 4 OrderCancelAll" and preselect nothing.
- **Only an explicit answer for that action counts.** No answer, a skipped question or "looks good" about the whole list changes nothing: ask about the
  ones left. Don't offer "change all". If the user asks for that in their own words, list the names once more and get a yes to that list, and still
  ask one by one about public actions and those that JavaScript calls.
- Put a name the user typed into the proposal and run the check again before you accept it.

With more than about 12 proposals, ask which screen or folder to start with instead of asking about all of them in a row.

## 5. After the user answers

1. Add what the user made an exception to `exceptions`, with the reason if they gave one. If they rejected several names for the same
   reason, ask whether the rule should change, or a word go into `allowedWords`.
2. Give the agreed names as a table, old and new, with the callers. The user renames them in Service Studio. They can use the
   table to update documents that mention the old names.
3. For a public action, say that modules using it get the new name when they refresh the dependency, and that this skill can't see
   them. For one that JavaScript calls, name the actions whose JavaScript has to be checked.
4. After the user renamed them, offer to run step 1 again to compare the names, and look through `getValidationMessages`
   for errors about these actions and their callers.

## Where the official findings come from

- [Platform best practices](https://github.com/OutSystems/docs-product/blob/master/src/onboarding/outsystems-platform-best-practices.md): English, meaningful
  names, PascalCase, `Timer_`, no empty Descriptions. It calls itself a recommendation to adapt to each environment and development style.
- [Code patterns](https://github.com/OutSystems/docs-product/blob/master/src/monitor-and-troubleshoot/manage-tech-debt/code-patterns/ref-code-patterns.md): AI Mentor
  Studio has no pattern for action names, only for missing Descriptions on public elements.
- [Changes to exposed elements](https://github.com/OutSystems/docs-product/blob/master/src/building-apps/reuse-and-refactor/handle-changes.md): renaming a public
  action doesn't break its consumers.

The habit thresholds (5 names, 80% alike), `M3`, `M4` and the ranking of the questions are this skill's own.

## Limits

- Mobile and Reactive modules. In a Traditional Web module it sees server and service actions, not the screens' actions or Preparations.
- Data actions, parameters, variables, screens and entities aren't checked.
- Word order is told from a list of English verbs plus `verbs`. Words that are also things in business names (`Order`, `Report`, `Process`) don't count.
- "Only a timer calls it" compares the number of referrers with the number of timers.
- `Referrers` of the Model API doesn't count calls from JavaScript, `getReferrers` does. The inventory looks for `$actions` in the JavaScript nodes itself,
  so it misses a name that a script puts together.
- Verified 2026-12-23 in Service Studio 11.55.102.15 (contract 5) on one mobile module with 68 actions: the lists match `getActionNames`, and the callers of the
  one action compared match `getReferrers`. Not seen live: timers, service actions, SQL nodes, roles, and a module with its own entities.
