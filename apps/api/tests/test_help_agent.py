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


class TestConversation:
    def test_start_asks_blocker_first(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        assert card.status == HelpCardStatus.CHATTING
        [first] = card.messages
        assert first.role == "assistant" and TITLE in first.text
        assert "어디에서 막혔나요" in first.text
        assert card.asked == {"blocker": 1, "tried": 1}
        assert card.last_asked == ["blocker", "tried"]

    def test_extracts_answers_and_moves_to_next_group(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(
            extract={
                "answers": {"blocker": "승인 요청이 30초 넘어 끊김", "stack": "스프링", "x": "?"}
            }
        )
        ready = help_agent.reply(session, llm, card, "승인 요청이 30초 넘어 끊겨요. 스프링 써요")
        assert not ready
        assert card.answers == {"blocker": "승인 요청이 30초 넘어 끊김", "stack": "스프링"}
        # 다음 질문은 상세 정보 묶음의 빈 항목 (필수 먼저)
        assert "상세 정보" in card.messages[-1].text and "계기" in card.messages[-1].text
        assert card.asked["motivation"] == 1 and "stack" not in card.asked
        assert card.last_asked == ["motivation", "period", "role"]

    def test_llm_failure_puts_answer_in_asked_target(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        help_agent.reply(session, llm_with(), card, "결제가 자꾸 끊겨요")
        assert card.answers == {"blocker": "결제가 자꾸 끊겨요"}
        # 다음 답은 이전에 못 받은 '시도해 본 것'이 아니라 방금 물어본 항목에 들어간다
        help_agent.reply(session, llm_with(), card, "실패율을 낮추려고 시작했어요")
        assert card.answers["motivation"] == "실패율을 낮추려고 시작했어요"
        assert "tried" not in card.answers

    def test_ready_when_required_filled_and_all_asked(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        everything = {t.key: f"{t.label} 답" for t in help_agent.TARGETS}
        assert help_agent.reply(session, llm_with(extract={"answers": everything}), card, "전부")
        assert "찾아볼게요" in card.messages[-1].text

    def test_question_budget(self, session: Session, world: dict) -> None:
        card = card_of(session, world["users"]["나"])
        llm = llm_with(extract={"answers": {}})
        answers = 0
        while not help_agent.reply(session, llm, card, "음…"):
            answers += 1
            assert answers < 10
        # 답을 못 해도 질문은 최대 6번 (+ 마지막 안내), 같은 항목은 두 번까지만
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
