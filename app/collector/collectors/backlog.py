"""サブツール3: Backlog イシュー履歴の収集。

入力: APIキー、Backlogスペース、プロジェクトID(またはプロジェクトキー)、クライアント名
指定のBacklogプロジェクト内のイシュー(既定ではステータス「完了」のみ)を走査し、
イシューの内容とコメント履歴をまとめて documents テーブルに
source_type="backlog" として記録する。

注意:
- --status-id の既定値 4 は Backlog 標準ステータス「Closed(完了)」のID。標準4ステータス
  (id 1-4) はプロジェクトごとに削除・採番変更できない仕様のため、このスペースの現行
  プロジェクトでは既定値のままで問題ない(下記ステータス一覧を参照)。ただし新規プロジェクト
  や未確認のスペースでは念のため GET /projects/{id}/statuses で確認すること。
- 課題ごとにcommitし、かつ issue.updated がDB保存済みの occurred_at と一致する課題は
  コメントAPIを呼ばずにスキップするため、実行を途中で中断しても再実行すれば
  未処理分から再開できる(Resume)。updated が進んでいる課題は自動的に再取得しUPDATEする。
- コメントの content が null の場合(ステータス変更のみの自動コメント)は、
  changeLog の内容を "(状態変更: field: 旧 → 新)" として代わりに記録する。

参考: スペース ns-bunka.backlog.com のプロジェクト一覧 (2026-07-10 時点、GET /projects で取得。
取得日以降に増減する可能性があるため参考情報として扱うこと)。--project-id には projectKey
(推奨) または id のいずれかを指定できる。

  projectKey      id       name
  DAS             435466   デジタルアーカイブシステム（DAS）
  MEIJI           446588   明治大学
  OCM             471981   デジタル大阪ミュージアムズ
  YAMANASHI       506534   山梨県立文学館
  ENOCO           516827   大阪バーチャル美術館
  YKK             518230   YKK
  SAGAMIHARA      519946   相模原市
  NAGAHAMA        563913   長浜市
  CHUDEN          571951   中部電力
  FUKUYAMA        572492   福山市
  TOKYOPARK       583619   東京都公園協会　グリーンアーカイブ
  KANIE           612059   蟹江町
  SPORTS_MUSEUM   629711   スポーツ博物館

参考: 各プロジェクトのステータス一覧 (2026-07-10 時点、GET /projects/{key}/statuses で取得)。
標準ステータス id 1=Open, 2=In Progress, 3=Resolved, 4=Closed は全プロジェクトで共通・固定
(削除や採番変更ができない) ため、--status-id の既定値 4 (Closed) はこのスペースのどの
プロジェクトに対しても問題なく使える。それ以外のIDはプロジェクトごとに追加されたカスタム
ステータスで、内容・有無ともに異なる。

  DAS            183841=STG反映済, 170219=要修正, 170218=STGテスト済, 183842=PROD反映済
  MEIJI          217341=テスト待ち, 217340=要修正
  OCM            241719=STG反映済, 241720=要修正, 241721=STGテスト済, 241722=PROD反映済
  YAMANASHI      240809=STG反映済, 240810=要修正, 270528=STGテスト済, 270529=PROD反映済
  ENOCO          219054=STG反映済, 219057=要修正, 219058=STGテスト済, 219059=PROD反映済
  YKK            (カスタムステータスなし、標準4種のみ)
  SAGAMIHARA     244198=STG反映済, 244199=要修正, 244200=STGテスト済, 244201=NEXT-PROD反映済
  NAGAHAMA       268729=STG反映済, 268730=要修正, 268731=STGテスト済, 268732=PROD反映済
  CHUDEN         272177=要修正
  FUKUYAMA       356104=客先確認中, 270169=STG反映済, 270170=要修正, 270171=STGテスト済,
                 270172=PROD反映済
  TOKYOPARK      270183=STG反映済, 270184=要修正, 270185=STGテスト済, 270186=PROD反映済
  KANIE          (カスタムステータスなし、標準4種のみ)
  SPORTS_MUSEUM  296102=STG反映済, 296101=要修正, 296103=STGテスト済, 296104=PROD反映済
"""
import argparse
import os
import sys
from datetime import datetime, timezone

import requests

from .. import config, db

ISSUES_PAGE_SIZE = 100
COMMENTS_PAGE_SIZE = 100


def _api_get(space: str, path: str, api_key: str, params: dict | None = None):
    url = f"https://{space}/api/v2/{path}"
    query = dict(params or {})
    query["apiKey"] = api_key
    resp = requests.get(url, params=query, timeout=30)
    resp.raise_for_status()
    return resp.json()


def resolve_project(space: str, api_key: str, project_id_or_key: str) -> dict:
    return _api_get(space, f"projects/{project_id_or_key}", api_key)


def fetch_issues(
    space: str, api_key: str, project_id: int, status_ids: list[int]
) -> list[dict]:
    issues = []
    offset = 0
    while True:
        params = {
            "projectId[]": project_id,
            "count": ISSUES_PAGE_SIZE,
            "offset": offset,
            "sort": "created",
            "order": "asc",
        }
        if status_ids:
            params["statusId[]"] = status_ids
        page = _api_get(space, "issues", api_key, params)
        issues.extend(page)
        if len(page) < ISSUES_PAGE_SIZE:
            break
        offset += ISSUES_PAGE_SIZE
    return issues


def fetch_all_comments(space: str, api_key: str, issue_id: int) -> list[dict]:
    comments = []
    min_id = None
    while True:
        params = {"count": COMMENTS_PAGE_SIZE, "order": "asc"}
        if min_id is not None:
            params["minId"] = min_id
        page = _api_get(space, f"issues/{issue_id}/comments", api_key, params)
        if not page:
            break
        comments.extend(page)
        if len(page) < COMMENTS_PAGE_SIZE:
            break
        min_id = page[-1]["id"]
    return comments


