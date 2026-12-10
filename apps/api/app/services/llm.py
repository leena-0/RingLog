"""LLM 호출부. 다른 모델(예: Jev)로 바꿀 때는 LLM 프로토콜만 맞춰 구현하면 된다.

- OllamaLLM: 로컬 Ollama (기본값). 데이터가 서버 밖으로 나가지 않는다.
- ClaudeCodeLLM: Claude Code 헤드리스(`claude -p`). GPU 없는 서버에서도 빠르다.
앱은 default_llm()으로 만들고, LLM_PROVIDER로 둘 중 하나를 고른다.
"""

import json
import os
import subprocess
import tempfile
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
                    "keep_alive": settings.llm_keep_alive,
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


class ClaudeCodeLLM:
    """Claude Code 헤드리스(`claude -p`). JSON 스키마는 --json-schema로 넘기고
    결과의 structured_output을 돌려준다.

    일지 원문이 프롬프트에 들어가므로 Claude가 아무것도 실행할 수 없게 막는다.
    - 도구를 모두 끄고(--tools ""), MCP 서버와 사용자·프로젝트 설정을 읽지 않는다.
    - 빈 임시 폴더에서 실행하고 세션을 저장하지 않는다.
    인증은 로그인된 Claude Code 또는 CLAUDE_CODE_OAUTH_TOKEN(`claude setup-token`)을 쓴다.
    호출마다 Langfuse에 generation을 남긴다.
    """

    def __init__(
        self,
        model: str = settings.claude_model,
        timeout: float = settings.llm_timeout,
        effort: str = settings.claude_effort,
        binary: str = settings.claude_bin,
    ) -> None:
        self.model = model
        self.timeout = timeout
        self.effort = effort
        self.binary = binary

    def command(self, system: str, schema: dict[str, Any]) -> list[str]:
        cmd = [self.binary, "-p", "--model", self.model, "--output-format", "json"]
        cmd += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
        cmd += ["--system-prompt", system]
        cmd += ["--tools", "", "--strict-mcp-config", "--setting-sources", ""]
        cmd += ["--no-session-persistence"]
        if self.effort:
            cmd += ["--effort", self.effort]
        return cmd

    def run(self, cmd: list[str], user: str) -> subprocess.CompletedProcess[str]:
        """테스트에서 바꿔 끼운다. 사용자 프롬프트는 프로세스 목록에 보이지 않게 stdin으로 준다."""
        with tempfile.TemporaryDirectory(prefix="ringtopia-llm-") as cwd:
            return subprocess.run(
                cmd,
                input=user,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                cwd=cwd,
                env={**os.environ, "DISABLE_AUTOUPDATER": "1"},
                check=False,
            )

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        with langfuse().start_as_current_observation(
            name="claude-code",
            as_type="generation",
            model=self.model,
            model_parameters={"effort": self.effort},
            input=messages,
        ) as gen:
            try:
                proc = self.run(self.command(system, schema), user)
                try:
                    body = json.loads(proc.stdout)
                except ValueError:
                    detail = (proc.stderr or proc.stdout).strip()[-300:]
                    raise LLMError(
                        f"claude {self.model} 호출 실패 (종료 코드 {proc.returncode}): {detail}"
                    ) from None
                usage = body.get("usage") or {}
                gen.update(
                    output=body.get("result"),
                    usage_details={
                        "input": usage.get("input_tokens", 0)
                        + usage.get("cache_read_input_tokens", 0)
                        + usage.get("cache_creation_input_tokens", 0),
                        "output": usage.get("output_tokens", 0),
                    },
                    cost_details={"total": body.get("total_cost_usd") or 0},
                    metadata={
                        "subtype": body.get("subtype"),
                        "total_ms": body.get("duration_ms"),
                        "api_ms": body.get("duration_api_ms"),
                    },
                )
                if body.get("is_error") or proc.returncode != 0:
                    raise LLMError(
                        f"claude {self.model} 오류 ({body.get('subtype')}): "
                        f"{str(body.get('result'))[:300]}"
                    )
                out = body.get("structured_output")
                if not isinstance(out, dict):
                    raise LLMError(f"claude {self.model} 응답에 JSON 결과가 없음")
                return out
            except (subprocess.TimeoutExpired, OSError, LLMError) as e:
                err = (
                    e
                    if isinstance(e, LLMError)
                    else LLMError(f"claude {self.model} 호출 실패: {e}")
                )
                gen.update(level="ERROR", status_message=str(err))
                raise err from e


def make_llm(model: str) -> LLM:
    """모델 이름으로 만든다. 평가(app.evals)에서 모델을 비교할 때 쓴다.

    예: gemma3:4b, qwen3:8b (로컬 Ollama), claude:haiku, claude:sonnet (Claude Code)
    """
    if model.startswith("claude:"):
        return ClaudeCodeLLM(model=model.removeprefix("claude:"))
    return OllamaLLM(model=model)


def default_llm(
    model: str | None = None,
    *,
    timeout: float = settings.llm_timeout,
    max_tokens: int = 2048,
    num_ctx: int | None = None,
) -> LLM:
    """앱이 쓰는 LLM. LLM_PROVIDER=claude_code면 Claude Code, 아니면 로컬 Ollama.

    model·max_tokens·num_ctx는 Ollama에만 쓴다. Claude Code는 CLAUDE_MODEL 하나를 쓴다.
    """
    if settings.llm_provider == "claude_code":
        return ClaudeCodeLLM(timeout=timeout)
    return OllamaLLM(
        model=model or settings.llm_model, timeout=timeout, max_tokens=max_tokens, num_ctx=num_ctx
    )
