"""LLM·임베딩 가짜 구현. 네트워크 없이 서비스 로직만 검증한다."""

from collections.abc import Callable, Sequence
from typing import Any

from app.services.embeddings import EmbedError

# 단어가 들어 있으면 그 축이 1이 되는 단순한 임베딩. 같은 단어를 쓰면 비슷한 벡터가 된다.
VOCAB = [
    "결제", "PG", "타임아웃", "환불", "에러", "라벨",
    "문의", "배포", "설정", "재시도", "업로드", "로그인",
]  # fmt: skip


class FakeEmbedder:
    model = "fake-embed"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.fail:
            raise EmbedError("임베딩 서버 없음")
        return [[1.0 if w.lower() in t.lower() else 0.0 for w in VOCAB] + [0.1] for t in texts]


Responder = Callable[[str, str, dict], dict[str, Any] | Exception]


class ScriptedLLM:
    """시스템 프롬프트 첫 줄로 어느 단계인지 보고 정해진 응답을 돌려준다."""

    def __init__(self, responder: Responder) -> None:
        self.responder = responder
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict[str, Any]:
        self.calls.append((system, user))
        out = self.responder(system, user, schema)
        if isinstance(out, Exception):
            raise out
        return out
