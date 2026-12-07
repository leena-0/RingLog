"""Slack 이벤트 받기 (HTTP). Slack 앱 설정 > Event Subscriptions > Request URL에
<API_BASE_URL>/slack/events 를 넣는다. 설치된 모든 워크스페이스의 이벤트가 여기로 온다.

- 서명(X-Slack-Signature)을 SLACK_SIGNING_SECRET으로 확인한다. 틀리면 401.
- url_verification(Request URL 등록 확인)에는 challenge를 돌려준다.
- 처리는 app/slack/bot.py. Bolt가 먼저 200을 주고 리스너는 스레드에서 돌린다.
"""

import logging
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from slack_bolt import App
from slack_bolt.adapter.starlette.handler import to_bolt_request, to_starlette_response
from starlette.concurrency import run_in_threadpool

from app.core.config import settings

logger = logging.getLogger("ringlog.slack")

router = APIRouter(tags=["slack"])


@cache
def _app(signing_secret: str) -> App:
    from app.slack.bot import create_app

    return create_app(signing_secret)


def get_bolt_app() -> App | None:
    """서명 키가 없으면 None (이벤트를 받지 않는다). 테스트에서 바꿔 끼운다."""
    secret = settings.slack_signing_secret.get_secret_value()
    return _app(secret) if secret else None


@router.post("/slack/events", include_in_schema=False)
async def slack_events(
    request: Request, app: Annotated[App | None, Depends(get_bolt_app)]
) -> Response:
    if app is None:
        raise HTTPException(
            status_code=503, detail="SLACK_SIGNING_SECRET이 없어 이벤트를 받지 않아요"
        )
    body = await request.body()
    # authorize(DB 조회·auth.test)가 동기라 이벤트 루프를 막지 않게 스레드에서 돌린다.
    bolt_response = await run_in_threadpool(app.dispatch, to_bolt_request(request, body))
    return to_starlette_response(bolt_response)
