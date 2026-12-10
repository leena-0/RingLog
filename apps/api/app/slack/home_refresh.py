"""웹에서 마을이 바뀌면 그 사람의 Slack 앱 홈(마을 그림)을 다시 게시한다.

앱 홈은 Slack에서 홈 탭을 열 때만 새로 그려서, 웹에서 목표를 만들거나 꾸미기를 바꿔도 Slack에는
예전 마을이 남아 있었다. 마을을 바꾸는 요청(POST·PUT·PATCH·DELETE)이 끝나면 main.py의 미들웨어가
schedule()을 부른다. 여러 번 연달아 바꿔도 잠깐 기다렸다가 한 번만 다시 게시한다.
"""

import logging
import threading

from app.core.config import settings

logger = logging.getLogger("ringlog.slack")

# 연달아 바뀌는 것을 모아 한 번에 게시할 때까지 기다리는 시간(초)
DELAY = 2.0

_pending: set[str] = set()
_lock = threading.Lock()


def enabled() -> bool:
    """Slack이 마을 그림을 가져갈 수 있는 배포 환경(https 웹 주소)에서만. 로컬·테스트는 건너뛴다."""
    return settings.ringlog_web_url.strip().startswith("https://")


def schedule(slack_user_id: str | None) -> None:
    if not slack_user_id or not enabled():
        return
    with _lock:
        if slack_user_id in _pending:
            return
        _pending.add(slack_user_id)
    timer = threading.Timer(DELAY, _run, args=(slack_user_id,))
    timer.daemon = True
    timer.start()


def _run(slack_user_id: str) -> None:
    with _lock:
        _pending.discard(slack_user_id)
    try:
        from app.slack.clients import WorkspaceClients, WorkspaceDeliverer

        WorkspaceDeliverer(WorkspaceClients()).refresh_home(slack_user_id)
    except Exception:
        logger.warning("Slack 앱 홈 다시 게시 실패 user=%s", slack_user_id, exc_info=True)
