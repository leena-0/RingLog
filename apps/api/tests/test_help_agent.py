import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Flower, HelpCard, HelpCardStatus, ResolutionEmbedding, User
from app.services import help_agent
from app.services.embeddings import index_missing
from app.services.help_agent import (
    EXTRACT_SYSTEM,
    GUIDE_SYSTEM,
    REWRITE_SYSTEM,
    SUMMARY_SYSTEM,
    ChooseError,
)
from app.services.llm import LLMError
from tests.factories import member, write_solved
from tests.fakes import FakeEmbedder, ScriptedLLM

TITLE = "PG 결제 타임아웃"


@pytest.fixture
def world(session: Session) -> dict:
    u = {n: member(n) for n in ["나", "이예린", "박서연", "김민수"]}
    session.add_all(u.values())
    session.flush()
    r = {
        "r1": write_solved(
            session, u["이예린"], "PG 결제 승인 타임아웃", "타임아웃 10초, 재시도 2회"
        ),
        "r2": write_solved(session, u["이예린"], "PG 결제 에러 코드 제각각", "에러 코드표 매핑"),
        "r3": write_solved(
            session, u["이예린"], "결제 PG 타임아웃 로그 부족", "타임아웃 로그 추가"
        ),
        "r4": write_solved(session, u["박서연"], "결제 문의 타임아웃 분류", "문의 라벨 정리"),
        "private": write_solved(
            session, u["김민수"], "PG 결제 타임아웃", "비공개 해결", shared=False
        ),
        "mine": write_solved(session, u["나"], "PG 결제 타임아웃", "내 해결"),
        "far": write_solved(session, u["김민수"], "배포 설정 오류", "설정 체크리스트"),
    }
    session.commit()
    index_missing(session, FakeEmbedder())
    return {"users": u, "r": r}


def card_of(session: Session, me: User, title: str = TITLE) -> HelpCard:
    card = HelpCard(
        user_id=me.id,
        title=title,
        status=HelpCardStatus.DRAFT,
        answers={},
        asked={},
        last_asked=[],
        steps=[],
    )
    session.add(card)
    session.flush()
    help_agent.start(session, card)
    session.commit()
    return card


def llm_with(**by_stage):
    """단계별 응답. 값이 Exception이면 그 단계 LLM이 실패한다."""
    stage = {
        EXTRACT_SYSTEM: "extract",
        SUMMARY_SYSTEM: "summary",
        REWRITE_SYSTEM: "rewrite",
        GUIDE_SYSTEM: "guide",
    }

    def respond(system: str, _user: str, _schema: dict):
        out = by_stage.get(stage[system], LLMError("없음"))
        return out(_user) if callable(out) else out

    return ScriptedLLM(respond)


def judged(verdict: str = "valid", answers: dict | None = None, none=(), follow_up: str = ""):
    return {
        "verdict": verdict,
        "answers": answers or {},
        "none": list(none),
        "follow_up": follow_up,
    }


# 모든 항목의 답이 들어 있는 사용자 메시지. (저장 값은 사용자 답에 있는 내용이어야 한다)
EVERYTHING = " ".join(f"{t.label} 답" for t in help_agent.TARGETS)


def answer_all(_user: str, schema: dict) -> dict:
    """방금 물어본 항목(스키마에 있는 키)에 모두 답한다."""
    keys = schema["properties"]["answers"]["properties"]
    return judged(answers={k: f"{help_agent.BY_KEY[k].label} 답" for k in keys})


def llm_schema(**by_stage):
    """llm_with와 같지만 응답 함수가 (user, schema)를 받는다."""
    stage = {EXTRACT_SYSTEM: "extract", GUIDE_SYSTEM: "guide"}

    def respond(system: str, user: str, schema: dict):
        out = by_stage.get(stage.get(system, ""), LLMError("없음"))
        return out(user, schema) if callable(out) else out

    return ScriptedLLM(respond)


