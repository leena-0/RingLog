"""로그인 시도 횟수 제한 (무차별 대입 방지).

프로세스 메모리에 둔다. API 서버가 한 대인 MVP 기준이다. 여러 대로 늘리면 Redis 등으로 옮긴다.
"""

import time
from collections import defaultdict, deque


class Throttle:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def blocked(self, key: str, now: float | None = None) -> bool:
        return len(self._prune(key, now or time.time())) >= self.limit

    def hit(self, key: str, now: float | None = None) -> None:
        now = now or time.time()
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)

    def clear(self) -> None:
        self._hits.clear()


# 같은 이메일로 15분에 5번, 같은 IP에서 15분에 20번 틀리면 잠시 막는다.
login_by_email = Throttle(limit=5, window_seconds=15 * 60)
login_by_ip = Throttle(limit=20, window_seconds=15 * 60)
# 가입·비밀번호 재설정 메일은 같은 이메일로 15분에 3번까지만 보낸다.
mail_by_email = Throttle(limit=3, window_seconds=15 * 60)
