"""LLM 호출부. 다른 모델(예: Jev)로 바꿀 때는 LLM 프로토콜만 맞춰 구현하면 된다."""

import json
from typing import Any, Protocol

import httpx

from app.core.config import settings
from app.core.tracing import langfuse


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
                res = self.client.post(
                    "/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "think": False,  # Qwen3 추론 모드를 끄면 훨씬 빠르다.
                        "format": schema,
                        "options": options,
                        "messages": messages,
                    },
                )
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


def _json_body(content: str) -> str:
    """```json … ``` 으로 감싸 답하는 모델이 있어 감싼 부분을 벗긴다."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


class OpenAICompatLLM:
    """OpenAI 호환 API(OpenRouter 등). 같은 프롬프트로 클라우드 모델과 로컬 모델을 비교할 때 쓴다.

    모델 이름은 OpenRouter 표기를 그대로 쓴다. 예: openai/gpt-4o-mini, qwen/qwen3-8b
    호출마다 Langfuse에 generation을 남기는 것은 OllamaLLM과 같다.
    """

    def __init__(
        self,
        model: str,
        base_url: str = settings.openrouter_base_url,
        api_key: str | None = None,
        timeout: float = settings.llm_timeout,
        max_tokens: int = 2048,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        key = api_key if api_key is not None else settings.openrouter_api_key.get_secret_value()
        if not key:
            raise LLMError("OPENROUTER_API_KEY가 비어 있어 OpenRouter 모델을 쓸 수 없음")
        self.model = model
        self.max_tokens = max_tokens
        self.client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"Authorization": f"Bearer {key}"},
            transport=transport,
        )

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        params: dict[str, Any] = {"temperature": 0, "max_tokens": self.max_tokens}
        with langfuse().start_as_current_observation(
            name="openai-chat",
            as_type="generation",
            model=self.model,
            model_parameters=params,
            input=messages,
        ) as gen:
            try:
                res = self.client.post(
                    "/chat/completions",
                    json={
                        "model": self.model,
                        "messages": messages,
                        **params,
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {"name": "result", "strict": False, "schema": schema},
                        },
                    },
                )
                res.raise_for_status()
                body = res.json()
                choice = body["choices"][0]
                content = choice["message"]["content"] or ""
                usage = body.get("usage") or {}
                gen.update(
                    output=content,
                    usage_details={
                        "input": usage.get("prompt_tokens", 0),
                        "output": usage.get("completion_tokens", 0),
                    },
                    metadata={"finish_reason": choice.get("finish_reason")},
                )
                if choice.get("finish_reason") == "length":
                    raise LLMError(f"{self.model} 응답이 {self.max_tokens}토큰에서 잘림")
                return json.loads(_json_body(content))
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, LLMError) as e:
                err = e if isinstance(e, LLMError) else LLMError(f"{self.model} 호출 실패: {e}")
                gen.update(level="ERROR", status_message=str(err))
                raise err from e


PROVIDERS = ("ollama", "openrouter")


def make_llm(spec: str) -> LLM:
    """'제공자:모델'로 LLM을 만든다. 제공자를 안 쓰면 로컬 Ollama.

    qwen3:4b, ollama:qwen3:4b → Ollama / openrouter:openai/gpt-4o-mini → OpenRouter
    """
    provider, sep, name = spec.partition(":")
    if sep and provider in PROVIDERS:
        return OpenAICompatLLM(name) if provider == "openrouter" else OllamaLLM(model=name)
    return OllamaLLM(model=spec)