class TestConversation:
    def test_start_asks_blocker_first(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        assert card.status == HelpCardStatus.CHATTING
        [first] = card.messages
        assert first.role == "assistant" and TITLE in first.text
        assert "막힌 점을 여쭤볼게요" in first.text and "어디에서 막혔나요" in first.text
        assert card.asked == {"blocker": 1, "tried": 1}
        assert card.last_asked == ["blocker", "tried"]

    def test_saves_only_asked_items_and_moves_on(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(
            extract=judged(
                answers={
                    "blocker": "승인 요청이 30초 넘어 끊김",
                    "tried": "타임아웃 늘림",
                    "stack": "스프링",
                }
            )
        )
        ready = help_agent.reply(
            session, llm, card, "승인 요청이 30초 넘어 끊겨요. 타임아웃 늘려 봤어요. 스프링 써요"
        )
        assert not ready
        # 묻지 않은 항목(stack)은 저장하지 않는다 → 나중에 제대로 묻는다
        assert card.answers == {"blocker": "승인 요청이 30초 넘어 끊김", "tried": "타임아웃 늘림"}
        assert "상세 정보를 여쭤볼게요" in card.messages[-1].text
        assert card.last_asked == ["motivation", "stack", "period"]
        # LLM에는 방금 물어본 항목만 받는 스키마를 준다
        _, user = llm.calls[-1]
        assert "[방금 물어본 항목] blocker(막힌 점), tried(시도해 본 것)" in user

    @pytest.mark.parametrize("text", ["오늘 점심은 김치찌개 먹었어요", "음… 잘 모르겠어요", "네."])
    def test_invalid_answer_is_not_saved_and_asked_again(
        self, session: Session, world: dict, text: str
    ) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(
            extract=judged(
                "invalid",
                answers={"blocker": "결제가 안 됨"},  # invalid면 뭐가 와도 저장하지 않는다
                follow_up="맛있으셨겠어요! 지금 어떤 증상에서 막혔는지 알려 주실래요?",
            )
        )
        assert not help_agent.reply(session, llm, card, text)
        assert card.answers == {}
        assert card.last_asked == ["blocker", "tried"]
        assert card.asked == {"blocker": 2, "tried": 2}
        last = card.messages[-1].text
        assert last.startswith("맛있으셨겠어요!")
        assert "어디에서 막혔나요" in last and "시도해 본 것" in last  # 질문 목록은 항상 붙는다

    def test_llm_failure_saves_nothing_and_asks_again(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        help_agent.reply(session, llm_with(), card, "결제가 자꾸 끊겨요")
        assert card.answers == {}
        assert card.last_asked == ["blocker", "tried"]
        assert card.messages[-1].text.startswith("조금만 더 알려 주세요.")

    def test_none_answer_is_saved_and_not_asked_again(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(extract=judged(answers={"blocker": "승인이 끊김"}, none=["tried"]))
        help_agent.reply(session, llm, card, "승인이 끊겨요. 해 본 건 아직 없어요")
        assert card.answers == {"blocker": "승인이 끊김", "tried": help_agent.NONE_TEXT}
        assert card.last_asked == ["motivation", "stack", "period"]

    def test_partial_answer_asks_missing_required_only(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        help_agent.reply(session, llm_schema(extract=answer_all), card, EVERYTHING)
        # 상세 정보 묶음: 기간(선택)만 답함 → 계기·기술(필수)만 다시 묻는다
        llm = llm_with(extract=judged(answers={"period": "12월까지"}, follow_up="계기와 기술은요?"))
        help_agent.reply(session, llm, card, "12월까지 해요")
        assert card.last_asked == ["motivation", "stack"]
        # 부분 답에서는 LLM 문장 대신 규칙 질문으로 빠진 것만 묻는다
        assert card.messages[-1].text.startswith("진행 기간 정리했어요. 조금만 더 알려 주세요.")
        # 필수를 채우고 선택 항목만 빠지면 다시 묻지 않고 다음 묶음으로
        llm = llm_with(extract=judged(answers={"motivation": "실패율 줄이기", "stack": "스프링"}))
        help_agent.reply(session, llm, card, "실패율 줄이려고요. 스프링 써요")
        assert "담당 업무를 여쭤볼게요" in card.messages[-1].text

    def test_placeholders_and_title_copies_are_not_saved(
        self, session: Session, world: dict
    ) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(extract=judged(answers={"blocker": f"{TITLE}.", "tried": "미기록"}))
        help_agent.reply(session, llm, card, "네")
        assert card.answers == {}  # 뽑은 게 없으니 invalid로 보고 다시 묻는다
        assert card.last_asked == ["blocker", "tried"]

    def test_only_what_the_user_said_is_saved(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        text = "결제 승인 요청이 30초 넘어 끊겨요"
        llm = llm_with(
            extract=judged(
                answers={
                    "blocker": "결제 승인 요청이 30초 넘어 끊김",
                    "tried": "결제 승인 요청이 30초 넘어 끊김",  # 같은 문장을 두 항목에 → 앞만
                }
            )
        )
        help_agent.reply(session, llm, card, text)
        assert card.answers == {"blocker": "결제 승인 요청이 30초 넘어 끊김"}
        # 답에 없는 내용(이전 답이나 지어낸 것)은 버린다
        llm = llm_with(extract=judged(answers={"motivation": "매출을 두 배로 늘리기 위함"}))
        help_agent.reply(session, llm, card, "해 본 건 재시도 설정이에요")
        assert "motivation" not in card.answers

    def test_invalid_verdict_wins_over_extracted_text(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        text = "요즘 날씨가 추워져서 따뜻한 김치찌개가 당기더라고요"
        llm = llm_with(
            extract=judged("invalid", answers={"blocker": "날씨가 추워져서 따뜻한 김치찌개가 당김"})
        )
        help_agent.reply(session, llm, card, text)
        # 답에 있는 말이어도 질문에 대한 답이 아니면(invalid) 저장하지 않는다
        assert card.answers == {}
        assert card.last_asked == ["blocker", "tried"]

    def test_optional_item_is_asked_once(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_schema(extract=answer_all)
        for _ in range(3):  # 막힌 점, 상세 정보, 담당 업무
            help_agent.reply(session, llm, card, EVERYTHING)
        assert card.last_asked == ["role", "audience"]
        # 역할만 답하고 대상(선택)은 빠짐 → 대상은 다시 묻지 않고 다음 묶음으로
        help_agent.reply(
            session, llm_with(extract=judged(answers={"role": "역할·구성 답"})), card, EVERYTHING
        )
        assert card.last_asked == ["research", "result"]

    def test_not_knowing_is_not_an_answer(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        # 모델이 "잘 모름"을 답처럼 적어도 저장하지 않고, invalid 판단도 뒤집지 않는다
        llm = llm_with(extract=judged("invalid", answers={"blocker": "잘 모름", "tried": ""}))
        help_agent.reply(session, llm, card, "음… 잘 모르겠어요. 그냥 잘 안 돼요.")
        assert card.answers == {}
        assert card.last_asked == ["blocker", "tried"]

    def test_echoed_follow_up_falls_back_to_default(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        text = "오늘 점심은 회사 앞 김치찌개 집에서 먹었어요"
        llm = llm_with(extract=judged("invalid", follow_up=f"{text}. 어디서 막혔나요?"))
        help_agent.reply(session, llm, card, text)
        assert card.messages[-1].text.startswith("조금만 더 알려 주세요.")

    def test_ready_after_all_groups(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_schema(extract=answer_all)
        turns = 0
        while not help_agent.reply(session, llm, card, EVERYTHING):
            turns += 1
            assert turns < 10
        assert turns + 1 == 5  # 묶음 5번이면 끝 (질문 1~5)
        assert all(card.answers.get(t.key) for t in help_agent.TARGETS)
        assert "찾아볼게요" in card.messages[-1].text

    def test_invalid_answer_on_optional_item_is_asked_again(
        self, session: Session, world: dict
    ) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_schema(extract=answer_all)
        for _ in range(3):  # 막힌 점, 상세 정보, 담당 업무 → 필수는 다 참
            help_agent.reply(session, llm, card, EVERYTHING)
        assert card.last_asked == ["role", "audience"]
        help_agent.reply(session, llm_with(extract=judged("invalid")), card, "네.")
        # 선택 항목이어도 엉뚱한 답이면 대화를 끝내지 않고 다시 묻는다
        assert card.last_asked == ["role", "audience"]
        assert card.asked["role"] == 2

    def test_question_budget(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(extract=judged("invalid"))
        answers = 0
        while not help_agent.reply(session, llm, card, "음…"):
            answers += 1
            assert answers < 12
        # 답을 못 해도 질문은 최대 MAX_TURNS번 (+ 마지막 안내), 같은 항목은 두 번까지만
        assert sum(m.role == "assistant" for m in card.messages) <= help_agent.MAX_TURNS + 1
        assert max(card.asked.values()) <= help_agent.MAX_ASK


class TestSolutions:
    def test_finds_anonymized_solutions(self, session: Session, world: dict) -> None:
        r = world["r"]
        card = card_of(session, world["users"]["나"])
        card.answers = {"blocker": "PG 결제 타임아웃"}
        llm = llm_with(
            summary={
                "solutions": [
                    {
                        "id": r["r3"].id,
                        "title": "로그 추가",
                        "summary": "이예린님이 타임아웃 로그를 추가했어요",
                        "why": "타임아웃이라 같아요",
                    },
                    {"id": 9999, "title": "없는 경험", "summary": "x", "why": "x"},
                ]
            }
        )
        help_agent.find_solutions(session, llm, FakeEmbedder(), card)
        session.commit()

        # 본인·비공개 제외, 한 사람은 2개까지, 기준 미달 제외 → 예린 2개 + 서연 1개
        assert [s.resolution_id for s in card.solutions] == [r["r3"].id, r["r1"].id, r["r4"].id]
        first = card.solutions[0]
        assert first.title == "로그 추가"
        assert first.summary == "동료님이 타임아웃 로그를 추가했어요"  # 이름은 가린다
        # LLM이 빠뜨린 경험은 원문으로
        assert card.solutions[1].summary == "타임아웃 10초, 재시도 2회"
        assert card.status == HelpCardStatus.CHOOSING
        assert [s["name"] for s in card.steps][-3:] == [
            "상황 정리",
            "동료 해결 경험 검색",
            "해결 경험 정리",
        ]

    def test_rewrites_query_when_nothing_found(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"], title="로그인 화면 멈춤")
        llm = llm_with(rewrite={"queries": ["배포 설정 오류"]})
        help_agent.find_solutions(session, llm, FakeEmbedder(), card)
        assert [s.resolution_id for s in card.solutions] == [world["r"]["far"].id]
        assert any(s["name"] == "다른 표현으로 다시 검색" for s in card.steps)

    def test_no_solution_is_allowed(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"], title="회의실 예약")
        help_agent.find_solutions(session, llm_with(), FakeEmbedder(), card)
        assert card.solutions == [] and card.status == HelpCardStatus.CHOOSING


class TestChoose:
    def _ready(self, session: Session, world: dict) -> HelpCard:
        card = card_of(session, world["users"]["나"])
        card.answers = {"blocker": "PG 결제 타임아웃", "stack": "스프링"}
        help_agent.find_solutions(session, llm_with(), FakeEmbedder(), card)
        session.commit()
        return card

    def test_flower_for_solution_owner_and_report(self, session: Session, world: dict) -> None:
        card = self._ready(session, world)
        pick = card.solutions[1]  # 예린의 r1
        guide = {"headline": "타임아웃부터 늘려 보세요", "steps": ["a", "b", " "], "check": "c"}
        help_agent.choose(session, llm_with(guide=guide), card, pick.id)
        session.commit()

        [flower] = session.scalars(select(Flower)).all()
        assert flower.owner_user_id == world["users"]["이예린"].id
        assert (flower.topic, flower.problem_text) == (TITLE, "PG 결제 승인 타임아웃")
        assert flower.solution_text == "타임아웃 10초, 재시도 2회"
        assert pick.chosen and card.status == HelpCardStatus.REPORTED
        report = card.report
        assert report["guide"] == {
            "headline": "타임아웃부터 늘려 보세요",
            "steps": ["a", "b"],
            "check": "c",
        }
        assert report["solution"]["title"] == pick.title
        assert report["blocker"] == [{"label": "막힌 점", "text": "PG 결제 타임아웃"}]
        assert report["detail"] == [{"label": "기술·방법론·툴", "text": "스프링"}]

        with pytest.raises(ChooseError):  # 두 번 고를 수 없다 → 꽃도 한 송이
            help_agent.choose(session, llm_with(), card, pick.id)

    def test_long_guide_is_clipped(self, session: Session, world: dict) -> None:
        """LLM이 길게 써도 리포트에는 정해진 글자 수 안으로 줄여 저장한다."""
        card = self._ready(session, world)
        long = "타임아웃을 늘려 보세요 " * 40
        guide = {"headline": long, "steps": [long] * 8, "check": long}
        help_agent.choose(session, llm_with(guide=guide), card, card.solutions[0].id)
        g = card.report["guide"]
        assert len(g["headline"]) <= help_agent.GUIDE_HEADLINE_MAX and g["headline"].endswith("…")
        assert len(g["steps"]) == help_agent.GUIDE_STEPS
        assert all(len(s) <= help_agent.GUIDE_STEP_MAX for s in g["steps"])
        assert len(g["check"]) <= help_agent.GUIDE_CHECK_MAX
        for s in card.solutions:
            assert len(s.title) <= help_agent.SOLUTION_TITLE_MAX
            assert len(s.summary) <= help_agent.SOLUTION_SUMMARY_MAX

    def test_none_fits_gives_general_guide_without_flower(
        self, session: Session, world: dict
    ) -> None:
        card = self._ready(session, world)
        help_agent.choose(session, llm_with(), card, None)  # 가이드 LLM도 실패 → 기본 가이드
        assert session.scalars(select(Flower)).all() == []
        assert card.report["solution"] is None
        assert len(card.report["guide"]["steps"]) == 3

    def test_rejects_other_cards_solution_and_wrong_status(
        self, session: Session, world: dict
    ) -> None:
        card = self._ready(session, world)
        with pytest.raises(ChooseError):
            help_agent.choose(session, llm_with(), card, 9999)
        fresh = card_of(session, world["users"]["나"], title="새 카드")
        with pytest.raises(ChooseError):
            help_agent.choose(session, llm_with(), fresh, None)


def test_embeddings_follow_resolutions(session: Session, world: dict) -> None:
    assert len(session.scalars(select(ResolutionEmbedding)).all()) == 7
    assert index_missing(session, FakeEmbedder()) == 0
    session.delete(world["r"]["far"])
    session.commit()
    assert len(session.scalars(select(ResolutionEmbedding)).all()) == 6


def test_clip() -> None:
    assert help_agent.clip("  짧은   글 ", 10) == "짧은 글"
    out = help_agent.clip("가나다 라마바 사아자 차카타 파하", 12)
    assert len(out) <= 12 and out.endswith("…") and not out.endswith(" …")
