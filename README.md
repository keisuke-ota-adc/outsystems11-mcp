# OutSystems 11 MCP

> **About this fork:** a personal fork of [OutSystems/outsystems11-mcp](https://github.com/OutSystems/outsystems11-mcp) that fixes flow nodes stacking on top of each other and adds three companion skills: `tidy-action-flow` re-lays out existing action flows so the normal path reads top to bottom, `refactor-action-flow` proposes which parts of a long flow to extract into their own actions, and `rename-actions` proposes better action names. The Japanese section below explains how to try it alongside the official skill. The original README follows it.

## このフォークについて

このリポジトリは [OutSystems/outsystems11-mcp](https://github.com/OutSystems/outsystems11-mcp) の個人のフォークで、OutSystems の公式のものではありません。このフォークは、本家のスキル servicestudio-mcp-oml にアクションのフローでノードが重なる問題の修正を加え、次の 3 つのスキルを足したものです。

- `tidy-action-flow`：既存のフローを読みやすく並べ直します。
- `refactor-action-flow`：長いフローから別のアクションに切り出す部分を提案し、ユーザーが同意した部分を切り出します。
- `rename-actions`：アクション名を調べて、直したほうがよい名前の案を出します。名前の変更は、ユーザーが Service Studio で行います。

### 本家との違い

本家のスキルを使うと、MCP 経由で作ったアクションのノードが 1 か所に重なることがあります。このフォークのスキルでは次の 4 点を直しました。修正の根拠は 2026-12-08 に Service Studio 11.55.100.65504 で確かめた結果です（[verification/2026-12-08-flow-layout-overlaps.md](verification/2026-12-08-flow-layout-overlaps.md)）。

- 配置の処理（`examples/LayoutActionFlow.cs`）は、線でたどれないノード（コメント、つなぎ忘れのノード）を専用の列に並べます。重なりのチェックは全ノードについて座標の近さで判定します。
- 既存のフローにノードを 1 つ差し込むとき、スキルは `Into(connector)` を使うようエージェントに求めます。分岐を含むノードを差し込むときは、差し込む行数の分だけ下のノードを下げるよう求めます。
- コード例は例外ハンドラーを Start の 2 列右に置きます。
- スキルの「座標を指定しないノードは原点 (0, 0) に置かれる」という記述を、「Start と同じ位置に置かれる」に直しました。

このフォークが変えたのは、スキルの文書とコード例だけです。MCP サーバーは本家と同じく Service Studio に組み込まれたものを使います。そのため、MCP サーバーのポート（デフォルト値は 41820）と、Claude Code への MCP サーバーの登録は、本家のスキルを使うときのままでかまいません。

### フローの整列（試作）

このフォークには、既存のアクションのフローを読みやすく並べ直すスキル `tidy-action-flow` も入っています。Model API にはアクションのフローを整列する関数がないので、このスキルがノードの位置を決め直します。フォーク用のインストーラーは、このスキルを servicestudio-mcp-oml と一緒に入れます。

このスキルは、Claude Code で `/tidy-action-flow` を呼ぶか、エージェントに次のように頼むと使えます。

- 「Home 画面のアクションで、整えたほうがよいものを調べて」
- 「Home 画面の StartTracking のフローを整えて」
- 「Home 画面の OnReady のフローを軽く整えて」

エージェントは次の順で進めます。

1. ユーザーが画面の名前を伝えたときは、エージェントはその画面のアクションをまとめて調べ、ノードの重なりや上を向く線があるアクションを一覧にします。
2. エージェントは、整えるアクションのプレビューを作ります。プレビューは何も保存せず、整える前と後を切り替えたり並べたりできる図（HTML）を返します。図は、本線、ノードの重なり、上を向く線、ノードを通る線を色で示します。図の横には、If の分岐の向きを決めた理由と、ノードを動かす理由の一覧が付きます。
3. エージェントは、ユーザーが同意したアクションだけに整列を適用し、`omlMerge` でモジュールに反映します。マージした変更は Service Studio 上では未保存なので、ユーザーがモジュールを保存せずに閉じれば、フローは元の配置に戻ります。

適用の前に、スキルのラムダは整列の結果を確かめます。ノードの重なりか上を向く線が残る場合や、線の交差かノードを通る線が元より増える場合、スキルのラムダは何も動かさずに止まります。エージェントは頼まれていないアクションを整えません。長いラムダはスキルのスクリプト（`tidy-action-flow/scripts/build_lambda.py`）が組み立てるので、エージェントはラムダを書き写しません。

整列のルールは次のとおりです。

- 整列は Start の位置を変えません。
- If は True を下、False を同じ行の右に置きます。OutSystems のテンプレートと同じ置き方です。ただし、片方の分岐が途中に何も挟まずに合流点へ直行する If は、直行する線を下に通し、処理を挟む分岐を右に置きます。そのほかの If では、異常で終わる分岐を右に、もう一方の分岐を下に置きます。異常で終わる分岐とは、行き着く先がすべて、例外を投げるか Error のメッセージを通る分岐です。もう一方の分岐が続くのに 3 ノード以内で終わる分岐も、右に置きます。どちらの規則も True か False かを問わないので、正常な流れを上から下へ読めます。
- 右に置く分岐が 3 ノード以内で、それ以上枝分かれせずに終わるとき（入力のチェックで止める分岐など）は、その分岐を If と同じ行に左から右へ並べます。
- Start から、各 If で下に置いた分岐をたどる道を本線と呼びます。本線は 1 列にそろえ、本線の最後の End をフローの一番下の行に置きます。
- Switch は条件を左から順に右へ、Otherwise を下に置きます。ただし、行き着く先が異常で終わる条件は右端に寄せます。For Each はループの中身を同じ行の右、ループを抜けた先を下に置きます。
- 例外ハンドラーは右の別の列に置きます。ノードにつながったコメントは、そのノードの左に置きます。
- 整える前の配置に重なりも上を向く線もないときは、その配置の列の幅と行の高さを測り、整えたあとも同じ間隔を使います。

整列には、次の 2 つの使い方もあります。

- 軽い整えは、開発者の配置を残し、重なっているノードと、前のノードより上にあるノードだけを真下に動かします。だいたい整っているフローを直すときに、エージェントに「軽く整えて」と頼みます。1 列に描かれたフローは、軽い整えでは整いません。
- If の Label の提案では、エージェントが Label のない If に、条件の式をもとにした Label を提案します。Label は開発者が読む中身なので、エージェントはユーザーが同意したときだけ Label を設定します。

整列の機能には、次の制約があります。

- Model API で動かせるのはノードの位置だけで、線の経路は指定できません。
- Model API からノードの大きさを読めないため、重なりと「ノードを通る線」は、推定したノードの大きさで判定します。
- 整列のラムダは、MCP contract 6 の Service Studio が禁止する書き方（ローカル関数、`while` のループ）を使っています。そのため、contract 6 の Service Studio では整列の機能はまだ動きません。本家の README によると、2026-12-18 の時点で contract 6 の Service Studio はまだリリースされていません。
- 整列の機能の対象は、アクションのフローです。画面遷移のフローと BPT（Process）のフローは対象外です。これまでに確かめたのは、Mobile のモジュールだけです。
- 整列の機能は試作です。2026-12-18 に Service Studio 11.55.101 で、実際のモバイルアプリの Home 画面の 12 個のアクションを調べ、整える必要のあった 4 個を整えてマージしました。4 個のアクションで、ノードの重なりは 22 組から 0 組に、上を向く線は 7 本から 0 本になりました。

### 切り出しの提案（試作）

スキル `refactor-action-flow` は、1 つのアクションのフローを調べて、別のアクションに切り出すと読みやすくなる部分を提案します。ユーザーが提案に同意すると、エージェントが MCP でその部分を別のアクションに切り出します。

このスキルは、Claude Code で `/refactor-action-flow` を呼ぶか、エージェントに次のように頼むと使えます。

- 「Login 画面の LoginSSO のフローが長いので、分け方を提案して」
- 「OrderApprove をサブアクションに分けたい」
- 「提案の 1 と 3 を切り出して」

エージェントは次の順で進めます。

1. エージェントはフローを読み、診断と切り出しの候補を作ります。モジュールは何も変えません。
2. エージェントは候補の中から、内容を表す名前を付けられるものだけを選び、提案の図（HTML）を見せます。図は、切り出す範囲を色と番号で示し、切り出した後のフローの見込みも表示します。図の横には、提案ごとの理由と、Input、Output が付きます。
3. ユーザーは、切り出す提案を選びます。
4. エージェントは、選ばれた範囲のノードを新しいアクションにコピーし、元の場所をその呼び出しに置き換えます。提案を作った後にフローが変わっていた場合と、モジュールに新しいエラーが出る場合は、何も保存せずに止まります。
5. エージェントは `tidy-action-flow` でフローを並べ直し、結果を Service Studio のモジュールにマージします。ユーザーが Service Studio で保存するまで、変更は確定しません。

診断の目安は、OutSystems の公式の資料（[O11 code patterns](https://github.com/OutSystems/docs-product/blob/master/src/monitor-and-troubleshoot/manage-tech-debt/code-patterns/ref-code-patterns.md)）から取っています。この資料は、画面のアクションと Preparation では 20 ノード、そのほかのアクションでは 40 ノードを超えると保守しにくくなるとしています。どの候補を優先するかの点数は、このスキルが独自に決めたものです。

候補にするのは、入口が 1 つの、次の 3 種類の範囲です。

- 流れの途中の範囲：どの分岐を通っても、同じノードに抜けます。
- アクションの終わりまで続く分岐：分岐に入ると、元の流れに戻りません。
- 同じ形の繰り返し：同じ並びのノードが 2 か所以上にあります。

切り出しの提案には、次の制約があります。

- 対象は、Mobile と Reactive のモジュールのアクションです。Preparation、画面遷移のフロー、BPT（Process）のフローは読めません。
- 範囲の外のノードの出力を書き換えるなど、一部の範囲はエージェントが切り出せません。この場合は、提案の図にある手順に沿って、ユーザーが Service Studio で切り出します。
- エージェントは、参照の切れやエラーがないことは確かめますが、アプリの動作は確かめません。切り出した後に、変わった分岐をユーザーが動かして確かめる必要があります。
- この機能は試作です。2026-12-23 に Service Studio 11.55.102.15 で、実際のモバイルアプリのアクション LoginSSO から 3 つの部分を切り出し、フローを整列してマージするまでを確かめました。エラーは出ず、33 個のノードが 13 個になりました。切り出した後のアプリの動作は、まだ確かめていません。

### アクション名の提案（試作）

スキル `rename-actions` は、アクション名を調べて、直したほうがよい名前の案を出します。**このスキルが行うのは提案までで、モジュールは何も変えません。** 名前の変更は、ユーザーが Service Studio で行います。

このスキルは、Claude Code で `/rename-actions` を呼ぶか、エージェントに次のように頼むと使えます。

- 「Home 画面のアクションの命名を見直して」
- 「命名ルールに合っているか調べて」
- 「このアクションの名前を提案して」

エージェントは次の順で進めます。

1. エージェントは、モジュールのアクション名と、指定された画面やフォルダーのアクションの中身を読みます。
2. エージェントは、プロジェクトの命名ルールをユーザーに確かめます。命名ルールの文書があれば、ユーザーはその文書をエージェントに渡します。ユーザーが確かめたルールは、プロジェクトのフォルダーの `outsystems-naming.json` に保存され、次回からも使われます。
3. エージェントは、名前の案の一覧を会話に出します。一覧には、今の名前、案、理由、使っている場所、注意が載ります。
4. ユーザーは、アクションごとに「今のまま」「変える」「例外にする」のどれかを答えます。別の名前を入力することもできます。例外にした名前には、次回から案が出ません。
5. ユーザーは、変えると答えた名前を Service Studio で変更します。

名前の書き方は、プロジェクトの命名ルール、モジュールの習慣、OutSystems の公式の推奨の順に優先して決めます。アクション名に当てはまる公式の推奨は、[Platform best practices](https://github.com/OutSystems/docs-product/blob/master/src/onboarding/outsystems-platform-best-practices.md) にある「英語を使う」「意味の分かる名前にする」「PascalCase で書く」「Timer から呼ぶアクションに `Timer_` を付ける」の 4 つです。`Action1` のようなデフォルトの名前と、動きと食い違う名前は、命名ルールに関係なくチェックします。

アクション名の提案には、次の制約があります。

- 対象は、Mobile と Reactive のモジュールの Server Action、Client Action、Service Action、画面とブロックのアクションです。Data Action、パラメーター、変数、画面、エンティティの名前は調べません。
- Public なアクションの名前を変えると、そのアクションを使うほかのモジュールでも、依存関係を更新したときに名前が変わります。このスキルは、ほかのモジュールでの使用箇所を調べられません。
- JavaScript から `$actions` で呼んでいるアクションの名前を変えるときは、JavaScript の中の名前もユーザーが確かめる必要があります。
- この機能は試作です。2026-12-23 に Service Studio 11.55.102.15 で、68 個のアクションがある Mobile のモジュール 1 つから名前を読み取れることを確かめました。Timer、Service Action、SQL を含むモジュールでは、まだ確かめていません。

### 本家のスキルとの切り替え

本家のスキルとフォークのスキルは、同じフォルダー `~/.claude/skills/servicestudio-mcp-oml` に入ります。そのため、2 つのスキルを同時にはインストールできません。

フォーク用のインストーラー（`scripts/install-fork.ps1`、`scripts/install-fork.sh`）は、インストール済みの本家のスキルを `~/.claude/skill-backups/servicestudio-mcp-oml/<日時>` に退避してから、フォークのスキルをコピーします。退避先はスキルのフォルダーの外なので、Claude Code は退避した本家のスキルを読み込みません。インストーラーに `-Restore` を付けて実行すると、フォークのスキルを消し、最も新しい退避を元の場所に戻します。`tidy-action-flow`、`refactor-action-flow`、`rename-actions` は本家にないので、インストーラーはフォークのスキルと一緒に入れ、`-Restore` のときは一緒に消します。

### 導入手順（Claude Code）

前提として、本家の手順（下の「Getting started」の 1〜3）で、次の 3 つが済んでいる必要があります。本家のスキルをすでに使っている人は、3 つとも済んでいます。

- Service Studio 11.55.91 以降のインストール
- Service Studio の MCP サーバーの開始
- Claude Code への MCP サーバーの登録

1. フォークをクローンします。

   ```
   git clone https://github.com/keisuke-ota-adc/outsystems11-mcp.git
   cd outsystems11-mcp
   ```

2. インストーラーを実行します。

   Windows PowerShell:

   ```
   powershell -ExecutionPolicy Bypass -File scripts\install-fork.ps1
   ```

   macOS / Linux / Git Bash:

   ```
   bash scripts/install-fork.sh
   ```

   インストーラーは引数を付けないと、フォークの main ブランチを GitHub から取得してインストールします。クローンした手元のファイルをインストールするときは、`-Source .`（PowerShell）または `--source .`（bash）を付けます。

3. Claude Code の新しいセッションを始めます。Claude Code はスキルをセッションの開始時に読み込むので、開いていたセッションにはフォークのスキルが反映されません。

4. インストールされたスキルを確かめます。

   ```
   powershell -ExecutionPolicy Bypass -File scripts\install-fork.ps1 -Status
   ```

   `Installed: the fork` と、インストールしたコミットが表示されれば、フォークのスキルが入っています。bash では `bash scripts/install-fork.sh --status` です。整列のスキルは `~/.claude/skills/tidy-action-flow` に、切り出しの提案のスキルは `~/.claude/skills/refactor-action-flow` に、アクション名の提案のスキルは `~/.claude/skills/rename-actions` に入ります。

### 本家のスキルに戻す

```
powershell -ExecutionPolicy Bypass -File scripts\install-fork.ps1 -Restore
```

bash では `bash scripts/install-fork.sh --restore` です。戻したあとも、Claude Code の新しいセッションを始めます。

本家のスキルの退避がない場合（フォークを入れる前に本家のスキルを入れていなかった場合）、インストーラーはフォークのスキルを消すだけです。その場合は、本家のリポジトリの `scripts/install.ps1` で本家のスキルをインストールします。

### フォークのスキルを更新する

フォークのスキルが入っている状態で、同じインストーラーをもう一度実行します。インストーラーは、servicestudio-mcp-oml と、このフォークが足した 3 つのスキルを上書きします。フォークのスキルを上書きするときは、退避を作りません。

### 注意

- このフォークのスキルは、本家と同じく MCP contract 6 向けに書かれています。Service Studio の MCP サーバーが 6 より新しい contract を報告すると、エージェントが本家の最新のスキルのインストールを勧めることがあります。本家のスキルをインストールすると、フォークのスキルは本家のスキルに置き換わります。フォークのスキルを使い続けるときは、エージェントの勧めを断ってください。
- 本家の `scripts/install.ps1` と `scripts/install.sh` は退避を作らずに、フォークのスキルを本家のスキルで上書きします。
- フォーク用のインストーラーは Claude Code 専用です。Claude Code 以外のエージェント（Copilot、Cursor など）で試すときは、下の「Using other coding agents」の手順を、本家のクローンではなくこのフォークのクローンで行います。`AGENTS.md` などのエージェント向けの指示もフォークの修正に合わせてあります。

---

**Maintain and evolve your OutSystems 11 estate with any coding agent — governed by the O11 lifecycle.**

OutSystems 11 is the stable, trusted foundation your core operations run on. The OutSystems 11 MCP lets you modernize it with confidence: external coding agents read and evolve your O11 applications through a local MCP server embedded in Service Studio — so you get AI speed without the cost, disruption, or risk of a replatform.

## Why it matters

Years of logic, entities, and integrations shouldn't sit frozen in the platform. The OutSystems 11 MCP opens your application model to the AI tools your teams already use — turning a static estate back into a living, evolvable asset, in place.

- **Evolve in place** — no migration, no replatform. Work on the estate you already run.
- **Governed by the O11 lifecycle** — every change flows through the review and quality gates you already trust.
- **Yours, and only yours** — runs locally in your environment, including on-premises and air-gapped deployments. Nothing leaves your environment.
- **Open and neutral** — works with any MCP-compatible coding agent. Optimized today for Claude Code, with GitHub Copilot (CLI and VS Code), Google Antigravity, Kiro, Cursor and Codex CLI also supported.

## What it is

| Aspect | Details |
| --- | --- |
| **Tool** | A local MCP server, embedded in Service Studio (11.55.91 and later) — the entry point for your agent. |
| **Data** | Your O11 application model, read and written via the OutSystems Model API. |
| **Reach** | Any MCP-compatible agent; optimized today for Claude Code, and packaged for GitHub Copilot (CLI and VS Code), Google Antigravity, Kiro, Cursor and Codex CLI. |
| **Capabilities** | Read and analyze — **Generally Available**. Model writes — **Beta**. |
| **Guardrails** | Every change runs through the O11 lifecycle — nothing leaves your environment. |

## Capability status

| Capability | Status | What it covers |
| --- | --- | --- |
| **Read** | **Generally Available (GA)** | Every read tool — `getDataModel`, `getScreen`, `getServerAction`, `runQuery`, `getValidationMessages`, `listOpenModules`, `searchApps`, … |
| **Write** | **Beta** | Mutating `applyModelApiCode` lambdas (new or changed entities, screens, actions, …), plus `omlMerge`, `omlReset`, `refreshReferences`, `addDependency`, `omlPublish` and `omlClone`. |

The write capabilities above are Beta Features. OutSystems provides Beta Features to collect customer feedback on non-final capabilities. A Beta Feature can change significantly, including through breaking changes, or OutSystems can discontinue it. For the terms that apply, refer to the [OutSystems Beta Features Agreement](https://www.outsystems.com/legal/beta-features-agreement).

Beta write capabilities are fully usable, but their behavior may still change between Service Studio releases. By default, every change to your module is staged and reviewed through Service Studio's interactive Compare-and-Merge window before anything is accepted into it. `omlClone` leaves your module as it is: it opens the copy as a new module that isn't saved or published.

## What you can do

**Understand your estate (GA)** — with zero risk. Just ask your agent:

- **Understand an application** — "Walk me through what this module does and how it's structured."
- **Map dependencies** — "What does this module depend on, and what breaks if I change this action?"
- **Generate documentation** — onboarding guides and process flows for the module open in Service Studio.
- **Surface risk** — flag security, performance, and compliance concerns.
- **Baseline quality** — find dead code and gaps in test coverage.

**Evolve your estate (Beta)** — bounded Model API writes, such as new entities, screens and actions, reviewed through Service Studio's Compare-and-Merge window before anything is accepted.

## What's in this repository

This repo distributes the OutSystems 11 MCP skill — it teaches your agent how to read and evolve the OutSystems 11 module open in Service Studio.

| Layer | Cross-tool standard? | In this repo |
| --- | --- | --- |
| **Skill / knowledge base** | ◑ `SKILL.md` format — shared by Claude Code, Antigravity, Kiro, Codex and Cursor | [`servicestudio-mcp-oml/`](servicestudio-mcp-oml/) — start with `SKILL.md` |
| **Agent instructions** | ✅ `AGENTS.md` — cross-tool standard, read by Copilot, Antigravity, Kiro, Cursor, Codex… and Claude Code | `AGENTS.md`, plus `.github/copilot-instructions.md` for Copilot |
| **MCP client config** | ✗ no standard — every client's file location and schema differ | committed where the client reads from the repo; samples in [`mcp/`](mcp/) where it reads from your home directory |

```
outsystems11-mcp/
├─ servicestudio-mcp-oml/        # the skill: SKILL.md + reference/ + examples/ + docs/
│  └─ reference/mcp-design-choices.md  # MCP host design choices & caveats worth knowing before you use the Service Studio MCP
├─ AGENTS.md                     # cross-tool agent instructions (the contract, condensed)
├─ CLAUDE.md                     # Claude Code's native instructions file
├─ ARCHITECTURE.md               # system boundary + the tenets governing skill content
├─ CONTRIBUTING.md               # how to change this repo
├─ .github/
│  ├─ copilot-instructions.md    # Copilot always-on instructions
│  ├─ chatmodes/                 # VS Code Copilot chat mode
│  └─ prompts/                   # VS Code Copilot /oml-edit prompt
├─ .mcp.json                     # committed MCP config (Claude Code, in-repo)
├─ .claude/settings.json         # pre-approves the servicestudio MCP server
├─ .vscode/mcp.json              # committed MCP config (Copilot in VS Code)
├─ .kiro/settings/mcp.json       # committed MCP config (Kiro, in-repo)
├─ .cursor/mcp.json              # committed MCP config (Cursor, in-repo)
├─ mcp/                          # MCP config samples for home-directory clients
│  ├─ antigravity.mcp_config.json
│  ├─ copilot-cli.mcp-config.json
│  └─ codex.config.toml
├─ scripts/                      # install.sh / install.ps1 — installs the skill for Claude Code
└─ setup-docs/                   # per-tool setup guides
```

## Getting started (Claude Code scenario)

### 1. Install Service Studio

The MCP server your agent connects to is **embedded in Service Studio** — the skill on its own has nothing to talk to without it. Install or update to **Service Studio 11.55.91 or later**; the MCP server ships in the standard release, with no separate build or activation required.

### 2. Start the MCP server in Service Studio

The MCP server is embedded in Service Studio, but it does **not** start automatically — you start it per session, from the module you want to work on:

1. Open the module in Service Studio.
2. Go to **Edit > MCP Server**.
3. Confirm the **MCP server port** (default `41820`) and click **Start MCP Server**.

The dialog then shows the **MCP server URL**, with a **Copy** button. Use that URL in the command in step 3 below. The default is `http://127.0.0.1:41820/mcp`; adjust the port if you changed it.

### 3. Register the MCP server

Before you open Claude Code and add the skill, register the Service Studio MCP server so your agent knows where to reach it. In a terminal, run this command, using the MCP server URL from step 2:

```
claude mcp add --transport http servicestudio http://127.0.0.1:41820/mcp --scope user
```

This registers an HTTP MCP server named `servicestudio`, across every project and directory, pointing at the local endpoint exposed by Service Studio. Service Studio must be running with a module open **and its MCP server started** (step 2) for the connection to succeed.

> This is what you want for everyday use: the skill installs globally, so you'll be running Claude Code from your own projects. If you are working **inside this repository** instead, you can skip the command — the committed `.mcp.json` already declares the same server and `.claude/settings.json` pre-approves it.

### 4. Add the skill to Claude Code

Clone this repository and run the installer for your platform. It copies `servicestudio-mcp-oml/` into your Claude Code skills directory (`%USERPROFILE%\.claude\skills\` on Windows, or` ~/.claude/skills/` on macOS/Linux), overwriting any existing copy. Re-run the same command any time to update to the latest version. If your Service Studio is newer than your copy of the skill, your agent offers to update it for you: see [Service Studio and skill versions](#service-studio-and-skill-versions).

```
git clone https://github.com/OutSystems/outsystems11-mcp.git
cd outsystems11-mcp
```

**macOS / Linux / Git Bash on Windows**

```
bash scripts/install.sh
```

**Windows PowerShell**

```
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Start a new Claude Code session afterward so the skill loads.

> Using a different agent? See [Using other coding agents](#using-other-coding-agents) — steps 1, 2 and 5 still apply, only the skill install and MCP registration differ.

### 5. Authorize Service Studio

Open the module you want to work on. The first time your agent issues a command, Service Studio shows an access prompt — approve it to establish the trust handshake between your agent and Service Studio.

If the connection between Claude and Service Studio isn't working, try running `/mcp reconnect servicestudio` in your Claude Code session.

### 6. Verify

Start a new Claude Code session, with a Reactive module open in Service Studio, and ask:

> Summarize the module open in Service Studio.

If you get a summary back, you're ready.

> **Good to know:** your coding agent reaches its model over the network. Everything else — the MCP server and your application model — runs locally in your environment.

## Service Studio and skill versions

Service Studio's MCP server has a **contract number**, which goes up whenever this skill has to change to keep up with it. When your agent connects, the server tells it its contract number and where to get this skill. If your copy of the skill is written for an older contract, the agent tells you and offers to install the latest; it installs it only if you agree. To do it yourself in Claude Code, re-run [step 4](#4-add-the-skill-to-claude-code). On any other agent, follow its setup guide in [Using other coding agents](#using-other-coding-agents) again, adapter files included: the install scripts only update Claude Code.

| MCP contract | First Service Studio version |
| --- | --- |
| 1 | 11.55.91 |
| 2 | 11.55.99 |
| 3 | The next Service Studio release (version added once it ships) |
| 4 | A later Service Studio release (version added once it ships) |
| 5 | 11.55.102 |
| 6 | A later Service Studio release (version added once it ships) |

Your Service Studio's MCP server names its contract when your agent connects. One that names none speaks contract 1.

The latest skill is written for the newest contract, and still works with older Service Studio releases: it carries notes for each older contract.

## Using other coding agents

Claude Code is the optimized path, and the steps above describe it. The same skill and the same MCP server work with other MCP-compatible agents — each just reads its instructions and its MCP config from a different place:

| Tool | Instructions | MCP config | Setup guide |
| --- | --- | --- | --- |
| **Copilot CLI** (`copilot`) | `AGENTS.md` (auto, from the repo root) | `~/.copilot/mcp-config.json` — sample in [`mcp/`](mcp/) | [setup-docs/copilot-cli.md](setup-docs/copilot-cli.md) |
| **Copilot in VS Code** | `.github/copilot-instructions.md` + chat mode | `.vscode/mcp.json` (committed — nothing to install) | [setup-docs/copilot-vscode.md](setup-docs/copilot-vscode.md) |
| **Antigravity** (`agy`) | skill in `~/.gemini/skills/` or `AGENTS.md` | `~/.gemini/config/mcp_config.json` — sample in [`mcp/`](mcp/) | [setup-docs/antigravity.md](setup-docs/antigravity.md) |
| **Kiro** (`kiro-cli`) | skill in `~/.kiro/skills/` or `AGENTS.md` | `.kiro/settings/mcp.json` (committed — nothing to install) | [setup-docs/kiro.md](setup-docs/kiro.md) |
| **Codex CLI** | skill in `.agents/skills/` or `~/.codex/skills/`, or `AGENTS.md` | `~/.codex/config.toml` — sample in [`mcp/`](mcp/) | [setup-docs/codex.md](setup-docs/codex.md) |
| **Cursor** | skill in `.cursor/skills/` or `.agents/skills/`, or `AGENTS.md` | `.cursor/mcp.json` (committed — nothing to install) | [setup-docs/cursor.md](setup-docs/cursor.md) |

Steps 1, 2 and 5 of Getting started apply to every tool — you still need Service Studio 11.55.91 or later, its MCP server started, and the first-connection approval in Service Studio. Only the skill install and the MCP registration differ. Note that `scripts/install.sh` / `install.ps1` install for **Claude Code only**, so the other tools are a manual copy; each guide above has the exact commands.
