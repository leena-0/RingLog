import json

import httpx

from app.reports.narrative import report_llm
from app.services.llm import OllamaLLM, make_llm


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


def test_make_llm_is_local_ollama() -> None:
    llm = make_llm("qwen3:4b")
    assert isinstance(llm, OllamaLLM) and llm.model == "qwen3:4b"


def test_retries_without_think_for_models_without_thinking() -> None:
    llm = OllamaLLM(model="no-think-model")
    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if "think" in body:
            return httpx.Response(400, json={"error": '"no-think-model" does not support thinking'})
        return httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop"})

    llm.client = httpx.Client(transport=httpx.MockTransport(handle), base_url="http://ollama")
    assert llm.complete_json("s", "u", {"type": "object"}) == {}
    assert ["think" in b for b in sent] == [True, False]
    # 한 번 거절한 모델은 다음 호출부터 think 없이 한 번만 보낸다.
    assert llm.complete_json("s", "u", {"type": "object"}) == {}
    assert ["think" in b for b in sent] == [True, False, False]
