"""Slack 앱 홈 탭의 마을 그림 주소.

Slack은 로그인 없이 그림을 가져가므로 주소에 서명한 token(`사용자 id.서명`)을 넣는다.
그림은 웹 서버(apps/web/src/pages/api/village-image.ts)가 그리고, 웹 서버는 이 token으로
GET /api/slack/village-snapshot을 불러 마을 데이터를 받는다.
Slack은 같은 주소의 그림을 캐시하므로 마을이 바뀔 때마다 달라지는 v를 붙인다.
"""

import hashlib
import hmac
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User

_PURPOSE = "slack-village-image"
# 웹이 그림을 그리는 방식이 바뀌면 올린다. v가 달라져 Slack이 캐시한 예전 그림을 버린다.
# 2: 홈 탭 폭에 맞춘 가로형(2.5:1)
# 3: 배경을 웹 마을과 같은 땅별 풍경 그림으로, 이름 현판을 웹과 같은 금색 현판으로
# 4: 이름 현판을 섬 가운데로 바로잡고, 우체통·방명록·정원 이름표 빼기
RENDER_VERSION = 4


def _sign(user_id: int) -> str:
    key = settings.session_secret.get_secret_value().encode()
    return hmac.new(key, f"{_PURPOSE}:{user_id}".encode(), hashlib.sha256).hexdigest()[:32]


def make_token(user_id: int) -> str:
    return f"{user_id}.{_sign(user_id)}"


def read_token(token: str) -> int | None:
    """token → 사용자 id. 모양이 틀리거나 서명이 다르면 None."""
    user_id, _, sig = token.partition(".")
    if not user_id.isdigit() or not hmac.compare_digest(sig, _sign(int(user_id))):
        return None
    return int(user_id)


def image_url(session: Session, user: User, web_base: str) -> str | None:
    """마을 그림 주소. 분기가 없어 마을을 못 그리거나, Slack이 가져갈 수 없는 주소(https가
    아닌 로컬 개발 주소)면 None."""
    from fastapi import HTTPException

    if not web_base.startswith("https://"):
        return None

    from app.routers.village import village_snapshot

    try:
        snapshot = village_snapshot(session, user)
    except HTTPException:
        return None
    # 그림에 영향이 없는 오늘 날짜는 빼야 매일 새 그림을 받지 않는다
    data = f"{RENDER_VERSION}:" + snapshot.model_dump_json(exclude={"village": {"today"}})
    version = hashlib.sha256(data.encode()).hexdigest()[:12]
    query = urlencode({"token": make_token(user.id), "v": version})
    return f"{web_base.rstrip('/')}/api/village-image?{query}"
