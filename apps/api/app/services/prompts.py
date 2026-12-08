"""프롬프트 파일을 읽는다.

프롬프트는 코드가 아니라 `app/prompts/<이름>/<버전>.md` 파일에 둔다. 버전 파일을 새로 만들어
`.env`의 버전 설정(예: LINK_GOALS_PROMPT=v2)만 바꾸면 코드 수정 없이 프롬프트를 바꿀 수 있고,
`python -m app.evals.link_goals`로 버전끼리 정확도를 비교할 수 있다.

파일 형식:

    ---
    description: 한 줄 설명
    ---
    ## system
    시스템 프롬프트
    ## user
    {{goals}} 처럼 이중 중괄호 자리에 값이 들어가는 사용자 프롬프트

JSON 예시에 쓰는 한 겹 중괄호는 그대로 둔다. 이중 중괄호만 자리 표시다.
"""

import hashlib
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SECTION = re.compile(r"^##[ \t]+(system|user)[ \t]*$", re.MULTILINE)
_SLOT = re.compile(r"\{\{\s*(\w+)\s*\}\}")


class PromptError(Exception):
    """프롬프트 파일이 없거나 형식이 맞지 않는다."""


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    system: str
    user: str
    description: str = ""

    @property
    def label(self) -> str:
        """Langfuse 태그·실험 이름에 쓰는 이름. 예: link_goals/v2"""
        return f"{self.name}/{self.version}"

    @property
    def sha(self) -> str:
        """내용이 바뀌면 달라지는 짧은 지문. 같은 버전 이름으로 내용을 고쳤는지 구분한다."""
        return hashlib.sha256(f"{self.system}\0{self.user}".encode()).hexdigest()[:8]

    @property
    def slots(self) -> set[str]:
        return set(_SLOT.findall(self.user))

    def render(self, **values: str) -> str:
        """사용자 프롬프트의 자리에 값을 넣는다. 빠진 값이나 모르는 값이 있으면 오류."""
        missing, unknown = self.slots - values.keys(), values.keys() - self.slots
        if missing or unknown:
            raise PromptError(
                f"{self.label}: 빠진 값 {sorted(missing)}, 모르는 값 {sorted(unknown)}"
            )
        return _SLOT.sub(lambda m: values[m.group(1)], self.user)

    def metadata(self) -> dict[str, str]:
        return {"prompt": self.label, "prompt_sha": self.sha}


def parse(text: str, name: str, version: str) -> Prompt:
    text = text.replace("\r\n", "\n")
    description = ""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end < 0:
            raise PromptError(f"{name}/{version}: 머리말(---)이 닫히지 않음")
        for line in text[4:end].splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "description":
                description = value.strip()
        text = text[end + 5 :]
    parts = _SECTION.split(text)
    # ['머리말 뒤 앞부분', 'system', 본문, 'user', 본문]
    sections = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if not sections.get("system") or not sections.get("user"):
        raise PromptError(f"{name}/{version}: '## system'과 '## user' 구역이 모두 있어야 함")
    return Prompt(name, version, sections["system"], sections["user"], description)


@cache
def load_prompt(name: str, version: str) -> Prompt:
    if not _NAME.match(name) or not _NAME.match(version):
        raise PromptError(f"잘못된 프롬프트 이름: {name}/{version}")
    path = PROMPTS_DIR / name / f"{version}.md"
    if not path.is_file():
        raise PromptError(f"프롬프트 파일 없음: {path.relative_to(PROMPTS_DIR.parent)}")
    return parse(path.read_text(encoding="utf-8"), name, version)


def versions(name: str) -> list[str]:
    """그 프롬프트의 버전 목록 (파일 이름 순)."""
    return sorted(p.stem for p in (PROMPTS_DIR / name).glob("*.md"))
