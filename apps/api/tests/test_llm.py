import json

import httpx
import pytest

from app.reports.narrative import report_llm
from app.services.llm import LLMError, OllamaLLM, OpenAICompatLLM, make_llm


def fake_ollama(llm: OllamaLLM) -> list[dict]:
    """Ollama 대신 요청 본문을 기록하고 빈 JSON을 돌려준다."""
    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop"})

    llm.client = httpx.Client(transport=httpx.MockTransport(handle), base_url="http://ollama")
    return sent


def test_num_ctx_is_sent_when_set() -> None:
    llm = OllamaLLM(num_ctx=8192)
    sent = fake_ollama(llm)
    assert llm.complete_json("s", "u", {"type": "object"}) == {}
    assert sent[0]["options"]["num_ctx"] == 8192


def test_default_keeps_ollama_context() -> None:
    llm = OllamaLLM()
    sent = fake_ollama(llm)
    llm.complete_json("s", "u", {"type": "object"})
    assert "num_ctx" not in sent[0]["options"]


def test_report_llm_has_room_for_long_prompts() -> None:
    """분기 입력이 4천 토큰 가까이 되므로 Ollama 기본 4096보다 크게 잡는다."""
    llm = report_llm()
    assert llm.num_ctx is not None and llm.num_ctx >= 4096 * 2


def openrouter(reply: dict | Exception) -> tuple[OpenAICompatLLM, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(200, json=reply)

    llm = OpenAICompatLLM(
        "openai/gpt-4o-mini",
        base_url="http://openrouter/api/v1",
        api_key="sk-test",
        transport=httpx.MockTransport(handle),
    )
    return llm, seen


def choice(content: str, finish: str = "stop") -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def test_openrouter_sends_schema_and_parses_json() -> None:
    llm, seen = openrouter(choice('```json\n{"matches": []}\n```'))  # 감싼 JSON도 읽는다
    assert llm.complete_json("시스템", "사용자", {"type": "object"}) == {"matches": []}
    (req,) = seen
    body = json.loads(req.content)
    assert req.url.path == "/api/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer sk-test"
    assert body["model"] == "openai/gpt-4o-mini" and body["temperature"] == 0
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def test_openrouter_errors_become_llm_error() -> None:
    for reply in [choice("{}", finish="length"), choice("not json"), {"error": "x"}]:
        llm, _ = openrouter(reply)
        with pytest.raises(LLMError):
            llm.complete_json("s", "u", {})
    llm, _ = openrouter(httpx.ConnectError("down"))
    with pytest.raises(LLMError, match="호출 실패"):
        llm.complete_json("s", "u", {})


def test_openrouter_needs_key(monkeypatch) -> None:
    from pydantic import SecretStr

    monkeypatch.setattr("app.services.llm.settings.openrouter_api_key", SecretStr(""))
    with pytest.raises(LLMError, match="OPENROUTER_API_KEY"):
        OpenAICompatLLM("openai/gpt-4o-mini")


def test_make_llm_specs(monkeypatch) -> None:
    from pydantic import SecretStr

    monkeypatch.setattr("app.services.llm.settings.openrouter_api_key", SecretStr("sk-test"))
    for spec, kind, model in [
        ("qwen3:4b", OllamaLLM, "qwen3:4b"),
        ("ollama:qwen3:4b", OllamaLLM, "qwen3:4b"),
        ("exaone3.5:2.4b", OllamaLLM, "exaone3.5:2.4b"),
        ("openrouter:openai/gpt-4o-mini", OpenAICompatLLM, "openai/gpt-4o-mini"),
    ]:
        llm = make_llm(spec)
        assert isinstance(llm, kind) and llm.model == model, spec
