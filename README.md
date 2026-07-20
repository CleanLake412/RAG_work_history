# RAG_work_history

日本語 / English bilingual README.

---

## 日本語

過去の業務履歴（Markdown/TXTメモ、Gitログ、Chatworkのやり取り、メール、課題管理など）を自然言語で検索できる
個人用RAGシステムの一部品です。本システムは3つのコンポーネントに分かれており、本リポジトリは**①検索対象データの
収集ツール**と**②Vector DB構築ツール**の2つを担当します（元々は別リポジトリでしたが、統合しました）。

1. **① 検索対象データの収集ツール — `app/collector/`。** 生データを収集し、構造化してSQLite3データベースに
   保存する。
2. **② Vector DB構築ツール — `app/vector/`。** ①のDBから新規/更新レコードを増分で読み取り、ローカルの
   Chromaベクトルインデックスを構築する。動作確認用の最小限のQA CLI（`app/vector/ask.py`）も同梱。
3. ③ お問い合わせツール（本格UI） — 未実装・本リポジトリの対象外。将来的に別リポジトリとして作る想定。

### 現在の実装状況

Python 3.11。`app.collector`側はサブツール2（Chatwork）、サブツール3（Backlog）、メインオーケストレーター
ツールが実装済み（サブツール1のフォルダ・スキャンは未実装）。`app.vector`側は差分インジェストとQA CLIが実装済み。
テストスイートはまだありません。

### セットアップ

```bash
pip install -r requirements.txt
cp .env.example .env   # APIキーなどを設定
```

### 使い方

```bash
# --- app.collector: 生データをSQLite3に収集 ---

# メインツール: config/targets.json に列挙された全対象を実行
python -m app.collector.main
# python -m app.collector.main --targets-file config/targets.json --db-path data/collector.db

# サブツールを単体で実行（Chatwork）
python -m app.collector.collectors.chatwork --room-id <ROOM_ID> --client <CLIENT> --project-id <PROJECT_ID>

# サブツールを単体で実行（Backlog）
python -m app.collector.collectors.backlog --project-id <PROJECT_ID_OR_KEY> --client <CLIENT>

# --- app.vector: 収集済みデータをベクトル化し質問応答 ---

# コレクターのSQLite DBから新規/更新文書をローカルのChromaベクトルストアに埋め込む
python -m app.vector.ingest
# python -m app.vector.ingest --dry-run     # チャンク数のみ確認（OpenAI/Chroma呼び出しなし）
# python -m app.vector.ingest --reset       # ゼロから再構築

# ベクトルストアに対して質問する（回答＋出典）
python -m app.vector.ask "質問文"
python -m app.vector.ask            # 対話ループ
```

> Windowsのcp932コンソールでは日本語出力が文字化けして見える場合がありますが、これは端末エンコーディングの
> 問題であり、コードの不具合ではありません（出力自体はUTF-8。UTF-8対応の端末や `PYTHONIOENCODING=utf-8` を
> 使用してください）。

### アーキテクチャの要点

- **メインツールはワンショットのバッチ処理**（`app/collector/main.py`）。外部スケジューラ（タスクスケジューラ/
  cron）から1〜5分間隔などで定期的に起動される前提で、対象ごとの`"schedule"`（cron式）を満たしたときだけ実際に
  収集する。`{db_path}.lock` によるOSレベルの多重起動防止つき。
- **`app.vector`はSQLiteの`mode=ro`で①のDBを読み取り専用オープン**し、誤って書き込むコードが混入しても
  ドライバレベルでエラーになる設計。`id`ではなく`ingested_at`のウォーターマークで増分同期する理由は
  [.claude/NOTES.md](.claude/NOTES.md) を参照。
- 詳細な設計判断は [CLAUDE.md](CLAUDE.md) にまとめています。

---

## English

This is a personal RAG system for querying past work history (Markdown/TXT notes, Git logs, Chatwork exports,
email, issue trackers, etc.) via natural language. The full system is split into three components; this
repository covers **① the source data collection tool** and **② the Vector DB build tool** (originally two
separate repositories, now merged into one).

1. **① Source data collection tool — `app/collector/`.** Scans/collects raw source data and stores it,
   structured, into a SQLite3 database.
2. **② Vector DB build tool — `app/vector/`.** Reads newly collected/updated rows from ①'s DB incrementally and
   builds a local Chroma vector index. Also ships a minimal QA CLI (`app/vector/ask.py`) as a smoke-test
   companion.
3. ③ Question-answering UI — not yet built, out of scope for this repo. Planned as a separate future repo.

### Project status

Python 3.11. `app.collector`: sub-tools 2 (Chatwork), 3 (Backlog), and the main orchestrator tool are
implemented (sub-tool 1, folder scan, is not yet built). `app.vector`: differential ingest and the QA CLI are
fully implemented. No test suite exists yet for either.

### Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # fill in API keys etc.
```

### Usage

```bash
# --- app.collector: collect raw source data into SQLite3 ---

# Main tool: runs every target listed in config/targets.json through the matching sub-tool
python -m app.collector.main
# python -m app.collector.main --targets-file config/targets.json --db-path data/collector.db

# Run a sub-tool directly against a single target (Chatwork)
python -m app.collector.collectors.chatwork --room-id <ROOM_ID> --client <CLIENT> --project-id <PROJECT_ID>

# Run a sub-tool directly against a single target (Backlog)
python -m app.collector.collectors.backlog --project-id <PROJECT_ID_OR_KEY> --client <CLIENT>

# --- app.vector: embed collected data and answer questions against it ---

# Embed new/updated documents from the collector's SQLite DB into the local Chroma vector store
python -m app.vector.ingest
# python -m app.vector.ingest --dry-run     # chunk counts only, no OpenAI/Chroma calls
# python -m app.vector.ingest --reset       # wipe and rebuild from scratch

# Ask a question against the vector store (answer + explicit source citations)
python -m app.vector.ask "question text"
python -m app.vector.ask            # interactive loop
```

> Windows consoles using the cp932 codepage will mis-render Japanese output as mojibake; this is a terminal
> encoding issue, not a code bug (output is UTF-8; use a UTF-8 terminal or `PYTHONIOENCODING=utf-8`).

### Architecture highlights

- **The main tool is a one-shot batch** (`app/collector/main.py`), meant to be invoked frequently by an
  external scheduler (Task Scheduler / cron); each target only actually collects when its own `"schedule"`
  (cron expression) is due. Overlap prevention via an OS-level `filelock` on `{db_path}.lock`.
- **`app.vector` opens ①'s DB read-only** (SQLite `mode=ro`), so an accidental write raises instead of
  corrupting the collector's data. It syncs incrementally via an `ingested_at` watermark rather than `id` —
  see [.claude/NOTES.md](.claude/NOTES.md) for why.
- See [CLAUDE.md](CLAUDE.md) for the complete architecture writeup.
