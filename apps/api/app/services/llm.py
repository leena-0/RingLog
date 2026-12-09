"""LLM 호출부. 다른 모델(예: Jev)로 바꿀 때는 LLM 프로토콜만 맞춰 구현하면 된다."""

import json
from typing import Any, Protocol

import httpx

from app.core.config import settings
from app.core.tracing import langfuse

# think 옵션을 거절한 모델. 한 번 거절하면 다음부터는 처음부터 빼고 보낸다.
_NO_THINK: set[str] = set()


class LLMError(Exception):
    """LLM을 호출하지 못했거나 응답이 JSON이 아니다. 일지는 미처리로 남아 다시 시도된다."""


class LLM(Protocol):
    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """schema에 맞는 JSON 객체를 돌려준다."""
        ...


class OllamaLLM:
    """로컬 Ollama. format에 JSON 스키마를 주면 그 형식으로만 생성한다.

    호출마다 Langfuse에 generation(프롬프트, 응답, 토큰 수, 소요 시간)을 남긴다.
    """

    def __init__(
        self,
        model: str = settings.llm_model,
        base_url: str = settings.llm_base_url,
        timeout: float = settings.llm_timeout,
        max_tokens: int = 2048,
        num_ctx: int | None = None,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        # 프롬프트 + 응답 토큰 한도. 없으면 Ollama 기본값(4096)이라 긴 프롬프트의 앞부분이
        # 경고 없이 잘린다.
        self.num_ctx = num_ctx
        self.client = httpx.Client(base_url=base_url, timeout=timeout)

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        # 같은 말을 반복하며 끝나지 않는 경우를 막는다.
        options: dict[str, Any] = {"temperature": 0, "num_predict": self.max_tokens}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        with langfuse().start_as_current_observation(
            name="ollama-chat",
            as_type="generation",
            model=self.model,
            model_parameters=options,
            input=messages,
        ) as gen:
            try:
                payload = {
                    "model": self.model,
                    "stream": False,
                    "format": schema,
                    "options": options,
                    "messages": messages,
                }
                if self.model not in _NO_THINK:
                    payload["think"] = False  # Qwen3 추론 모드를 끄면 훨씬 빠르다.
                res = self.client.post("/api/chat", json=payload)
                if res.status_code == 400 and "think" in res.text:
                    # 추론 모드가 없는 모델(gemma3, exaone 등)은 think 옵션 없이 다시 보낸다.
                    _NO_THINK.add(self.model)
                    payload.pop("think")
                    res = self.client.post("/api/chat", json=payload)
                res.raise_for_status()
                body = res.json()
                content = body["message"]["content"]
                gen.update(
                    output=content,
                    usage_details={
                        "input": body.get("prompt_eval_count", 0),
                        "output": body.get("eval_count", 0),
                    },
                    metadata={
                        "done_reason": body.get("done_reason"),
                        "total_ms": round(body.get("total_duration", 0) / 1e6),
                    },
                )
                if body.get("done_reason") == "length":
                    raise LLMError(f"{self.model} 응답이 {self.max_tokens}토큰에서 잘림")
                return json.loads(content)
            except (httpx.HTTPError, KeyError, ValueError, LLMError) as e:
                err = e if isinstance(e, LLMError) else LLMError(f"{self.model} 호출 실패: {e}")
                gen.update(level="ERROR", status_message=str(err))
                raise err from e


def make_llm(model: str) -> LLM:
    """로컬 Ollama 모델. 예: gemma3:4b, qwen3:8b, exaone3.5:2.4b"""
    return OllamaLLM(model=model)
