"""측정용 Ollama 클라이언트.

app.services.llm.OllamaLLM과 같은 요청(temperature 0, think False, format=JSON 스키마,
num_predict 2048)을 보내되 stream=True로 받아 첫 토큰 시간(TTFT)을 잰다.
help_agent 코드가 쓰는 LLM 프로토콜(complete_json)을 그대로 구현하므로 실제 Agent 함수에
그대로 꽂아 쓸 수 있다. 호출마다 Langfuse generation을 남긴다.
"""

import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.services.llm import LLMError

MAX_TOKENS = 2048


class EvalLLM:
    def __init__(
        self, model: str, lf, base_url: str = "http://localhost:11434", max_tokens: int = MAX_TOKENS
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.lf = lf
        self.client = httpx.Client(base_url=base_url, timeout=300)
        self.think: bool | None = False  # 운영 코드와 같다. 지원하지 않는 모델이면 None
        self.think_note = ""
        self.calls: list[dict[str, Any]] = []  # 모든 호출 기록
        self.last: dict[str, Any] = {}

    # ---- 준비 ----
    def unload(self) -> None:
        self.client.post("/api/generate", json={"model": self.model, "keep_alive": 0})

    def warmup(self) -> dict[str, Any]:
        """모델을 메모리에 올리고 콜드 로드 시간을 잰다. think=False를 받는지도 확인한다."""
        body = {
            "model": self.model,
            "stream": False,
            "think": False,
            "messages": [{"role": "user", "content": "안녕"}],
            "options": {"num_predict": 4},
        }
        t0 = time.perf_counter()
        r = self.client.post("/api/chat", json=body)
        if r.status_code == 400 and "think" in r.text:
            # 운영 코드(app/services/llm.py)는 항상 think=False를 보내므로 이 모델로는
            # 운영 코드가 그대로 동작하지 않는다. 실험에서는 think를 빼고 보낸다.
            self.think = None
            self.think_note = f"think=False 거부: {r.text.strip()[:160]}"
            body.pop("think")
            t0 = time.perf_counter()
            r = self.client.post("/api/chat", json=body)
        r.raise_for_status()
        b = r.json()
        return {
            "wall_s": round(time.perf_counter() - t0, 3),
            "load_s": round(b.get("load_duration", 0) / 1e9, 3),
            "think": self.think,
            "think_note": self.think_note,
        }

    # ---- LLM 프로토콜 ----
    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        options = {"temperature": 0, "num_predict": self.max_tokens}
        body: dict[str, Any] = {
            "model": self.model,
            "stream": True,
            "format": schema,
            "options": options,
            "messages": messages,
        }
        if self.think is not None:
            body["think"] = self.think
        rec: dict[str, Any] = {"model": self.model, "error": None}
        with self.lf.start_as_current_observation(
            name="ollama-chat",
            as_type="generation",
            model=self.model,
            model_parameters={**options, "think": str(self.think)},
            input=messages,
        ) as gen:
            started = datetime.now(UTC)
            t0 = time.perf_counter()
            ttft = None
            first_at = None
            parts: list[str] = []
            final: dict[str, Any] = {}
            try:
                with self.client.stream("POST", "/api/chat", json=body) as res:
                    res.raise_for_status()
                    for line in res.iter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        piece = (chunk.get("message") or {}).get("content") or ""
                        if piece and ttft is None:
                            ttft = time.perf_counter() - t0
                            first_at = datetime.now(UTC)
                        parts.append(piece)
                        if chunk.get("done"):
                            final = chunk
            except (httpx.HTTPError, ValueError) as e:
                rec["error"] = f"http: {e}"
            latency = time.perf_counter() - t0
            content = "".join(parts)
            ev_ns = final.get("eval_duration") or 0
            rec.update(
                {
                    "started": started.isoformat(),
                    "latency_s": round(latency, 3),
                    "ttft_s": round(ttft, 3) if ttft is not None else None,
                    "prompt_tokens": final.get("prompt_eval_count"),
                    "output_tokens": final.get("eval_count"),
                    "prompt_eval_s": round((final.get("prompt_eval_duration") or 0) / 1e9, 3),
                    "eval_s": round(ev_ns / 1e9, 3),
                    "load_s": round((final.get("load_duration") or 0) / 1e9, 3),
                    "tok_per_s": round(final["eval_count"] / (ev_ns / 1e9), 2)
                    if ev_ns and final.get("eval_count")
                    else None,
                    "done_reason": final.get("done_reason"),
                    "raw": content,
                }
            )
            parsed: Any = None
            if rec["error"] is None:
                if final.get("done_reason") == "length":
                    rec["error"] = f"length: {self.max_tokens}토큰에서 잘림"
                else:
                    try:
                        parsed = json.loads(content)
                    except ValueError as e:
                        rec["error"] = f"json: {e}"
            rec["json_ok"] = parsed is not None and isinstance(parsed, dict)
            if parsed is not None and not isinstance(parsed, dict):
                rec["error"] = "json: 객체가 아님"
            gen.update(
                output=content,
                completion_start_time=first_at,
                usage_details={
                    "input": rec["prompt_tokens"] or 0,
                    "output": rec["output_tokens"] or 0,
                },
                metadata={
                    "ttft_s": rec["ttft_s"],
                    "latency_s": rec["latency_s"],
                    "tok_per_s": rec["tok_per_s"],
                    "done_reason": rec["done_reason"],
                },
                **({"level": "ERROR", "status_message": rec["error"]} if rec["error"] else {}),
            )
            rec["parsed"] = parsed if rec["json_ok"] else None
            self.calls.append(rec)
            self.last = rec
            if rec["error"]:
                raise LLMError(f"{self.model} {rec['error']}")
            return parsed
