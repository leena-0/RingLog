from datetime import date
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models import ItemType, LinkStatus
from app.reports.facts import ReportFacts, collect
from app.reports.narrative import (
    EVALUATION_SCHEMA,
    WEEKLY_SCHEMA,
    build_input,
    clean_text,
    drop_effects,
    validate_evaluation,
    validate_weekly,
    verify_narrative,
    write_narrative,
)
from app.reports.periods import quarter_period, week_of
from app.services.llm import LLMError
from tests.report_helpers import WEEK_START, Part, build_world, done, write


class FakeLLM:
    def __init__(self, out: Any = None, error: Exception | None = None) -> None:
        self.out, self.error = out, error
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> Any:
        self.calls.append((system, user))
        if self.error:
            raise self.error
        return self.out


class SeqLLM:
    """호출마다 차례로 답한다. 예외면 던진다."""

    def __init__(self, *outs: Any) -> None:
        self.outs = list(outs)
        self.calls: list[tuple[str, str, dict]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> Any:
        self.calls.append((system, user, schema))
        out = self.outs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    me, mate, guide, payment = w["me"], w["mate"], w["guide"], w["payment"]
    w["mon"] = write(
        session,
        me,
        WEEK_START,
        done("가이드 1장 작성", guide),
        done("재시도 로직 수정", payment),
    )
    w["tue"] = write(
        session,
        me,
        date(2026, 12, 1),
        done("고객 안내 문서 작성", guide, status=LinkStatus.PENDING),
        Part("테스트 서버가 느림", ItemType.BLOCKER, [(payment, LinkStatus.CONFIRMED)]),
        Part("스테이징 배포", ItemType.PLAN, [(payment, LinkStatus.CONFIRMED)]),
    )
    w["mate_j"] = write(session, mate, WEEK_START, done("타임아웃 로그 분석", payment))
    return w


@pytest.fixture
def facts(session: Session, w: dict) -> ReportFacts:
    return collect(session, w["me"].id, week_of(WEEK_START))


def ids(w: dict, key: str) -> list[int]:
    return [i.id for i in w[key].items]


class TestCleanText:
    NAMES = ["결제 안정화", "Q4 온보딩", "결제 실패율"]

    @pytest.mark.parametrize(
        "text",
        [
            "결제 안정화 작업을 진행했습니다.",
            "Q4 온보딩 목표의 가이드를 정리했습니다.",  # 이름 안의 숫자
            "가이드 1장을 작성했습니다.",  # 근거 원문에 있는 숫자
            "「결제 안정화」 목표에 집중했습니다.",  # 이름을 따옴표로 감쌈
            "결제 실패율 개선을 위한 준비 단계입니다.",
        ],
    )
    def test_allowed(self, text: str) -> None:
        assert clean_text(text, self.NAMES, ["가이드 1장 작성"]) == (text, [])

    @pytest.mark.parametrize(
        "text",
        [
            "이번 주 작업일은 3일입니다.",  # 근거에 없는 숫자
            "결제 실패율이 12% 낮아졌습니다.",
            "가이드 12장을 작성했습니다.",  # 원문 숫자는 1이지 12가 아니다
            '"재시도 로직을 고쳤다"고 적었습니다.',  # 원문 인용
            "#12 항목이 핵심입니다.",
            "item_id=5 를 보세요.",
            "결제 실패율이 두 자릿수 퍼센트 줄었습니다.",
        ],
    )
    def test_dropped(self, text: str) -> None:
        kept, dropped = clean_text(text, self.NAMES, ["가이드 1장 작성"])
        assert (kept, dropped) == ("", [text])

    def test_only_bad_sentence_is_removed(self) -> None:
        kept, dropped = clean_text("가이드를 정리했습니다. 작업일은 3일입니다.", self.NAMES, [])
        assert kept == "가이드를 정리했습니다."
        assert dropped == ["작업일은 3일입니다."]


class TestDropEffects:
    IMPROVED = ["결제 실패율"]

    @pytest.mark.parametrize(
        "text",
        [
            "신규 입사자의 이해도가 높아졌습니다.",
            "온보딩 만족도를 크게 향상시켰습니다.",
            "팀 생산성 향상에 기여했습니다.",
            "가이드 개편으로 문의가 줄어들었습니다.",
            "문서 품질이 개선되었습니다.",
            "성공적으로 온보딩을 마쳤습니다.",
            "결제 오류 안내 문서를 포함시켜 사용자 경험을 개선했습니다.",  # 결과 명사 + 개선
            "문서화를 위해 노력했으며, 피드백을 반영해 작업 효율성을 높였습니다.",  # 위해는 무관
            "온보딩 가이드 개선에 기여하며 문서를 정리했습니다.",
            "시스템의 사용성과 안정성을 동시에 개선했습니다.",  # 사이에 낀 말
            "컴포넌트 재사용성을 높여 개발 효율을 개선했습니다.",
        ],
    )
    def test_unverified_effect_is_dropped(self, text: str) -> None:
        assert drop_effects(text, ["가이드 1장 작성"], self.IMPROVED) == ("", [text])

    @pytest.mark.parametrize(
        ("text", "sources"),
        [
            ("재시도 로직을 개선했습니다.", []),  # 작업 서술
            ("가이드 1장을 작성했습니다.", []),
            ("신규 입사자 이해도 향상을 기대합니다.", []),  # 기대
            ("문의를 줄이기 위한 가이드를 썼습니다.", []),  # 목적
            ("결제 모듈의 안정성 향상을 위해 버그를 수정했습니다.", []),  # 효과 바로 뒤 목적
            ("가독성 개선 작업을 했습니다.", ["문서 가독성 개선"]),  # 원문에 있음
            ("결제 실패율이 감소했습니다.", []),  # 개선된 KPI를 가리킴
            ("응답 시간이 단축되었습니다.", ["배포 후 응답 시간 단축 확인"]),  # 원문에 있음
        ],
    )
    def test_supported_sentence_is_kept(self, text: str, sources: list[str]) -> None:
        assert drop_effects(text, sources, self.IMPROVED) == (text, [])

    def test_only_effect_sentence_is_removed(self) -> None:
        kept, dropped = drop_effects(
            "가이드 초안을 썼습니다. 이해도가 높아졌습니다.", [], self.IMPROVED
        )
        assert (kept, dropped) == ("가이드 초안을 썼습니다.", ["이해도가 높아졌습니다."])


class TestInput:
    def test_no_numbers_from_kpi_or_workdays(self, facts: ReportFacts) -> None:
        prompt = build_input(facts)
        for value in ["0.85", "1.2", "0.5", "150", "2026-11-30", "50.0"]:
            assert value not in prompt
        assert "가설: 재시도 개선 → 실패율 감소" in prompt
        assert "개선" in prompt

    def test_only_my_items(self, facts: ReportFacts, w: dict) -> None:
        prompt = build_input(facts)
        assert "타임아웃 로그 분석" not in prompt  # 동료 일지
        assert f"item_id={ids(w, 'mon')[0]}" in prompt
        assert "key=plan:" in prompt and "key=idle:" in prompt and "key=pending:" in prompt


class TestWeekly:
    def test_valid_output(self, facts: ReportFacts, w: dict) -> None:
        guide_item, payment_item = ids(w, "mon")
        pending_item, blocker_item, plan_item = ids(w, "tue")
        cands = {c.source: c.key for c in facts.priority_candidates()}
        n = validate_weekly(
            facts,
            {
                "highlights": [
                    {"did": "가이드 1장 초안을 마쳤습니다.", "item_ids": [guide_item]},
                    {"did": "재시도 로직을 고쳤습니다.", "item_ids": [payment_item, 9999]},
                    {"did": "확인 대기 항목도 성과입니다.", "item_ids": [pending_item]},
                    {"did": "작업일이 2일입니다.", "item_ids": [guide_item]},
                ],
                "goal_relations": [
                    {
                        "goal_id": w["payment"].id,
                        "stage": "실행",
                        "work": "재시도 로직을 고쳤습니다.",
                    },
                    {"goal_id": 9999, "stage": "준비", "work": ""},
                ],
                "priorities": [
                    {"text": "스테이징 배포부터 합니다.", "candidate_keys": [cands["plan"]]},
                    {"text": "새 일을 만듭니다.", "candidate_keys": ["plan:9999"]},
                ],
                "agenda": [
                    {
                        "text": "테스트 서버 문제를 논의합니다.",
                        "item_ids": [blocker_item],
                        "goal_ids": [],
                    },
                    {
                        "text": "디자인 시스템 목표 계획을 정합니다.",
                        "item_ids": [],
                        "goal_ids": [w["design"].id],
                    },
                    {"text": "근거 없는 주제", "item_ids": [], "goal_ids": []},
                ],
            },  # fmt: skip
        )
        assert [(c.text, [e.item_id for e in c.evidence]) for c in n.highlights] == [
            ("가이드 1장 초안을 마쳤습니다.", [guide_item]),
            ("재시도 로직을 고쳤습니다.", [payment_item]),  # 없는 ID는 빠진다
        ]
        assert n.highlights[0].evidence[0].quote == "가이드 1장 작성"  # 원문은 코드가 붙인다
        assert n.relations == {
            w["payment"].id: "이번 주는 실행 단계입니다. 재시도 로직을 고쳤습니다."
        }
        assert [(p.text, [c.key for c in p.candidates]) for p in n.priorities] == [
            ("스테이징 배포부터 합니다.", [cands["plan"]])
        ]
        assert [(a.text, a.goal_titles) for a in n.agenda] == [
            ("테스트 서버 문제를 논의합니다.", []),
            ("디자인 시스템 목표 계획을 정합니다.", ["디자인 시스템"]),
        ]
        reasons = {d["reason"] for d in n.dropped}
        assert {"고를 수 없는 항목 ID", "근거 항목 없음", "후보가 아닌 우선순위"} <= reasons
        assert "숫자·인용·식별자가 들어간 문장" in reasons

    @pytest.mark.parametrize("out", [{}, {"highlights": "x", "agenda": [1, None]}, []])
    def test_malformed_output_is_empty(self, facts: ReportFacts, out: Any) -> None:
        n = validate_weekly(facts, out if isinstance(out, dict) else {})
        assert (n.highlights, n.relations, n.priorities, n.agenda) == ([], {}, [], [])


class TestLimits:
    def test_relation_one_per_goal(self, facts: ReportFacts, w: dict) -> None:
        gid = w["payment"].id
        rows = [
            {"goal_id": gid, "stage": "준비", "work": ""},
            {"goal_id": gid, "stage": "적용", "work": ""},  # 같은 목표 두 번째
        ]
        n = validate_weekly(facts, {"goal_relations": rows})
        assert n.relations == {gid: "이번 주는 준비 단계입니다."}

    def test_relation_stage_follows_activity(self, facts: ReportFacts, w: dict) -> None:
        design, payment = w["design"].id, w["payment"].id
        n = validate_weekly(
            facts,
            {
                "goal_relations": [
                    # 활동 없는 목표: LLM이 단계를 골라도 활동 없음으로 쓴다
                    {"goal_id": design, "stage": "적용", "work": "배포했습니다."},
                    # 활동 있는 목표를 활동 없음이라 하면 버린다
                    {"goal_id": payment, "stage": "활동 없음", "work": ""},
                    {"goal_id": payment, "stage": "끝남", "work": ""},
                ]
            },
        )
        assert n.relations == {design: "이번 주는 관련 활동이 없습니다."}
        reasons = {d["reason"] for d in n.dropped}
        assert {"활동이 있는데 활동 없음으로 씀", "알 수 없는 단계"} <= reasons

    def test_relation_work_is_checked(self, facts: ReportFacts, w: dict) -> None:
        row = {"goal_id": w["payment"].id, "stage": "적용",
               "work": "재시도를 배포해 실패율이 낮아졌습니다. 테스트도 했습니다."}  # fmt: skip
        n = validate_weekly(facts, {"goal_relations": [row]})
        # 효과 단정 문장은 빠지고, 남은 문장도 한 문장만 쓴다
        assert n.relations[w["payment"].id] == "이번 주는 적용 단계입니다. 테스트도 했습니다."

    def test_highlight_is_one_sentence(self, facts: ReportFacts, w: dict) -> None:
        item = ids(w, "mon")[0]
        n = validate_weekly(
            facts,
            {"highlights": [{"did": "가이드를 썼습니다. 정말 잘했습니다.", "item_ids": [item]}]},
        )
        assert [c.text for c in n.highlights] == ["가이드를 썼습니다."]
        assert {"section": "highlights", "reason": "한 문장 초과",
                "value": "정말 잘했습니다."} in n.dropped  # fmt: skip

    def test_ids_are_capped_and_deduplicated(self, facts: ReportFacts, w: dict) -> None:
        item = ids(w, "mon")[0]
        n = validate_weekly(facts, {"highlights": [{"did": "성과", "item_ids": [item] * 500}]})
        assert len(n.highlights[0].evidence) == 1

    def test_schema_limits_arrays(self) -> None:
        """모델이 같은 ID를 끝없이 반복하지 않도록 모든 배열에 maxItems가 있다."""

        def arrays(node):
            if isinstance(node, dict):
                if node.get("type") == "array":
                    yield node
                for v in node.values():
                    yield from arrays(v)

        for schema in (WEEKLY_SCHEMA, EVALUATION_SCHEMA):
            found = list(arrays(schema))
            assert found and all("maxItems" in a for a in found)


class TestEvaluation:
    def test_impact_items_must_belong_to_goal(self, session: Session, w: dict) -> None:
        facts = collect(session, w["me"].id, quarter_period(w["q4"]))
        guide_item, payment_item = ids(w, "mon")
        n = validate_evaluation(
            facts,
            {
                "goal_impacts": [
                    {
                        "goal_id": w["guide"].id,
                        "actions": [
                            # 결제 항목은 이 목표 근거가 아니다
                            {"did": "가이드 초안을 만들었습니다.",
                             "item_ids": [guide_item, payment_item]},
                            {"did": "결제 로직을 고쳤습니다.", "item_ids": [payment_item]},
                        ],
                    }
                ],
                "goal_relations": [
                    {"goal_id": w["guide"].id, "stage": "실행", "work": ""},
                ],
                "review": [
                    {"aspect": "강점", "text": "분기 동안 꾸준히 작업했습니다.",
                     "item_ids": [payment_item]},
                                        {"aspect": "기여", "text": "팀 생산성 향상에 기여했습니다.",
                     "item_ids": [payment_item]},
                    {"aspect": "보완", "text": "디자인 시스템 목표를 시작해야 합니다.",
                     "item_ids": []},
                    {"aspect": "총평", "text": "좋았습니다.", "item_ids": []},
                ],
            },
        )  # fmt: skip
        assert [(c.text, [e.item_id for e in c.evidence]) for c in n.impacts[w["guide"].id]] == [
            ("가이드 초안을 만들었습니다.", [guide_item])
        ]
        assert n.relations[w["guide"].id] == "이번 분기는 실행 단계입니다."
        assert [(c.label, c.text) for c in n.review] == [
            ("강점", "분기 동안 꾸준히 작업했습니다."),
            ("보완", "디자인 시스템 목표를 시작해야 합니다."),  # 보완은 근거 없이도 된다
        ]
        reasons = {d["reason"] for d in n.dropped}
        assert {"근거 항목 없음", "확인되지 않은 효과 단정", "알 수 없는 문단 종류"} <= reasons

    def test_review_repeating_impact_is_dropped(self, session: Session, w: dict) -> None:
        facts = collect(session, w["me"].id, quarter_period(w["q4"]))
        guide_item = ids(w, "mon")[0]
        n = validate_evaluation(
            facts,
            {
                "goal_impacts": [
                    {"goal_id": w["guide"].id,
                     "actions": [{"did": "가이드 초안을 만들었습니다.",
                                  "item_ids": [guide_item]}]}
                ],
                "review": [
                    {"aspect": "기여", "text": "가이드 초안을  만들었습니다.",
                     "item_ids": [guide_item]},
                    {"aspect": "보완", "text": "기간 전체로 보면 꾸준했습니다.", "item_ids": []},
                ],
            },
        )  # fmt: skip
        assert [c.text for c in n.review] == ["기간 전체로 보면 꾸준했습니다."]


class TestWrite:
    def test_llm_failure_falls_back(self, facts: ReportFacts) -> None:
        llm = FakeLLM(error=LLMError("연결 실패"))
        n = write_narrative(facts, llm)
        assert (n.llm_ok, n.error, n.highlights) == (False, "연결 실패", [])

    def test_unexpected_error_falls_back(self, facts: ReportFacts) -> None:
        n = write_narrative(facts, FakeLLM(error=RuntimeError("boom")))
        assert not n.llm_ok

    def test_no_llm(self, facts: ReportFacts) -> None:
        assert not write_narrative(facts, None).llm_ok

    def test_uses_weekly_prompt(self, facts: ReportFacts) -> None:
        llm = FakeLLM(out={"highlights": [], "goal_relations": [], "priorities": [], "agenda": []})
        assert write_narrative(facts, llm).llm_ok
        assert "주간 리포트" in llm.calls[0][0]

    def test_nothing_to_write_skips_llm(self, session: Session, w: dict) -> None:
        facts = collect(session, w["mate"].id, week_of(date(2026, 10, 5)))
        facts.goals.clear()
        llm = FakeLLM(out={})
        assert not write_narrative(facts, llm).llm_ok and llm.calls == []


class TestVerify:
    def weekly_out(self, w: dict) -> dict:
        guide_item, payment_item = ids(w, "mon")
        return {
            "highlights": [
                {"did": "가이드 1장 초안을 썼습니다.", "item_ids": [guide_item]},
                {"did": "결제 모듈 전체를 다시 설계했습니다.", "item_ids": [payment_item]},
            ],
            "goal_relations": [
                {"goal_id": w["payment"].id, "stage": "실행", "work": "재시도 로직을 고쳤습니다."},
            ],
            "priorities": [],
            "agenda": [],
        }  # fmt: skip

    def test_rejected_sentences_are_removed(self, facts: ReportFacts, w: dict) -> None:
        # 판정할 문장: 1 가이드, 2 재설계, 3 관계 작업
        llm = SeqLLM(
            self.weekly_out(w),
            {"verdicts": [{"id": 1, "supported": True}, {"id": 2, "supported": False},
                          {"id": 3, "supported": False}]},
        )  # fmt: skip
        n = write_narrative(facts, llm)
        assert [c.text for c in n.highlights] == ["가이드 1장 초안을 썼습니다."]
        # 관계 문장은 작업 부분만 빠지고 등록 가설 문장은 남는다
        assert n.relations[w["payment"].id] == "이번 주는 실행 단계입니다."  # 작업 부분만 빠짐
        assert {"section": "highlights", "reason": "2차 검증: 근거로 확인되지 않음",
                "value": "결제 모듈 전체를 다시 설계했습니다.", "why": ""} in n.dropped  # fmt: skip

    def test_verifier_sees_evidence_and_has_bounded_schema(
        self, facts: ReportFacts, w: dict
    ) -> None:
        llm = SeqLLM(self.weekly_out(w), {"verdicts": []})
        write_narrative(facts, llm)
        system, prompt, schema = llm.calls[1]
        assert "검수자" in system
        assert "id=2 | 문장: 결제 모듈 전체를 다시 설계했습니다." in prompt
        assert "· 재시도 로직 수정" in prompt  # 그 문장이 고른 근거 원문
        verdict = schema["properties"]["verdicts"]
        assert verdict["maxItems"] == 3
        assert list(verdict["items"]["properties"]) == ["id", "reason", "supported"]  # 이유 먼저

    def test_missing_or_bad_verdicts_keep_sentences(self, facts: ReportFacts, w: dict) -> None:
        llm = SeqLLM(
            self.weekly_out(w),
            {"verdicts": [{"id": 99, "supported": False}, {"id": "2", "supported": False},
                          {"id": 1}]},
        )  # fmt: skip
        n = write_narrative(facts, llm)
        assert len(n.highlights) == 2 and n.verified is True

    def test_verifier_failure_keeps_rule_checked_text(self, facts: ReportFacts, w: dict) -> None:
        n = write_narrative(facts, SeqLLM(self.weekly_out(w), LLMError("시간 초과")))
        assert (n.llm_ok, n.verified, len(n.highlights)) == (True, False, 2)

    def test_nothing_to_verify_skips_call(self, facts: ReportFacts) -> None:
        llm = SeqLLM({"highlights": [], "goal_relations": [], "priorities": [], "agenda": []})
        n = write_narrative(facts, llm)
        assert len(llm.calls) == 1 and n.verified is None

    def test_evaluation_sections(self, session: Session, w: dict) -> None:
        facts = collect(session, w["me"].id, quarter_period(w["q4"]))
        guide_item = ids(w, "mon")[0]
        n = validate_evaluation(
            facts,
            {
                "goal_impacts": [
                    {"goal_id": w["guide"].id, "actions": [
                        {"did": "가이드 초안을 썼습니다.", "item_ids": [guide_item]},
                        {"did": "온보딩 세션을 운영했습니다.", "item_ids": [guide_item]},
                    ]}
                ],
                "review": [
                    {"aspect": "강점", "text": "문서화를 꾸준히 했습니다. 리더십이 뛰어납니다.",
                     "item_ids": [guide_item]},
                    {"aspect": "보완", "text": "디자인 시스템 목표를 시작해야 합니다.",
                     "item_ids": []},
                ],
            },
        )  # fmt: skip
        # 판정할 문장: 1 초안, 2 세션, 3 문서화, 4 리더십 (보완 문단은 판정하지 않음)
        llm = SeqLLM({"verdicts": [{"id": 2, "supported": False}, {"id": 4, "supported": False}]})
        verify_narrative(facts, n, llm)
        assert [c.text for c in n.impacts[w["guide"].id]] == ["가이드 초안을 썼습니다."]
        assert [c.text for c in n.review] == [
            "문서화를 꾸준히 했습니다.",
            "디자인 시스템 목표를 시작해야 합니다.",
        ]
        prompt = llm.calls[0][1]
        # 리뷰 문장은 기간 전체 근거(인정 항목 + 목표 현황)를 한 번만 넣고 가리킨다
        assert prompt.count("· 가이드 1장 작성") == 3  # 기간 전체 1번 + 임팩트 두 문장
        assert "목표 디자인 시스템: 이번 기간 활동 없음" in prompt
        assert prompt.count("근거: [기간 전체 근거]") == 2
        assert "디자인 시스템 목표를 시작해야" not in prompt  # 보완 문단은 판정하지 않는다


class TestReviewRepair:
    @pytest.fixture
    def q4(self, session: Session, w: dict) -> ReportFacts:
        return collect(session, w["me"].id, quarter_period(w["q4"]))

    def out(self, w: dict) -> dict:
        guide_item, payment_item = ids(w, "mon")
        return {
            "goal_impacts": [],
            "goal_relations": [],
            "review": [
                {"aspect": "보완", "text": "디자인 시스템 목표를 시작해야 합니다.", "item_ids": []},
                {"aspect": "강점",
                 "text": "가이드를 꾸준히 썼습니다. 가이드의 실용성을 높였습니다.",
                 "item_ids": [guide_item]},
                {"aspect": "기여", "text": "재시도 로직 개선으로 결제 안정성을 높였습니다.",
                 "item_ids": [payment_item]},
            ],
        }  # fmt: skip

    def test_effect_sentences_become_repair_jobs(self, q4: ReportFacts, w: dict) -> None:
        n = validate_evaluation(q4, self.out(w))
        assert [(r.aspect, r.kept, r.removed) for r in n.repairs] == [
            ("강점", "가이드를 꾸준히 썼습니다.", ["가이드의 실용성을 높였습니다."]),
            ("기여", "", ["재시도 로직 개선으로 결제 안정성을 높였습니다."]),
        ]
        # 고쳐 쓰기 전에도 남은 부분은 있고, 강점 → 기여 → 보완 순서다
        assert [(c.label, c.text) for c in n.review] == [
            ("강점", "가이드를 꾸준히 썼습니다."),
            ("보완", "디자인 시스템 목표를 시작해야 합니다."),
        ]

    def test_rewritten_sentences_are_checked_and_restored(self, q4: ReportFacts, w: dict) -> None:
        llm = SeqLLM(
            self.out(w),
            {"rewrites": [
                {"id": 1, "text": "리뷰를 받은 장을 바로 고치며 가이드를 썼습니다."},
                {"id": 2, "text": "재시도 로직을 고쳐 결제 품질을 크게 개선했습니다."},  # 또 효과
            ]},
            {"verdicts": []},
        )  # fmt: skip
        n = write_narrative(q4, llm)
        assert "효과·평가 표현" in llm.calls[1][0]
        assert "· 가이드 1장 작성" in llm.calls[1][1]  # 그 문단의 근거를 함께 준다
        assert [(c.label, c.text) for c in n.review] == [
            ("강점", "가이드를 꾸준히 썼습니다. 리뷰를 받은 장을 바로 고치며 가이드를 썼습니다."),
            ("보완", "디자인 시스템 목표를 시작해야 합니다."),
        ]
        failed = [d for d in n.dropped if d["reason"].startswith("고쳐 쓴 문장도")]
        assert [(d["reason"], d["value"]) for d in failed] == [
            (
                "고쳐 쓴 문장도 검증 통과 못 함: 확인되지 않은 효과 단정",
                "재시도 로직을 고쳐 결제 품질을 크게 개선했습니다.",
            )
        ]
        # 고쳐 쓴 문장도 2차 검증을 받는다
        assert "리뷰를 받은 장을 바로 고치며" in llm.calls[2][1]

    def test_new_paragraph_when_nothing_was_kept(self, q4: ReportFacts, w: dict) -> None:
        llm = SeqLLM(
            self.out(w),
            {"rewrites": [{"id": 2, "text": "결제 재시도 로직을 고쳤습니다."}]},
            {"verdicts": []},
        )
        n = write_narrative(q4, llm)
        assert ("기여", "결제 재시도 로직을 고쳤습니다.") in [(c.label, c.text) for c in n.review]

    def test_repair_failure_keeps_rule_checked_part(self, q4: ReportFacts, w: dict) -> None:
        n = write_narrative(q4, SeqLLM(self.out(w), LLMError("시간 초과"), {"verdicts": []}))
        assert [c.label for c in n.review] == ["강점", "보완"]

    def test_weekly_has_no_repair_call(self, facts: ReportFacts) -> None:
        llm = SeqLLM({"highlights": [], "goal_relations": [], "priorities": [], "agenda": []})
        write_narrative(facts, llm)
        assert len(llm.calls) == 1
