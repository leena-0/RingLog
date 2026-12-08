import pytest

from app.services.prompts import PROMPTS_DIR, PromptError, load_prompt, parse, versions

SLOTS = {"link_goals": {"goals", "items"}, "link_journal": {"goals", "journal"}}


@pytest.mark.parametrize(
    ("name", "version"),
    [(name, v) for name in SLOTS for v in versions(name)],
)
def test_every_prompt_file_loads(name: str, version: str) -> None:
    p = load_prompt(name, version)
    assert p.system and p.description
    assert p.slots == SLOTS[name]  # 코드가 넣는 자리와 같아야 한다
    assert p.label == f"{name}/{version}" and len(p.sha) == 8


def test_every_prompt_folder_is_known() -> None:
    folders = {p.name for p in PROMPTS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")}
    assert folders == set(SLOTS)


def test_settings_point_to_existing_versions() -> None:
    from app.core.config import settings

    assert settings.link_goals_prompt in versions("link_goals")
    assert settings.link_journal_prompt in versions("link_journal")


def test_parse_and_render() -> None:
    text = (
        "---\r\ndescription: 시험\r\n---\r\n## system\r\n너는 {JSON} 예시를 쓴다.\r\n"
        "## user\r\n{{goals}}\r\n\r\n{{ items }}\r\n"
    )
    p = parse(text, "x", "v1")
    assert p.description == "시험"
    assert p.system == "너는 {JSON} 예시를 쓴다."  # 한 겹 중괄호는 그대로
    assert p.render(goals="G", items="I") == "G\n\nI"
    with pytest.raises(PromptError, match="빠진 값"):
        p.render(goals="G")
    with pytest.raises(PromptError, match="모르는 값"):
        p.render(goals="G", items="I", extra="E")


def test_bad_files() -> None:
    with pytest.raises(PromptError, match="구역"):
        parse("## system\n시스템만 있음", "x", "v1")
    with pytest.raises(PromptError, match="닫히지"):
        parse("---\ndescription: x\n## system\na\n## user\nb", "x", "v1")
    with pytest.raises(PromptError, match="잘못된"):
        load_prompt("link_goals", "../secret")
    with pytest.raises(PromptError, match="파일 없음"):
        load_prompt("link_goals", "v999")
