import json
import subprocess

import httpx
import pytest

from app.core.config import settings
from app.reports.narrative import report_llm
from app.services.llm import ClaudeCodeLLM, LLMError, OllamaLLM, default_llm, make_llm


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
    assert isinstance(llm, OllamaLLM)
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


# ---------- Claude Code 헤드리스 ----------

SCHEMA = {"type": "object", "properties": {"items": {"type": "array"}}}


def fake_claude(
    llm: ClaudeCodeLLM, body: dict | None = None, *, code: int = 0, stdout: str | None = None
) -> list[tuple[list[str], str]]:
    """claude를 실행하는 대신 명령과 stdin을 기록하고 정해 둔 결과를 돌려준다."""
    calls: list[tuple[list[str], str]] = []

    def run(cmd: list[str], user: str) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, user))
        out = stdout if stdout is not None else json.dumps(body)
        return subprocess.CompletedProcess(cmd, code, out, "")

    llm.run = run  # type: ignore[method-assign]
    return calls


def ok_body(out: dict) -> dict:
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": json.dumps(out),
        "structured_output": out,
        "usage": {"input_tokens": 2, "cache_creation_input_tokens": 100, "output_tokens": 30},
        "total_cost_usd": 0.001,
    }


def test_claude_returns_structured_output() -> None:
    llm = ClaudeCodeLLM(model="haiku")
    calls = fake_claude(llm, ok_body({"items": [1]}))
    assert llm.complete_json("시스템", "일지 원문", SCHEMA) == {"items": [1]}
    cmd, user = calls[0]
    assert user == "일지 원문"  # 일지는 명령줄이 아니라 stdin으로
    assert "일지 원문" not in cmd
    assert cmd[cmd.index("--model") + 1] == "haiku"
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA
    assert cmd[cmd.index("--system-prompt") + 1] == "시스템"


def test_claude_cannot_run_tools() -> None:
    """일지에 지시문이 있어도 Claude가 명령·파일·MCP를 쓸 수 없어야 한다."""
    llm = ClaudeCodeLLM()
    calls = fake_claude(llm, ok_body({}))
    llm.complete_json("s", "u", SCHEMA)
    cmd = calls[0][0]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--setting-sources") + 1] == ""
    assert "--no-session-persistence" in cmd


@pytest.mark.parametrize(
    ("body", "code", "stdout"),
    [
        ({"is_error": True, "subtype": "error_during_execution", "result": "로그인 필요"}, 1, None),
        ({"is_error": False, "subtype": "success", "result": "{}"}, 0, None),  # 스키마 결과 없음
        (None, 1, "command not found"),  # JSON이 아닌 출력
    ],
)
def test_claude_failures_raise_llm_error(body: dict | None, code: int, stdout: str | None) -> None:
    llm = ClaudeCodeLLM()
    fake_claude(llm, body, code=code, stdout=stdout)
    with pytest.raises(LLMError):
        llm.complete_json("s", "u", SCHEMA)


def test_claude_timeout_raises_llm_error() -> None:
    llm = ClaudeCodeLLM(timeout=1)

    def run(cmd: list[str], user: str) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd, 1)

    llm.run = run  # type: ignore[method-assign]
    with pytest.raises(LLMError, match="호출 실패"):
        llm.complete_json("s", "u", SCHEMA)


def test_make_llm_claude_prefix() -> None:
    llm = make_llm("claude:sonnet")
    assert isinstance(llm, ClaudeCodeLLM) and llm.model == "sonnet"


def test_default_llm_follows_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(default_llm(), OllamaLLM)
    monkeypatch.setattr(settings, "llm_provider", "claude_code")
    llm = default_llm(timeout=300)
    assert isinstance(llm, ClaudeCodeLLM) and llm.timeout == 300
    assert isinstance(report_llm(), ClaudeCodeLLM)
