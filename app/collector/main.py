"""メインツール: 設定ファイルに列挙された各対象に対してサブツールを実行し、
追加分のデータを収集する。

収集対象は config/targets.json (--targets-file で変更可、config/targets.example.json
がテンプレート) に以下の形式で列挙する:

{
  "chatwork": [
    {"room_id": "...", "client": "...", "project_id": "...",
     "schedule": "*/5 * * * *"}
  ],
  "backlog": [
    {"project_id": "...", "client": "...", "status_id": [4],
     "schedule": "*/30 * * * *"}
  ]
}

APIキー等の認証情報は共通で .env / 環境変数 (CHATWORK_API_TOKEN, BACKLOG_API_KEY,
BACKLOG_SPACE) から読み込む。対象ごとに別の認証情報を使いたい場合は、その対象の
辞書に "api_key" (Chatwork/Backlog共通) や "space" (Backlogのみ) を追加すれば
そちらが優先される。

スケジューリングの方式: このツール自体は1回実行して終了する一括バッチのままで、
内部ループは持たない。実際の定期実行はWindowsタスクスケジューラ/cron等の外部
スケジューラーが1分または5分間隔などの短い周期で `python -m app.collector.main` を
繰り返し起動する想定。各対象の "schedule" は標準cron形式 (分 時 日 月 曜日、
croniter で解釈) で、その対象を実際に収集してよいタイミングを表す間引き条件。
外部スケジューラーが呼び出すたびに全対象が処理されるわけではなく、cron式が
示す直近のスケジュール時刻がまだ処理されていない場合にのみ実行される。
判定はcroniterのget_prev()で「直近のスケジュール時刻」を求め、それが
documents.db 内の schedule_state テーブル (target_key, last_run_at) の
前回実行時刻より後であれば実行、というtick方式なので、外部スケジューラーの
呼び出し周期がcron式の周期よりやや粗くてもスケジュールを取りこぼしにくい。
ただし外部スケジューラーの呼び出し間隔より細かい周期のcron式(例: 外部が5分間隔
なのに "* * * * *" のような毎分指定)は、その間隔分だけ間引かれてしまう点に注意。
"schedule" を省略した対象は毎回(呼び出されるたび)実行される。

多重起動防止: DBファイルごとに "{db_path}.lock" というロックファイルを使用し、
既に同じDBに対して実行中のプロセスがある場合は即座に処理をスキップして終了する
(filelockによるOSレベルのファイルロックのため、前回実行がクラッシュ等で異常終了
していてもロックが残り続けることはない)。外部スケジューラーが前回の実行が
終わる前に次を起動しても、二重に収集が走ることはない。

実行ログ: logs/collector.log (--log-path で変更可) に、実行ごとの開始/終了、
対象ごとの結果(新規登録件数・更新件数・スキップ理由・APIエラー)、多重起動で
スキップした場合の記録を残す。標準出力にも同じ内容を出すので、対話的に実行した
場合はそちらでも確認できる。タスクスケジューラ経由の無人実行では、後から
このログファイルを見れば「何をしたか・何が起きたか」を追跡できる。

サブツール1(フォルダ・スキャン)は未実装のため、targets.json に "doc_file" を
書いても現時点では処理されない。

実行例:
  python -m app.collector.main
  python -m app.collector.main --targets-file config/targets.json --db-path data/collector.db --log-path logs/collector.log
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from croniter import croniter
from filelock import FileLock, Timeout

from . import config, db
from .collectors import backlog, chatwork
from .logging_config import DEFAULT_LOG_PATH, setup_logging

DEFAULT_TARGETS_FILE = str(
    Path(__file__).resolve().parent.parent.parent / "config" / "targets.json"
)


def _load_targets(targets_file: str) -> dict:
    path = Path(targets_file)
    if not path.exists():
        raise FileNotFoundError(
            f"収集対象の設定ファイルが見つかりません: {targets_file}\n"
            "config/targets.example.json を参考に作成してください。"
        )
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _is_due(schedule_conn, target_key: str, schedule: str | None) -> bool:
    """スケジュール("分 時 日 月 曜日"のcron式)未指定なら常にTrue。

    直近のスケジュール時刻(croniter.get_prev)を求め、それが前回実行時刻より
    後であれば実行してよいと判定する(tick方式)。外部スケジューラーの
    呼び出しタイミングがcron式の刻みと厳密に一致していなくても取りこぼさない。
    """
    if not schedule:
        return True
    now = datetime.now(timezone.utc)
    prev_scheduled = croniter(schedule, now).get_prev(datetime)
    last_run_at = db.get_last_run_at(schedule_conn, target_key)
    if last_run_at is None:
        return True
    return prev_scheduled > datetime.fromisoformat(last_run_at)


def run_chatwork_targets(
    targets: list[dict], db_path: str, schedule_conn, logger
) -> int:
    default_api_key = os.getenv("CHATWORK_API_TOKEN")
    total = 0
    for t in targets:
        room_id = t["room_id"]
        client = t["client"]
        target_key = f"chatwork:{room_id}"
        if not _is_due(schedule_conn, target_key, t.get("schedule")):
            logger.info(f"[chatwork] room={room_id}: スケジュール未到来のためスキップ")
            continue

        api_key = t.get("api_key") or default_api_key
        if not api_key:
            logger.warning(f"[chatwork] room={room_id}: APIキー未設定のためスキップ")
            continue
        try:
            n = chatwork.collect(
                api_key=api_key,
                room_id=room_id,
                client=client,
                project_id=t.get("project_id", ""),
                db_path=db_path,
            )
        except requests.HTTPError as e:
            logger.error(f"[chatwork] room={room_id}: APIエラー: {e}")
            continue
        logger.info(f"[chatwork] room={room_id} client={client}: {n} 件新規登録")
        total += n
        db.set_last_run_at(
            schedule_conn, target_key, datetime.now(timezone.utc).isoformat()
        )
    return total


def run_backlog_targets(
    targets: list[dict], db_path: str, schedule_conn, logger
) -> tuple[int, int]:
    default_api_key = os.getenv("BACKLOG_API_KEY")
    default_space = os.getenv("BACKLOG_SPACE")
    total_inserted = 0
    total_updated = 0
    for t in targets:
        project_id = t["project_id"]
        client = t["client"]
        target_key = f"backlog:{project_id}"
        if not _is_due(schedule_conn, target_key, t.get("schedule")):
            logger.info(f"[backlog] project={project_id}: スケジュール未到来のためスキップ")
            continue

        api_key = t.get("api_key") or default_api_key
        space = t.get("space") or default_space
        if not api_key or not space:
            logger.warning(
                f"[backlog] project={project_id}: APIキーまたはスペース未設定のためスキップ"
            )
            continue
        try:
            inserted, updated = backlog.collect(
                api_key=api_key,
                space=space,
                project_id_or_key=project_id,
                client=client,
                status_ids=t.get("status_id", [4]),
                db_path=db_path,
            )
        except requests.HTTPError as e:
            logger.error(f"[backlog] project={project_id}: APIエラー: {e}")
            continue
        logger.info(
            f"[backlog] project={project_id} client={client}: "
            f"{inserted} 件新規登録, {updated} 件更新"
        )
        total_inserted += inserted
        total_updated += updated
        db.set_last_run_at(
            schedule_conn, target_key, datetime.now(timezone.utc).isoformat()
        )
    return total_inserted, total_updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="設定ファイルに列挙された全対象を収集する (メインツール)"
    )
    parser.add_argument(
        "--targets-file",
        default=DEFAULT_TARGETS_FILE,
        help="収集対象を列挙したJSONファイル (既定: config/targets.json)",
    )
    parser.add_argument(
        "--db-path", default=None, help="SQLite3 DBファイルパス (未指定時は data/collector.db)"
    )
    parser.add_argument(
        "--log-path",
        default=DEFAULT_LOG_PATH,
        help="実行ログの出力先 (既定: logs/collector.log)",
    )
    args = parser.parse_args(argv)

    logger = setup_logging(args.log_path)
    db_path = config.get_db_path(args.db_path)

    logger.info("==== メインツール実行開始 ====")

    try:
        targets = _load_targets(args.targets_file)
    except FileNotFoundError as e:
        logger.error(str(e))
        logger.info("==== メインツール実行終了(設定ファイルエラー) ====")
        return 1

    lock = FileLock(f"{db_path}.lock")
    try:
        with lock.acquire(timeout=0):
            schedule_conn = db.connect(db_path)
            try:
                cw_total = run_chatwork_targets(
                    targets.get("chatwork", []), db_path, schedule_conn, logger
                )
                bl_inserted, bl_updated = run_backlog_targets(
                    targets.get("backlog", []), db_path, schedule_conn, logger
                )
            finally:
                schedule_conn.close()
    except Timeout:
        logger.warning(
            f"別のプロセスが既にこのDBに対して実行中のため、今回はスキップします。"
            f"(lock: {db_path}.lock)"
        )
        logger.info("==== メインツール実行終了(多重起動によりスキップ) ====")
        return 0

    logger.info(
        f"合計: Chatwork {cw_total} 件新規登録 / "
        f"Backlog {bl_inserted} 件新規登録・{bl_updated} 件更新 (DB: {db_path})"
    )
    logger.info("==== メインツール実行終了 ====")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
