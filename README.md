# todo

TODO を Markdown で管理し、Claude Code に操作させるための仕組み。データ（`data/`）はこのリポジトリに含めない。

## 構成

```
todo/
├── CLAUDE.md              # リポジトリの思想とデータのルール
├── .claude/agents/todo.md # TODO 管理エージェントの役割（claude --agent todo）
├── .claude/hooks/todo-guard # todo エージェントのガード
├── install.sh             # data/ の用意、git フックの有効化、uv の確認
├── .githooks/             # git フック（コミットメッセージの形、main への直接コミット・push の拒否）
├── scripts/
│   ├── todo-view          # active.md の色付きビューア
│   ├── todo-notes         # notes を id の数字順に選んで leaf で開く
│   ├── todo-next-id       # 次に振る id を表示
│   ├── routine-view       # routine.md の色付きビューア
│   ├── routine-notes      # routine の template と記録を選んで leaf で開く
│   ├── routine-done       # routine を今日済みにする
│   ├── routine_lib.py     # routine-view と routine-done の共通部分
│   ├── todo-view.toml     # status / 象限 / 期限の色設定（既定値）
│   └── todo-view.local.toml # 手元だけの上書き（任意。git 管理しない）
├── contrib/herdr/todo-herdr # herdr にビューアとエージェントを並べる（任意）
├── data/                  # 実データ。このリポジトリでは管理しない（手元専用の別 git リポジトリ）
│   ├── active.md          # 未完了の TODO（Inbox と 4 象限のテーブル）
│   ├── archive.md         # 完了した TODO
│   ├── notes/             # TODO ごとの詳細メモ（NN-slug.md）
│   ├── routine.md         # 繰り返すことの一覧
│   ├── routines/          # routine の template と記録（任意）
│   └── CLAUDE.md          # この data/ だけの運用（任意）
├── data.template/         # data/ の空の雛形（install.sh が data/ を作るときに使う）
├── demo/                  # 表示確認用のダミーデータ（scripts/todo-view demo/active.md）
├── tests/                 # 単体テスト
└── LICENSE                # MIT
```

## セットアップ

前提:

- `todo-notes`・`routine-notes` を使うなら fzf と leaf が入っている
- [uv](https://docs.astral.sh/uv/) が入っている。`todo-view`・`routine-view` が必要とする次のものは、初回実行時に uv が用意する
  - Python 3.11 以上
  - rich 13 以上

```sh
git clone <this repo> todo
cd todo
./install.sh
```

- `data/` が無ければ `data.template/` から作り、手元専用の git リポジトリとして初期コミットする（既にあれば触らない）。別のマシンにデータを移すときは `data/` ごとコピーする
- `.githooks/` の git フックを有効にする（`git config core.hooksPath .githooks`。clone ごとに 1 回）
  - コミットの件名を Conventional Commits の形に限る
  - main / master への直接コミット（マージコミットを含む）と直接 push を拒否する。作業ブランチでコミットし、PR で main へ入れる
- uv が見つからなければ警告する
- 再実行してもよい
- `scripts/` のコマンドは PATH に置かない。複数の環境に clone しても混ざらないよう、リポジトリのディレクトリから `scripts/todo-view` のような相対パスで実行する

## 使い方

### ビューア

```sh
scripts/todo-view                   # data/active.md を監視して表示
scripts/todo-view path/to/active.md # 別のファイルを表示
scripts/todo-view --once            # 1 回だけ描画して終了
```

- Inbox（未分類）を先頭に表示する。溜まると（既定は 5 件以上）見出しと上端の件数が目立つ色になる
- `q` / `Ctrl-C` で終了、`r` で再描画
- 画面に収まらないときはスクロールできる: `j`/`k`・`↑`/`↓`（1 行）、`Space`/`b`・`PgDn`/`PgUp`（1 画面）、`g`/`G`（先頭/末尾）。端末が対応していればマウスホイールも効く
- `Ctrl-E` で `$VISUAL` / `$EDITOR` を開いて active.md を編集（herdr 上では編集中だけペインを最大化）
- active.md・notes/・`todo-view.toml` の変更を検知して自動で再描画する
- 色や status の種類は `scripts/todo-view.toml` で変えられる（書き方はファイル内のコメントを参照）。手元だけ変えたいときは、変えたい値だけを `scripts/todo-view.local.toml`（git 管理しない）に書くと上に重なる

### notes のピッカー

```sh
scripts/todo-notes                # data/notes を id の数字順に並べて選ぶ
scripts/todo-notes demo/notes     # 別の notes ディレクトリ
```

- 文字を打つと id でもタイトルでも絞り込める（`18` と打てば #18 が先頭に来る）。Enter で開く、Ctrl-R で再読み込み、Ctrl-P でプレビューの切替、Esc で終了
- 選んだ note は `leaf --watch` で開き、`q` で閉じると一覧に戻る。herdr 上ではマウスキャプチャを自動で切る
- fzf と leaf が必要

### routine（繰り返すこと）

`data/routine.md` に 1 行 1 件で書く。

```markdown
# Routine

| id | name | when | start | last |
|----|------|------|-------|------|
| r1 | 植物に水をやる | 毎日 | 2026-11-01 | - |
| r2 | ゴミを出す | 月,木 | - | - |
| r3 | 家賃を振り込む | 毎月31日 | - | - |
```

- `when` は `毎日`・曜日（`月,木`）・`毎月25日`。その月に無い日は月末になる
- `last` は最後に済んだ日。予定日を過ぎて済んでいなければ、何日超過しているかが出る

```sh
scripts/routine-view                  # 今日の分 → 超過 → それ以外の順に表示（操作は todo-view と同じ）
scripts/routine-view demo/routine.md  # 別のファイルを表示
scripts/routine-view --once           # 1 回だけ描画して終了
scripts/routine-done r1               # 今日済みにする
scripts/routine-notes                 # template と記録を選んで開く（操作は todo-notes と同じ）
```

- 記録を残したい routine には `data/routines/<id>-<slug>/template.md`（例: `r1-water-plants/template.md`）を置く。済みにするたびに、template から `log/YYYY-MM-DD.md` ができる。記録は新しい 30 件が残る

### エージェント

```sh
claude --agent todo   # リポジトリのディレクトリで起動する
```

- todo エージェントは `data/` の外を変更しない（変更しようとすると止まる）

役割は `.claude/agents/todo.md`、データのルールは `CLAUDE.md` にある。TODO を追加・更新・アーカイブする。「30 をやりたい」のように id で指示できる。

- 象限を言わずに足した TODO は、確認なしで Inbox（未分類）の末尾に入る。象限や期限を添えれば、その場所に入る
- 「r1 完了」で routine を今日済みにする
- 「Inbox を分類して」と頼むと、項目ごとの象限・位置・start/due の案がまとめて出る。まとめて OK するか、直したい項目だけ伝える

新しい TODO の id は `scripts/todo-next-id` が払い出す（エージェントが TODO を足すときに使う）。

### herdr で並べる（任意）

```sh
contrib/herdr/todo-herdr
```

[herdr](https://herdr.dev) に `todo` ワークスペースを作り、ToDo タブにビューアとエージェント、Routine タブに routine の一覧と記録を並べる。herdr と jq が必要。

## テスト

```sh
python3 -m unittest discover -s tests
```
