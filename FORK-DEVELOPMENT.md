# フォークの開発メモ

このファイルは [keisuke-ota-adc/outsystems11-mcp](https://github.com/keisuke-ota-adc/outsystems11-mcp) を開発する人のためのメモです。使い方は README の「このフォークについて」にあります。

## ブランチのルール

| ブランチ | 中身 | 用途 |
|---|---|---|
| `main` | 本家の `main` に、このフォークの修正とフォーク専用のファイルを足したもの | フォーク用のインストーラーが取得する。社内に配るのはこのブランチ |
| `fix/*` | 本家の `main` から切った修正だけ | 本家に PR を出す候補。フォーク専用のファイルを入れない |
| `feat/*` | 試作 | 確かめてから `main` にマージする |

フォーク専用のファイルは次のとおりです。本家に出す `fix/*` のブランチにはこれらを入れません。

- `scripts/install-fork.ps1`、`scripts/install-fork.sh`
- 整列の機能のスキル `tidy-action-flow/`（フォーク用のインストーラーが本家のスキルと一緒に入れる）
- 切り出しの提案のスキル `refactor-action-flow/`（同じく、フォーク用のインストーラーが入れる）
- アクション名の提案のスキル `rename-actions/`（同じく、フォーク用のインストーラーが入れる）
- README の冒頭の「このフォークについて」の節
- `servicestudio-mcp-oml/SKILL.md` の「Fork note」の段落
- このファイル（`FORK-DEVELOPMENT.md`）と、`CLAUDE.md` の末尾の「Fork」の節

リモートは、`origin` がこのフォーク、`upstream` が本家（OutSystems/outsystems11-mcp）です。

## 本家の更新を取り込む

```
git fetch upstream
git switch main
git merge upstream/main
```

README の冒頭と SKILL.md の冒頭は、本家の変更とぶつかりやすい場所です。ぶつかったら、本家の変更を取り込んだうえで、フォーク専用の節を残します。本家が MCP contract を上げたときは、本家の CONTRIBUTING.md の手順に従います。

## 変更の確かめ方

このリポジトリにはテストの実行環境がありません。スキルの記述を変えたら、Service Studio の実機で確かめます。

- Service Studio で試してよいモジュールを開き、MCP サーバーを開始します。このリポジトリの `.mcp.json` に、MCP サーバーが `servicestudio` という名前で登録してあります。
- 何も保存せずに確かめるときは、ラムダの最後で例外を投げるプローブを使います（`examples/ProbeModelWithException.cs`）。プローブは作業コピーにもモジュールにも変更を残しません。
- 確かめた結果は本家の流儀に合わせて「verified 日付」と Service Studio のバージョンを本文に書き、表にまとめるときは `verification/` に置きます。
- スキルを手元の Claude Code で試すときは、`scripts/install-fork.ps1 -Source .` で入れて、Claude Code の新しいセッションを始めます。

## これまでに分かっていること

2026-12-08 に、Service Studio 11.55.100.65504（MCP contract 2）で確かめた内容です。詳しくは `verification/2026-12-08-flow-layout-overlaps.md` にあります。

- 座標を指定せずに作ったノードは Start と同じ (3196, 800) に置かれます。
- `ConnectedBelow` などの相対位置のヘルパーの間隔は 1773 です。
- `Into(connector)` は、ノードを接続線の途中に入れ、後ろのノードを下へずらします。If に使うと、元の接続先が False 側になります。
- `CreateNode<IAssignNode>("X")` の文字列は Assign の `Label` になりません。
- ラムダの途中で `return` すると、MCP サーバーが末尾に足す保存の処理が実行されず、変更がエラーも出ないまま捨てられます。
- Model API にはアクションのフローを整列する関数がありません（`ArrangeAllNodes()` は画面フロー用）。接続線の API は `Source` と `Target` だけで、線の経路は指定できません。

## 改善の候補

優先度はまだ決めていません。

### 本家への提案

- `fix/flow-layout-overlaps` の修正を、本家への PR にまとめる。本家が外部からの PR を受け付けているかは、まだ確かめていません。

### 開発のためのツール

- ラムダのファイルを Service Studio の MCP サーバーに直接送るスクリプトを作る。今は長いラムダをエージェントが手で貼り付けていて、貼り間違いの余地があります。接続の承認はこれまでどおり Service Studio でユーザーが押します。
- `effectiveness.yml` の評価を実行する。本家の評価には skill-forge プラグインが必要で、まだ一度も実行していません。

### フローの整列（`examples/TidyActionFlow.cs`）

- 適用して Service Studio で見た目を確かめたアクションは、1 件だけです。
- ノードの大きさを推定値（1500 × 560）で判定しています。Service Studio の画面で実際の大きさを測ると、判定の精度が上がります。
- Switch と For Each を含むフローには、整列の追加のルールをまだ試していません。
- 合流点に向かう斜めの線がノードの角をかすめることがあります（適用したアクションで 2 本）。
- BPT（Process）のフローは、ノードの型が違うので対象外です。
- `LayoutActionFlow.cs` と `TidyActionFlow.cs` で、配置の処理が重複しています。

### 切り出しの提案（`refactor-action-flow/`）

- ラムダはフローの事実を読むだけで、診断と候補の計算は Python（`scripts/analyze_flow.py`）が行います。Python の部分は `python -B -m unittest discover -s refactor-action-flow/tests` で、Service Studio がなくても確かめられます。
- 提案の画面は `tidy-action-flow/assets/preview.html` を使っています。このファイルを変えたら、整列のプレビューと切り出しの提案の両方を確かめます。
- 候補に点数を付ける式と、候補にする最小のノード数（4）は、このスキルで決めた値です。OutSystems の公式の目安ではありません。
- 切り出しは `assets/ExtractActions.cs` が `IObject.Copy` でノードをまとめてコピーして行います。コピーしたノードの間の線と参照は保たれます（2026-12-23 に Service Studio 11.55.102.15 で確認）。
- `act.Nodes` の並び順は、同じ編集セッションの中でも呼び出しのたびに変わります（2026-12-23 に確認）。ノードの番号はキーの順で決め、切り出しのときはキーでノードを探します。
- 式の型は、その式を持つノードがフローにつながっていないと決まりません。そのため、型を調べる仮の Assign は、範囲の前か後ろにつないでから使います。
- Extract to Action は、終わる場所が 1 つに決まらない範囲を「Make sure the ending elements have a single exit path」というエラーで断ります（2026-12-23 に 11.55.102 で確認）。MCP での切り出しには、この制約はありません。
- LoginSSO から 3 つの部分を切り出し、4 つのフローを整列してマージするまでを通しました（2026-12-23 に 11.55.102.15 で確認）。
- エラーの Message をアクションに切り出すと、整列のラムダが元の分岐をエラーの分岐だと見分けられなくなり、エラーの分岐を本線に置きました。そのため、`TidyActionFlow.cs` は呼び出し先の Client Action も 1 段だけチェックします。
- まだ確かめていないこと：切り出した後のアプリの動作、ブロックのアクションと Service Action、Aggregate や SQL を含む範囲、contract 6 のサーバー。

### アクション名の提案（`rename-actions/`）

- このスキルは名前の案を出すだけで、名前を変更する処理は未実装です。ユーザーが Service Studio で名前を変更します。
- ラムダ（`assets/InventoryActions.cs`）はモジュールを読むだけで、ルールとの照合は Python（`scripts/analyze_names.py`、`scripts/check_names.py`）が行います。Python の部分は `python -B -m unittest discover -s rename-actions/tests` で、Service Studio がなくても確かめられます。
- モジュールの習慣とみなす基準（5 個以上の名前があり、その 80% 以上が同じ形）は、このスキルで決めた値です。OutSystems の公式の目安ではありません。
- 「動詞で始める」「CRUD のアクションに決まったプレフィックスを付ける」という推奨は、公式ドキュメントのリポジトリ `OutSystems/docs-product` には見つかりませんでした（2026-12-23 に検索）。スキルは、この 2 つを公式の推奨として扱いません。
- 名前の案は、HTML の画面ではなく会話で見せて、1 件ずつ尋ねます。案は文字だけで判断でき、答えもその場で受け取れるためです。
- 68 個のアクションがある Mobile のモジュール 1 つで、アクションの一覧が `getActionNames` の結果と一致することを確かめました（2026-12-23 に Service Studio 11.55.102.15 で確認）。
- 名前を変更する処理を作る前に、アクション名を変えたとき、呼び出しノードの名前、式の `アクション名.出力`、JavaScript の `$actions.名前` がどうなるかを、実機のプローブで確かめます。
- まだ確かめていないこと：Timer、Service Action、SQL のノード、ロール、独自のエンティティを含むモジュールの読み取り。

### 重なりのチェックの強制

- 今はマージの前の重なりのチェックをエージェントがスキルの指示に従って行うだけです。チェックを強制するには、Service Studio の MCP サーバーとの間に入るプロキシの MCP サーバーか、Claude Code の hook が必要です。

### その他

- この PC の Service Studio は MCP contract 2 を報告し、スキルは contract 3 向けに書かれています。contract 3 で変わるのは Secret のサイトプロパティの扱いだけです。
- 分岐を含む複数のノードの差し込みに `Into` を使えるかは、まだ確かめていません。
