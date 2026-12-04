"""LLM 호출부. 다른 모델(예: Jev)로 바꿀 때는 LLM 프로토콜만 맞춰 구현하면 된다."""

import json
from typing import Any, Protocol

import httpx

from app.core.config import settings


class LLMError(Exception):
    """LLM을 호출하지 못했거나 응답이 JSON이 아니다. 일지는 미처리로 남아 다시 시도된다."""


class LLM(Protocol):
    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """schema에 맞는 JSON 객체를 돌려준다."""
        ...


class OllamaLLM:
    """로컬 Ollama. format에 JSON 스키마를 주면 그 형식으로만 생성한다."""

    def __init__(
        self,
        model: str = settings.llm_model,
        base_url: str = settings.llm_base_url,
        timeout: float = settings.llm_timeout,
        max_tokens: int = 2048,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.client = httpx.Client(base_url=base_url, timeout=timeout)

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        try:
            res = self.client.post(
                "/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "think": False,  # Qwen3 추론 모드를 끄면 훨씬 빠르다.
                    "format": schema,
                    # 같은 말을 반복하며 끝나지 않는 경우를 막는다.
                    "options": {"temperature": 0, "num_predict": self.max_tokens},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            res.raise_for_status()
            body = res.json()
            if body.get("done_reason") == "length":
                raise LLMError(f"{self.model} 응답이 {self.max_tokens}토큰에서 잘림")
            return json.loads(body["message"]["content"])
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise LLMError(f"{self.model} 호출 실패: {e}") from e