def _format_change_log(change_log: list[dict]) -> str:
    """Render a status/assignee/etc.-only comment's changeLog as readable text.

    Backlog auto-generates a comment (content=null) whenever an issue's fields
    change without an accompanying text comment; the actual info lives in
    changeLog, not content. The "notification" field is metadata, not a
    visible field change, so it's skipped.
    """
    parts = []
    for entry in change_log:
        field = entry.get("field")
        if field == "notification":
            continue
        old, new = entry.get("originalValue"), entry.get("newValue")
        parts.append(f"{field}: {old} → {new}")
    return ", ".join(parts)


def _render_content(issue: dict, comments: list[dict]) -> str:
    parts = [issue.get("description") or ""]
    if comments:
        parts.append(f"--- comments ({len(comments)}) ---")
        for c in comments:
            author = (c.get("createdUser") or {}).get("name", "?")
            text = c.get("content")
            if not text:
                change_desc = _format_change_log(c.get("changeLog") or [])
                text = f"(状態変更: {change_desc})" if change_desc else "(コメントなし)"
            parts.append(f"[{c.get('created')}] {author}: {text}")
    return "\n\n".join(parts)


def collect(
    *,
    api_key: str,
    space: str,
    project_id_or_key: str,
    client: str,
    status_ids: list[int],
    db_path: str,
) -> tuple[int, int]:
    """Returns (inserted_count, updated_count)."""
    project = resolve_project(space, api_key, project_id_or_key)
    project_numeric_id = project["id"]
    project_key = project["projectKey"]

    conn = db.connect(db_path)
    ingested_at = datetime.now(timezone.utc).isoformat()

    inserted = 0
    updated = 0
    try:
        for issue in fetch_issues(space, api_key, project_numeric_id, status_ids):
            issue_key = issue["issueKey"]
            issue_updated_at = issue.get("updated") or issue.get("created")

            # 課題の updated 日時をDB保存済みの occurred_at と比較する。
            # 一致していれば未変更なのでコメントAPIを呼ばずスキップ(再開/再実行の高速化)。
            # 未取り込みなら新規登録、変更されていれば再取得してUPDATEする。
            stored_occurred_at = db.get_occurred_at(conn, "backlog", issue_key)
            if stored_occurred_at == issue_updated_at:
                continue

            comments = fetch_all_comments(space, api_key, issue["id"])
            doc_kwargs = dict(
                title=issue.get("summary"),
                content=_render_content(issue, comments),
                occurred_at=issue_updated_at,
                extra={
                    "backlog_space": space,
                    "project_numeric_id": project_numeric_id,
                    "issue_id": issue["id"],
                    "status": (issue.get("status") or {}).get("name"),
                    "assignee": (issue.get("assignee") or {}).get("name"),
                    "comment_count": len(comments),
                },
                ingested_at=ingested_at,
            )

            if stored_occurred_at is None:
                added = db.insert_document(
                    conn,
                    source_type="backlog",
                    client=client,
                    project_id=project_key,
                    external_id=issue_key,
                    source_path=f"https://{space}/view/{issue_key}",
                    **doc_kwargs,
                )
                if added:
                    inserted += 1
            else:
                db.update_document(
                    conn, source_type="backlog", external_id=issue_key, **doc_kwargs
                )
                updated += 1

            # 課題ごとにcommitすることで、途中で中断されても
            # それまでの取り込み分はDBに残り、次回実行時にスキップされる。
            conn.commit()
    finally:
        conn.close()

    return inserted, updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backlogイシュー履歴をSQLite3に収集する (サブツール3)"
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Backlog APIキー (未指定時は環境変数 BACKLOG_API_KEY を使用)",
    )
    parser.add_argument(
        "--space",
        default=None,
        help="Backlogスペースのドメイン (例: xxxxx.backlog.jp / 未指定時は環境変数 BACKLOG_SPACE を使用)",
    )
    parser.add_argument(
        "--project-id", required=True, help="BacklogプロジェクトIDまたはプロジェクトキー"
    )
    parser.add_argument("--client", required=True, help="クライアント名")
    parser.add_argument(
        "--status-id",
        type=int,
        nargs="+",
        default=[4],
        help="対象とするステータスID (既定: 4 = 標準の「完了」。プロジェクトでステータスをカスタマイズしている場合は要確認)",
    )
    parser.add_argument(
        "--db-path", default=None, help="SQLite3 DBファイルパス (未指定時は data/collector.db)"
    )
    args = parser.parse_args(argv)

    api_key = args.api_key or os.getenv("BACKLOG_API_KEY")
    if not api_key:
        parser.error(
            "APIキーが必要です。--api-key を指定するか環境変数 BACKLOG_API_KEY を設定してください。"
        )

    space = args.space or os.getenv("BACKLOG_SPACE")
    if not space:
        parser.error(
            "Backlogスペースが必要です。--space を指定するか環境変数 BACKLOG_SPACE を設定してください。"
        )

    db_path = config.get_db_path(args.db_path)

    try:
        inserted, updated = collect(
            api_key=api_key,
            space=space,
            project_id_or_key=args.project_id,
            client=args.client,
            status_ids=args.status_id,
            db_path=db_path,
        )
    except requests.HTTPError as e:
        print(f"Backlog API エラー: {e}", file=sys.stderr)
        return 1

    print(f"{inserted} 件のイシューを新規登録、{updated} 件を更新しました。(DB: {db_path})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
