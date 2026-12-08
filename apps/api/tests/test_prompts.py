import pytest

from app.services.prompts import PROMPTS_DIR, PromptError, load_prompt, parse


def test_prompt_folder_has_only_link_goals() -> None:
    assert sorted(p.name for p in PROMPTS_DIR.iterdir()) == ["link_goals.md"]


def test_link_goals_prompt_loads() -> None:
    p = load_prompt("link_goals")
    assert p.system and p.description
    assert p.slots == {"goals", "items"}  # 코드가 넣는 자리와 같아야 한다
    assert p.label == f"link_goals@{p.sha}" and len(p.sha) == 8


def test_parse_and_render() -> None:
    text = (
        "---\r\ndescription: 시험\r\n---\r\n## system\r\n너는 {JSON} 예시를 쓴다.\r\n"
        "## user\r\n{{goals}}\r\n\r\n{{ items }}\r\n"
    )
    p = parse(text, "x")
    assert p.description == "시험"
    assert p.system == "너는 {JSON} 예시를 쓴다."  # 한 겹 중괄호는 그대로
    assert p.render(goals="G", items="I") == "G\n\nI"
    with pytest.raises(PromptError, match="빠진 값"):
        p.render(goals="G")
    with pytest.raises(PromptError, match="모르는 값"):
        p.render(goals="G", items="I", extra="E")


def test_sha_changes_with_content() -> None:
    a = parse("## system\na\n## user\n{{goals}}", "x")
    b = parse("## system\nb\n## user\n{{goals}}", "x")
    assert a.sha != b.sha


def test_bad_files() -> None:
    with pytest.raises(PromptError, match="구역"):
        parse("## system\n시스템만 있음", "x")
    with pytest.raises(PromptError, match="닫히지"):
        parse("---\ndescription: x\n## system\na\n## user\nb", "x")
    with pytest.raises(PromptError, match="잘못된"):
        load_prompt("../secret")
    with pytest.raises(PromptError, match="파일 없음"):
        load_prompt("nope")
