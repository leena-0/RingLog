import logging
import sys

from slack_bolt.adapter.socket_mode import SocketModeHandler

from app.core.config import settings
from app.slack.bot import backfill, create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    missing = [
        name
        for name, value in {
            "SLACK_BOT_TOKEN": settings.slack_bot_token.get_secret_value(),
            "SLACK_APP_TOKEN": settings.slack_app_token.get_secret_value(),
            "SLACK_JOURNAL_CHANNEL_ID": settings.slack_journal_channel_id,
        }.items()
        if not value
    ]
    if missing:
        raise SystemExit(f".env에 {', '.join(missing)} 값을 넣어 주세요.")

    app = create_app()
    if sys.argv[1:] == ["backfill"]:
        print(f"과거 메시지 {backfill(app.client)}건을 저장했습니다.")
        return
    SocketModeHandler(app, settings.slack_app_token.get_secret_value()).start()


if __name__ == "__main__":
    main()
