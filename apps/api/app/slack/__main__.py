import logging
import sys

from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from app.core.config import settings
from app.core.db import SessionLocal
from app.slack import workspaces
from app.slack.bot import backfill, create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if not settings.slack_app_token.get_secret_value():
        raise SystemExit(".env에 SLACK_APP_TOKEN 값을 넣어 주세요.")
    with SessionLocal() as session:
        targets = workspaces.journal_workspaces(session)
    if not targets:
        logging.warning(
            "업무일지를 받을 워크스페이스가 없어요. /slack/install로 봇을 설치하고 "
            "관리자가 업무일지 채널을 정하거나, "
            ".env에 SLACK_BOT_TOKEN·SLACK_JOURNAL_CHANNEL_ID를 넣어 주세요."
        )

    if sys.argv[1:] == ["backfill"]:
        total = 0
        for company_id, token, channel_id in targets:
            n = backfill(WebClient(token=token), channel_id, company_id)
            print(f"회사 {company_id} 채널 {channel_id}: 과거 메시지 {n}건")
            total += n
        print(f"과거 메시지 {total}건을 저장했습니다.")
        return
    SocketModeHandler(create_app(), settings.slack_app_token.get_secret_value()).start()


if __name__ == "__main__":
    main()
