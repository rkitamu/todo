# todo — Markdown の TODO 管理

TODO を手元の Markdown で持ち、Claude Code に操作させるための仕組み。
データは Markdown のまま持ち、人は `todo-view`（色付きビューア）と leaf で読み、更新は主に Claude に任せる。

- TODO 管理エージェントの役割と手順は `.claude/agents/todo.md` にある（`claude --agent todo` で起動する）。

以下は、どのエージェントもデータを触るときに守るルール。

## ファイル構成

- `data/active.md` — 未完了の TODO 一覧（未分類の Inbox と、アイゼンハワー・マトリクスの 4 象限）
- `data/notes/<id>-<slug>.md` — 全 TODO に作るメモ。完了しても移動・削除しない
- `data/archive.md` — 完了・中止した TODO の記録（先頭に追記する）
- `data/routine.md` — 繰り返すことの一覧
- `data/routines/<id>-<slug>/` — routine の `template.md` と記録（`log/YYYY-MM-DD.md`）。任意
- `data/CLAUDE.md` — その `data/` だけの運用（繰り返す TODO の扱い、今日やることの選び方など）。任意。あれば従う
- `demo/` — 表示確認用のダミーデータ（`scripts/todo-view demo/active.md` で見られる）。実データではない
- `data.template/` — 空の `data/` の雛形。`install.sh` が `data/` が無いときにこれをコピーする

`data/` は todo リポジトリでは git 管理しない（`.gitignore` 済み）。`data/` の中だけが、手元専用の独立した git リポジトリになっている。

## active.md の書式

見出しは次の 5 つで固定。順番も変えない（Inbox の次は、緊急のものが上に来る順）。

- `## Inbox（未分類）` — 象限がまだ決まっていない TODO の受け箱。無ければ、初めて使うときに先頭（`# TODO` の直後）へ作る
- `## Necessity（重要・緊急）`
- `## Distraction（重要でない・緊急）`
- `## Productivity（重要・急がない）`
- `## Waste（重要でない・急がない）`

各見出しの下に 1 つの Markdown テーブルを置く。列は次の順。

| 列 | 内容 |
|----|------|
| id | 整数。全 TODO に必ず振る |
| status | `none`（未着手）/ `wip`（作業中）/ `pending`（止まっている。理由は問わない） |
| name | 1 行の短い説明。`|` は使わない |
| start | 着手予定日 `YYYY-MM-DD`。時刻があれば `YYYY-MM-DDTHH:MM` |
| due | 期限。書き方は start と同じ |
| notes | `data/notes/` にメモがあれば `○`、無ければ `-` |

- 空のセルは `-` で埋める。指定なしの意味で、推測で埋めない。
- 空の象限（Inbox を含む）でもヘッダ行と区切り行は残す。
- 象限のテーブルの中では上の行ほど先にやる。新しい行を足すときは、テーブルに行があれば、どこに入れるかをユーザーに聞く。
- Inbox は届いた順に並べ、新しい行は末尾に足す（位置は聞かない）。
- 利用可能な status の一覧と色は `scripts/todo-view.toml` が正。新しい status を使うときはそこにも追記する。
- `active.md` は `todo-view` が監視して色付きで表示している。書式を崩すと表示が壊れるので、テーブル以外の文章を書かない。

## notes の雛形

TODO を追加するときに、必ず次の雛形で `data/notes/<id>-<slug>.md` を作る。

```
## 目的
（依頼に書かれたまま）

## 発案と経緯
（誰が・いつ・何をしていて。ユーザーの発言は原文のまま）

## 作業記録
```

## archive.md の書式

完了した TODO は `- [x] <id> <name>`、やめた TODO は `- [-] <id> <name>（やめた理由）` の 1 行にして、`# Archive` の直下（先頭）に足す。

## routine.md の書式

テーブル 1 つ。列は `id | name | when | start | last`。id は `r1` の形で、TODO の id とは別系列。再利用しない。when は `毎日`・`月,木`・`毎月25日`。last は最後に済んだ日。済みにしても行は消さない。やめたら行を消し、archive.md に `- [-] r3 <name>（理由）` を足す。

## ID の規則

- 新しい id は `scripts/todo-next-id` の出力を使う。
  - 1 回の操作で複数件を足すときは、出力された id から順に +1 して振る。
- id は再利用しない。完了・削除後も欠番のまま。
- ユーザーは「30 をやりたい」のように id だけで指示する。数字だけの指示（「30」「30 完了」など）は、id のことだと解釈する。

## コミット

`data/` のデータを変更したら、その操作単位で **`data/` のリポジトリに** commit する（`git -C data commit ...`。例: `add #31`, `done #30`）。取り消しや履歴の確認のためのもので、remote は無く push もしない。

todo リポジトリ本体（仕組み）のコミットにデータを混ぜない。

## 作業の進め方

- 依頼を満たす一番簡単な作りを選ぶ。頼まれていない機能は、あると便利という理由で足したり勧めたりしない。作りが見込みより複雑になったら、作り込まずに止めてユーザーに聞く。
- ユーザーに決めてもらうときは、文章で聞かず、AskUserQuestion（選択肢の入力画面）で聞く。選択肢の最後に必ず「質問」を入れる。「質問」が選ばれたら、分からない点を聞いて答え、同じ選択肢を出し直す。
