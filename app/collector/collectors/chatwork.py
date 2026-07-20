"""サブツール2: Chatwork会話履歴の収集。

入力: APIキー、Channel(Room) ID、クライアント名、プロジェクトID
指定のチャンネルの会話履歴を取得し、documents テーブルに
source_type="chatwork" として記録する。

制約: Chatwork API v2 の GET /rooms/{room_id}/messages は、あるメッセージID
より過去へ遡るページングをサポートしていない。force=1 を指定しても
「未読メッセージ + 直近最大100件」が返るだけで、それ以前の全履歴を一度に
取得することはできない。そのためこのツールは一度の実行で全履歴を取り切る
のではなく、定期的に実行し続けることで差分を蓄積していく運用を想定する。
"""
import argparse
import os
import sys
from datetime import datetime, timezone

import requests

from .. import config, db

API_BASE = "https://api.chatwork.com/v2"


def fetch_messages(api_key: str, room_id: str, force: bool = True) -> list[dict]:
    resp = requests.get(
        f"{API_BASE}/rooms/{room_id}/messages",
        headers={"X-ChatWorkToken": api_key},
        params={"force": 1 if force else 0},
        timeout=30,
    )
    resp.raise_for_status()
    if resp.status_code == 204 or not resp.text:
        return []
    return resp.json()


def collect(
    *, api_key: str, room_id: str, client: str, project_id: str, db_path: str
) -> int:
    conn = db.connect(db_path)
    messages = fetch_messages(api_key, room_id, force=True)
    ingested_at = datetime.now(timezone.utc).isoformat()

    inserted = 0
    for msg in messages:
        message_id = str(msg["message_id"])
        account = msg.get("account", {})
        occurred_at = datetime.fromtimestamp(
            msg["send_time"], tz=timezone.utc
        ).isoformat()
        added = db.insert_document(
            conn,
            source_type="chatwork",
            client=client,
            project_id=project_id,
            external_id=f"{room_id}:{message_id}",
            source_path=f"chatwork://room/{room_id}/message/{message_id}",
            content=msg.get("body", ""),
            occurred_at=occurred_at,
            extra={
                "room_id": room_id,
                "message_id": message_id,
                "account_id": account.get("account_id"),
                "account_name": account.get("name"),
            },
            ingested_at=ingested_at,
        )
        if added:
            inserted += 1

    conn.commit()
    conn.close()
    return inserted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Chatwork会話履歴をSQLite3に収集する (サブツール2)"
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Chatwork APIキー (未指定時は環境変数 CHATWORK_API_TOKEN を使用)",
    )
    parser.add_argument("--room-id", required=True, help="Chatwork Channel(Room) ID")
    parser.add_argument("--client", required=True, help="クライアント名")
    parser.add_argument("--project-id", required=True, help="プロジェクトID")
    parser.add_argument(
        "--db-path",
        default=None,
        help="SQLite3 DBファイルパス (未指定時は data/collector.db)",
    )
    args = parser.parse_args(argv)

    api_key = args.api_key or os.getenv("CHATWORK_API_TOKEN")
    if not api_key:
        parser.error(
            "APIキーが必要です。--api-key を指定するか環境変数 CHATWORK_API_TOKEN を設定してください。"
        )

    db_path = config.get_db_path(args.db_path)

    try:
        inserted = collect(
            api_key=api_key,
            room_id=args.room_id,
            client=args.client,
            project_id=args.project_id,
            db_path=db_path,
        )
    except requests.HTTPError as e:
        print(f"Chatwork API エラー: {e}", file=sys.stderr)
        return 1

    print(f"{inserted} 件のメッセージを新規登録しました。(DB: {db_path})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
