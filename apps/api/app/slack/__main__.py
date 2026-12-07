"""uv run python -m app.slack backfill — 일지 채널 과거 메시지 가져오기.

실시간 이벤트는 API 서버가 HTTP로 받는다 (POST /slack/events). 따로 띄울 봇 프로세스는 없다.
"""

import logging
import sys

from slack_sdk import WebClient

from app.core.db import SessionLocal
from app.slack import workspaces
from app.slack.bot import backfill


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if sys.argv[1:] != ["backfill"]:
        raise SystemExit(
            "사용법: uv run python -m app.slack backfill\n"
            "실시간 수집은 API 서버가 Slack 이벤트(POST /slack/events)로 받아요."
        )
    with SessionLocal() as session:
        targets = workspaces.journal_workspaces(session)
    if not targets:
        raise SystemExit(
            "업무일지를 받을 워크스페이스가 없어요. /slack/install로 봇을 설치하고 "
            "관리자가 업무일지 채널을 정하거나, "
            ".env에 SLACK_BOT_TOKEN·SLACK_JOURNAL_CHANNEL_ID를 넣어 주세요."
        )
    total = 0
    for company_id, token, channel_id in targets:
        n = backfill(WebClient(token=token), channel_id, company_id)
        print(f"회사 {company_id} 채널 {channel_id}: 과거 메시지 {n}건")
        total += n
    print(f"과거 메시지 {total}건을 저장했습니다.")


if __name__ == "__main__":
    main()
