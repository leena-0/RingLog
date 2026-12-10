"""시연용 데이터.

    uv run alembic upgrade head
    uv run python -m app.seed           # 비어 있는 DB에만 넣는다
    uv run python -m app.seed --reset   # 기존 데이터를 지우고 다시 넣는다

- 회사 10M_Heroes(시연 Slack 워크스페이스)와 부서 3개(사업부, R&D, 경영관리).
  이나영·이예린은 경영관리, 박서연은 R&D. (시연 서버 데이터는 scripts/demo_seed.py가 따로 넣는다)
- 사용자 3명. 시연은 이나영(id=1) 기준으로 본다.
  이나영·이예린은 실제 Slack 멤버와 같은 이름이다. Slack ID는 비워 두고,
  처음 Slack 메시지가 오면 이름으로 연결한다. 로컬 시연에서 SLACK_LINK_BY_NAME=true일 때만.
  (app/slack/ingest.py)
- 2026년 1~4분기. 1~3분기는 나이테(과거 분기), 4분기가 현재 분기다.
- 4분기에는 다음 상황이 모두 들어 있다.
  개인 목표, 공동 목표, 최근 7일 작업 없는 목표(크레인 멈춤),
  계획만 적은 항목, 우체통 확인 대상(PENDING), 목표 밖 업무.
- 분기마다 KPI와 주간 더미 측정값이 있고, 모든 목표가 KPI에 연결되어 있다.
  연결마다 측정 대상/기여 대상을 정한다. 측정 대상 KPI가 있는 목표(결제 모듈 안정화,
  고객 문의 자동 분류)는 정량 목표로 KPI 측정값으로 진척을 보고, 모두 기여 대상인 목표는
  정성 목표로 완료 기준(상태·산출물·근거 일지)으로 진척을 본다.
  결제 모듈 안정화는 결제 실패율(측정)과 월매출(기여)이 섞여 있다.
- 일지는 사람마다 하루 한 건이다.
  이나영·이예린(HR팀)은 팀 형식(오늘 한 일 / 잘된 점 / 개선할 점 / 내일 계획)으로 쓰고
  가끔 형식 없이 쓴다. 박서연(다른 팀)은 형식 없이 쓴다.
"""

import argparse
import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import Base, SessionLocal
from app.models import (
    Company,
    CompanyGoal,
    CriterionStatus,
    Department,
    Goal,
    GoalCriterion,
    GoalKpi,
    GoalLink,
    GoalMember,
    GoalStatus,
    ItemType,
    Journal,
    JournalItem,
    Kpi,
    KpiDirection,
    KpiMeasurement,
    KpiRole,
    LinkSource,
    LinkStatus,
    Quarter,
    Resolution,
    User,
)

# 시연 기준일. 4분기 일지는 이 날짜까지 만든다.
# 시드를 넣은 날 기준이라, 시연 전날 --reset 하면 '최근 7일 작업'이 살아 있다.
TODAY = min(max(date.today(), date(2026, 12, 4)), date(2026, 12, 31))
SEED = 42
HR_TEAM = {"이나영", "이예린"}


# ---------- 일지 원문 만들기 ----------


class Section(StrEnum):
    TODAY = "오늘 한 일"
    GOOD = "잘된 점"
    HARD = "어려웠던 점 · 해결"  # [문제]·[해결] 쌍으로 쓴다
    PLAN = "내일 계획"


SECTION_TYPE = {
    Section.TODAY: ItemType.DONE,  # 목표 연결이 없으면 '목표 밖 업무'
    Section.GOOD: ItemType.OTHER,
    Section.HARD: ItemType.BLOCKER,
    Section.PLAN: ItemType.PLAN,
}


@dataclass
class Line:
    text: str
    section: Section
    goals: list[Goal] = field(default_factory=list)
    status: LinkStatus = LinkStatus.CONFIRMED
    span: tuple[int, int] = (0, 0)  # 원문 위치. build_raw가 채운다.
    kind: ItemType | None = None  # 섹션과 다른 유형일 때 (해결 항목)
    solution: "Line | None" = None  # [문제]의 [해결]. 없으면 '[해결] 아직'
    shared: bool = True  # False면 해결 끝에 (비공개)

    @property
    def item_type(self) -> ItemType:
        return self.kind or SECTION_TYPE[self.section]

    @classmethod
    def solved(cls, problem: str, solution: str, *, shared: bool = True) -> "Line":
        fix = cls(solution, Section.HARD, kind=ItemType.RESOLUTION)
        return cls(problem, Section.HARD, solution=fix, shared=shared)


class _Writer:
    """원문을 이어 쓰면서 항목이 들어간 위치를 기록한다."""

    def __init__(self) -> None:
        self.raw = ""

    def write(self, text: str) -> None:
        self.raw += text

    def item(self, line: Line) -> None:
        start = len(self.raw)
        self.raw += line.text
        line.span = (start, len(self.raw))


def _render_hr(lines: list[Line], w: _Writer) -> None:
    """HR팀 형식. 같은 목표 항목이 여럿이면 목표 이름 아래 하위 항목으로 묶는다."""
    for i, section in enumerate(Section):
        w.write(("\n" if i else "") + f"- {section}")
        in_section = [ln for ln in lines if ln.section == section]
        if not in_section:
            w.write("\n  1.")  # 빈 칸으로 남겨 둔 섹션
            continue
        groups: dict[str, list[Line]] = defaultdict(list)
        for ln in in_section:
            # 목표가 분명한 항목만 목표 이름 아래로 묶는다. (애매한 항목에 답을 주지 않도록)
            clear = len(ln.goals) == 1 and ln.status == LinkStatus.CONFIRMED
            key = ln.goals[0].title if clear and section == Section.TODAY else ln.text
            groups[key].append(ln)
        for n, (title, group) in enumerate(groups.items(), start=1):
            if section == Section.HARD:
                _render_problem(group[0], w, f"\n  {n}. ", "\n     ")
                continue
            if len(group) == 1:
                w.write(f"\n  {n}. ")
                w.item(group[0])
                continue
            w.write(f"\n  {n}. {title}")
            for ln in group:
                w.write("\n     - ")
                w.item(ln)


def _render_problem(ln: Line, w: _Writer, prefix: str, between: str) -> None:
    """[문제] … [해결] … 한 쌍. 해결이 없으면 '[해결] 아직'."""
    w.write(f"{prefix}[문제] ")
    w.item(ln)
    w.write(f"{between}[해결] ")
    if ln.solution is None:
        w.write("아직")
        return
    w.item(ln.solution)
    if not ln.shared:
        w.write(" (비공개)")


def _render_free(lines: list[Line], w: _Writer) -> None:
    """형식 없는 일지. 한 문단으로 이어 쓴다. (잘된 점은 보통 쓰지 않는다)"""

    def join(items: list[Line], prefix: str, suffix: str) -> None:
        if not items:
            return
        w.write(("" if not w.raw else " ") + prefix)
        for i, ln in enumerate(items):
            w.write(", " if i else "")
            w.item(ln)
        w.write(suffix)

    by = {s: [ln for ln in lines if ln.section == s] for s in Section}
    join(by[Section.TODAY], "오늘은 ", " 했습니다.")
    join([ln for ln in by[Section.HARD] if ln.solution is None], "", ".")
    for ln in by[Section.HARD]:  # 해결한 문제는 형식 없는 일지에서도 표시를 붙여 쓴다
        if ln.solution is not None:
            _render_problem(ln, w, "" if not w.raw else "\n", " ")
            w.write("\n")  # 해결은 줄 끝까지라 다음 문장은 새 줄에
    join(by[Section.PLAN], "내일은 ", " 할 예정입니다.")


def build_raw(lines: list[Line], style: str) -> tuple[str, list[Line]]:
    """일지 원문을 만들고, 원문에 실제로 들어간 항목만 원문 순서대로 돌려준다."""
    if style == "free":
        lines = [ln for ln in lines if ln.section != Section.GOOD]
    w = _Writer()
    (_render_hr if style == "hr" else _render_free)(lines, w)
    written = lines + [ln.solution for ln in lines if ln.solution is not None]
    return w.raw, sorted(written, key=lambda ln: ln.span)


class Diary:
    """사람·날짜별로 항목을 모았다가 하루 한 건의 일지로 저장한다."""

    def __init__(self, session: Session, rng: random.Random) -> None:
        self.session, self.rng = session, rng
        self.days: dict[tuple[int, date], list[Line]] = defaultdict(list)
        self.users: dict[int, User] = {}

    def add(self, user: User, day: date, lines: list[Line]) -> None:
        self.users[user.id] = user
        existing = self.days[(user.id, day)]
        seen = {ln.text for ln in existing}
        existing.extend(ln for ln in lines if ln.text not in seen)

    def worked_days(self, user: User) -> set[date]:
        return {day for uid, day in self.days if uid == user.id}

    def flush(self) -> None:
        for (uid, day), lines in sorted(self.days.items(), key=lambda kv: kv[0][::-1]):
            user = self.users[uid]
            if user.name in HR_TEAM:
                style = "hr" if self.rng.random() < 0.85 else "free"
            else:
                style = "free"
            self._save(user, day, lines, style)

    def _save(self, user: User, day: date, lines: list[Line], style: str) -> None:
        raw, items = build_raw(lines, style)
        sent_at = datetime(day.year, day.month, day.day, 18, self.rng.randint(0, 59))
        journal = Journal(
            user_id=user.id,
            slack_channel_id=f"SEED{user.id:04d}",
            slack_ts=f"{sent_at.timestamp():.6f}",
            raw_text=raw,
            work_date=day,
            processed_at=sent_at,
        )
        made: dict[int, JournalItem] = {}
        for seq, ln in enumerate(items):
            start, end = ln.span
            item = JournalItem(
                seq=seq, text=ln.text, start_offset=start, end_offset=end, item_type=ln.item_type
            )
            made[id(ln)] = item
            for goal in [] if ln.kind == ItemType.RESOLUTION else ln.goals:
                confirmed = ln.status == LinkStatus.CONFIRMED
                item.links.append(
                    GoalLink(
                        goal_id=goal.id,
                        status=ln.status,
                        source=LinkSource.AI,
                        confidence=round(
                            self.rng.uniform(0.85, 0.99)
                            if confirmed
                            else self.rng.uniform(0.45, 0.65),
                            2,
                        ),
                    )
                )
            journal.items.append(item)
        self.session.add(journal)
        for ln in items:
            if ln.solution is not None:
                self.session.add(
                    Resolution(
                        user_id=user.id,
                        problem_item=made[id(ln)],
                        solution_item=made[id(ln.solution)],
                        shared=ln.shared,
                    )
                )


# ---------- 기본 데이터 ----------


def weekdays(start: date, end: date) -> list[date]:
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def make_quarters(session: Session, company: Company) -> list[Quarter]:
    quarters = []
    for q in range(1, 5):
        start = date(2026, 3 * q - 2, 1)
        end = (date(2026, 3 * q + 1, 1) if q < 4 else date(2027, 1, 1)) - timedelta(days=1)
        quarters.append(
            Quarter(company_id=company.id, year=2026, quarter=q, start_date=start, end_date=end)
        )
    session.add_all(quarters)
    session.flush()
    return quarters


def make_departments(session: Session, company: Company) -> dict[str, Department]:
    departments = {
        code: Department(name=name, code=code, company_id=company.id)
        for name, code in [("사업부", "biz"), ("R&D", "rnd"), ("경영관리", "mgmt")]
    }
    session.add_all(departments.values())
    session.flush()
    return departments


@dataclass(frozen=True)
class KpiSpec:
    name: str
    unit: str
    direction: KpiDirection
    baseline: float
    target: float
    reached: float  # 마지막 측정일까지 시작값→목표값 중 간 비율 (더미 값)
    department: str  # 부서 code
    digits: int = 1  # 측정값 소수 자릿수
    description: str | None = None


def mondays(start: date, end: date) -> list[date]:
    first = start + timedelta(days=-start.weekday() % 7)
    return [first + timedelta(weeks=i) for i in range((end - first).days // 7 + 1)]


def make_kpi(
    session: Session,
    rng: random.Random,
    quarter: Quarter,
    departments: dict[str, Department],
    spec: KpiSpec,
    until: date,
) -> Kpi:
    """KPI와 매주 월요일 더미 측정값. 시작값에서 reached만큼 목표 쪽으로 움직이고 조금 흔들린다."""
    kpi = Kpi(
        quarter_id=quarter.id,
        department_id=departments[spec.department].id,
        name=spec.name,
        unit=spec.unit,
        direction=spec.direction,
        baseline=spec.baseline,
        target=spec.target,
        description=spec.description,
    )
    gap = spec.target - spec.baseline
    days = mondays(quarter.start_date, min(until, quarter.end_date))
    for i, day in enumerate(days, start=1):
        noise = 0 if i == len(days) else rng.uniform(-0.04, 0.04) * abs(gap)
        value = spec.baseline + gap * spec.reached * i / len(days) + noise
        kpi.measurements.append(KpiMeasurement(measured_on=day, value=round(value, spec.digits)))
    session.add(kpi)
    session.flush()
    return kpi


def make_goal(
    session: Session,
    quarter: Quarter,
    company: CompanyGoal,
    title: str,
    criteria: str,
    members: list[User],
    kpis: list[tuple[Kpi, KpiRole, str]],
    *,
    completed: bool = False,
) -> Goal:
    """kpis: (KPI, 측정/기여, 목표가 KPI를 움직이는 가설). 모든 목표는 KPI를 1개 이상 연결한다."""
    goal = Goal(
        quarter_id=quarter.id,
        company_goal_id=company.id,
        title=title,
        done_criteria=criteria,
        is_shared=len(members) > 1,
        status=GoalStatus.COMPLETED if completed else GoalStatus.IN_PROGRESS,
        created_by_id=members[0].id,
        completed_at=datetime.combine(quarter.end_date, datetime.min.time()) if completed else None,
        members=[GoalMember(user_id=u.id) for u in members],
        kpi_links=[GoalKpi(kpi_id=k.id, role=r, hypothesis=h) for k, r, h in kpis],
    )
    session.add(goal)
    session.flush()
    return goal


@dataclass(frozen=True)
class CriterionSpec:
    title: str
    status: CriterionStatus
    evidence: list[str] = field(default_factory=list)  # 근거로 붙일 일지 항목 문장
    deliverable_url: str | None = None


def add_criteria(session: Session, goal: Goal, specs: list[CriterionSpec]) -> None:
    """완료 기준을 만들고, 이 목표에 확정 연결된 일지 항목 중 문장이 맞는 것을 근거로 붙인다."""
    for seq, spec in enumerate(specs):
        evidence = list(
            session.scalars(
                select(JournalItem)
                .join(Journal)
                .join(GoalLink, GoalLink.journal_item_id == JournalItem.id)
                .where(
                    JournalItem.text.in_(spec.evidence),
                    GoalLink.goal_id == goal.id,
                    GoalLink.status == LinkStatus.CONFIRMED,
                )
                .order_by(Journal.work_date.desc())
                .limit(3)
            )
        )
        done = spec.status == CriterionStatus.DONE
        last_day = max((i.journal.work_date for i in evidence), default=None)
        goal.criteria.append(
            GoalCriterion(
                seq=seq,
                title=spec.title,
                status=spec.status,
                done_at=datetime.combine(last_day, datetime.min.time())
                if done and last_day
                else None,
                deliverable_url=spec.deliverable_url,
                reported_by_id=None if spec.status == CriterionStatus.TODO else goal.created_by_id,
                evidence=evidence,
            )
        )
    session.flush()


# 목표별 일지 문장 (수행, 내일 계획)
DONE_TEXTS: dict[str, list[str]] = {
    # 고객 온보딩 가이드 (상위 목표: 신규 고객 온보딩 경험 개선)
    "온보딩 가이드 리뉴얼": [
        "가이드 1장 '서비스 시작하기' 초안 작성",
        "리뷰 피드백 반영해서 2장 '첫 프로젝트 만들기' 수정",
        "가이드 3장 '팀원 초대하기' 초안 작성",
        "가이드 4장 '결제와 요금제' 초안 작성",
        "신규 고객 인터뷰 내용 목차에 반영",
        "가이드 스크린샷 최신 화면으로 교체",
        "온보딩 체크리스트 중복 항목 정리",
    ],
    # 기획(이나영)·고객성공(이예린)이 함께 하는 일. 개발 작업은 개발팀이 하고 여기에는 적지 않는다.
    "결제 모듈 안정화": [
        "결제 실패 유형별 원인 정리",
        "PG사 타임아웃 로그 분석 결과 공유",
        "결제 실패 재시도 정책 기획안 작성",
        "PG사와 오류 코드 대응 방안 협의",
        "결제 개선 QA 시나리오 작성",
        "환불 중복 건 고객 응대 절차 정리",
    ],
    "고객 문의 자동 분류": [
        "고객 문의 카테고리 기준 정리",
        "지난달 문의 데이터 라벨링",
        "분류 결과 검수 화면 기획",
    ],
    "사내 디자인 시스템 정리": [
        "버튼 컴포넌트 variant 정리",
        "색상 토큰 이름 규칙 초안 작성",
        "온보딩 화면 공통 컴포넌트 목록 작성",
    ],
    # 지난 분기
    "사내 위키 구조 개편": ["위키 카테고리 재분류", "오래된 위키 문서 정리", "위키 검색 태그 추가"],
    "FAQ 페이지 개선": ["FAQ 질문 수집", "FAQ 답변 초안 작성", "FAQ 검색 피드백 반영"],
    "장애 대응 매뉴얼 작성": ["장애 유형 분류", "DB 장애 대응 절차 작성", "장애 훈련 결과 반영"],
}
PLAN_TEXTS: dict[str, list[str]] = {
    "온보딩 가이드 리뉴얼": ["가이드 3장 리뷰 요청", "신규 고객 추가 인터뷰"],
    "결제 모듈 안정화": ["재시도 로직 스테이징 배포", "결제 실패율 대시보드 확인"],
    "고객 문의 자동 분류": ["라벨링 기준 팀 공유"],
    "사내 디자인 시스템 정리": ["공통 컴포넌트 문서화"],
}
GOOD_TEXTS = ["리뷰어 피드백이 빨리 와서 바로 반영함", "회의 전에 자료를 미리 공유해 논의가 짧았음"]
HARD_TEXTS = [
    "테스트 서버 응답이 느려 확인이 오래 걸림",
    "요구사항이 자주 바뀌어 일정 조정이 필요함",
]
OFF_GOAL_TEXTS = ["팀 주간 회의 참석", "다음 분기 로드맵 초안 회의", "분기 워크숍 장소 조사"]
# 어느 목표인지 애매한 문장 → 우체통 확인 대상
AMBIGUOUS_TEXTS = ["결제 오류 발생 시 고객 안내 문서 작성", "결제 화면 사용법 문서화"]


# 해결한 문제 (어려웠던 점 · 해결). 막힌 일 도우미가 이름 없이 보여 주는 동료 경험이다.
SOLVED: dict[str, list[tuple[str, str]]] = {
    "결제 모듈 안정화": [
        (
            "PG사 테스트 서버 응답이 느려 결제 승인 타임아웃 발생",
            "커넥션 타임아웃을 3초에서 10초로 늘리고, 실패하면 간격을 두고 2번 재시도"
            " → 승인 실패 0건",
        ),
        (
            "환불 API가 두 번 호출돼 중복 환불 발생",
            "환불 요청마다 멱등성 키를 붙이고, 같은 키로 다시 오면 첫 응답을 그대로 돌려주도록"
            " 수정",
        ),
        (
            "PG사마다 에러 코드가 달라 실패 원인 파악이 어려움",
            "PG사별 에러 코드를 공통 코드표로 매핑하고, 로그에 원본 코드도 같이 남김",
        ),
        (
            "스테이징과 운영의 결제 설정이 달라 배포 후 오류",
            "환경별 결제 설정을 체크리스트로 만들고 배포 전에 설정 차이를 비교하는 단계를 추가",
        ),
        (
            "배포 후 결제 오류가 늘었는데 롤백 기준이 없어 대응이 늦어짐",
            "결제 실패율이 2%를 넘으면 바로 이전 버전으로 되돌리는 기준과 롤백 체크리스트를 만들어"
            " 대응 시간을 40분에서 10분으로 줄임",
        ),
    ],
    "고객 문의 자동 분류": [
        (
            "문의 카테고리 기준이 사람마다 달라 라벨이 일치하지 않음",
            "헷갈리는 문의 예시 30개로 기준표를 만들고 2명이 교차 라벨링해 다른 것만 다시 논의"
            " → 일치율 92%",
        ),
        (
            "라벨링 데이터가 적어 분류 정확도가 낮음",
            "최근 3개월 문의를 더 모으고 비슷한 카테고리를 합쳐 12개를 7개로 줄임",
        ),
        (
            "비밀번호 재설정 같은 반복 문의 응대에 하루 2시간 넘게 씀",
            "많이 들어오는 문의 10개를 답변 템플릿과 FAQ로 만들고, 문의 접수 화면에 FAQ를 먼저 보여"
            " 줘서 응대 시간을 40% 줄임",
        ),
        (
            "야간 장애 알림이 너무 많아 중요한 알림을 놓침",
            "알림을 심각도 3단계로 나누고 가장 높은 단계만 바로 전화가 가게,"
            " 나머지는 아침 요약으로 받게 바꿈",
        ),
    ],
    "온보딩 가이드 리뉴얼": [
        (
            "신규 고객마다 막히는 부분이 달라 목차 정하기 어려움",
            "가입 3개월 이내 고객 5곳을 인터뷰해서 공통으로 막힌 순서대로 목차를 다시 배치",
        ),
    ],
}
# 온보딩 가이드 완료 기준. 근거는 그 장을 쓴 일지 문장이다. (app/seed.py·demo_seed.py 같이 쓴다)
# 산출물 링크는 넣지 않는다. 예시 주소(wiki.example.com)가 내보낸 리포트에 그대로 찍혔다.
GUIDE_CRITERIA = [
    CriterionSpec(
        "가이드 1~2장 초안 완성",
        CriterionStatus.DONE,
        [
            "가이드 1장 '서비스 시작하기' 초안 작성",
            "리뷰 피드백 반영해서 2장 '첫 프로젝트 만들기' 수정",
        ],
    ),
    CriterionSpec(
        "가이드 3~5장 초안 완성",
        CriterionStatus.IN_PROGRESS,
        ["가이드 3장 '팀원 초대하기' 초안 작성", "가이드 4장 '결제와 요금제' 초안 작성"],
    ),
    # 이름에 '완료'를 넣지 않는다. 상태(시작 전·완료)와 부딪힌다.
    CriterionSpec("신규 고객 3곳 사용성 검토", CriterionStatus.TODO),
]

# 비공개 해결 예시. 도우미가 쓰지 않는다.
PRIVATE_SOLVED = ("결제 장애 회고 일정이 계속 밀림", "팀장님께 회고를 주간 회의 고정 안건으로 요청")


def add_solved(diary: Diary, user: User, goal: Goal, since: date, pairs: list[Line]) -> None:
    """since 이후 이미 일한 날에 해결한 문제를 나눠 적는다. 작업일·층수는 바뀌지 않는다."""
    days = sorted(d for d in diary.worked_days(user) if d >= since)
    step = max(len(days) // (len(pairs) + 1), 1)
    for n, line in enumerate(pairs, start=1):
        line.goals = [goal]
        diary.add(user, days[min(n * step, len(days) - 1)], [line])


def fill_goal_days(
    diary: Diary,
    rng: random.Random,
    user: User,
    goal: Goal,
    days: list[date],
) -> None:
    """days마다 goal 작업을 일지에 적는다. 계획, 잘된 점, 어려움, 목표 밖 업무도 섞는다.

    같은 사람이 같은 목표의 같은 문장을 일주일 안에 다시 쓰지 않게 고른다.
    (리포트에 '2장 수정'이 이틀 걸러 또 나오면 같은 일을 두 번 센 것처럼 읽힌다)
    """
    last_used: dict[str, date] = {}

    def fresh(texts: list[str], day: date, skip: str | None = None) -> str:
        pool = [t for t in texts if t != skip]
        new = [t for t in pool if t not in last_used or (day - last_used[t]).days >= 7]
        text = rng.choice(new) if new else min(pool, key=lambda t: last_used[t])
        last_used[text] = day
        return text

    for day in sorted(days):
        texts = DONE_TEXTS[goal.title]
        first = fresh(texts, day)
        lines = [Line(first, Section.TODAY, [goal])]
        if rng.random() < 0.4:  # 같은 날 같은 목표에 여러 항목 → 작업일은 1일
            second = fresh(texts, day, skip=first)
            lines.append(Line(second, Section.TODAY, [goal]))
        if rng.random() < 0.15:
            lines.append(Line(rng.choice(OFF_GOAL_TEXTS), Section.TODAY))
        if rng.random() < 0.25:
            lines.append(Line(rng.choice(GOOD_TEXTS), Section.GOOD))
        if rng.random() < 0.2:
            lines.append(Line(rng.choice(HARD_TEXTS), Section.HARD, [goal]))
        if goal.title in PLAN_TEXTS and rng.random() < 0.5:
            lines.append(Line(rng.choice(PLAN_TEXTS[goal.title]), Section.PLAN, [goal]))
        diary.add(user, day, lines)


def pick(rng: random.Random, days: list[date], n: int) -> list[date]:
    return sorted(rng.sample(days, n))


INC, DEC = KpiDirection.INCREASE, KpiDirection.DECREASE
MEASURED, CONTRIB = KpiRole.MEASURED, KpiRole.CONTRIBUTION
TODO, DOING, DONE = CriterionStatus.TODO, CriterionStatus.IN_PROGRESS, CriterionStatus.DONE

# 지난 분기: (회사 목표, 목표, 완료 기준, 작업일, KPI, 가설, 완료 기준 항목).
# 모두 KPI를 기여 대상으로 둔 정성 목표이고 완료되었다.
PAST_GOALS = [
    (
        "업무 효율 개선",
        "사내 위키 구조 개편",
        "카테고리 3단계 이하로 정리",
        18,
        KpiSpec("사내 문서 검색 성공률", "%", INC, 62, 80, 1.05, "mgmt"),
        "위키 구조 개편 → 원하는 문서를 찾는 시간 단축 → 사내 문서 검색 성공률 상승",
        [
            CriterionSpec("위키 카테고리 3단계 이하로 재분류", DONE, ["위키 카테고리 재분류"]),
            CriterionSpec("오래된 위키 문서 정리", DONE, ["오래된 위키 문서 정리"]),
        ],
    ),
    (
        "고객 경험 개선",
        "FAQ 페이지 개선",
        "자주 묻는 질문 30개 정리",
        27,
        KpiSpec("월 고객 문의 건수", "건", DEC, 1800, 1400, 0.9, "biz", digits=0),
        "FAQ 개선 → 고객 셀프 해결 증가 → 월 고객 문의 건수 감소",
        [
            CriterionSpec(
                "자주 묻는 질문 30개 정리",
                DONE,
                ["FAQ 질문 수집", "FAQ 답변 초안 작성"],
            ),
        ],
    ),
    (
        "운영 안정성 강화",
        "장애 대응 매뉴얼 작성",
        "주요 장애 유형 10개 대응 절차",
        22,
        KpiSpec("장애 평균 복구 시간(MTTR)", "분", DEC, 95, 45, 1.1, "rnd", digits=0),
        "장애 대응 절차 표준화 → 대응 시간 단축 → 장애 평균 복구 시간 감소",
        [
            CriterionSpec(
                "주요 장애 유형 10개 대응 절차 작성",
                DONE,
                ["장애 유형 분류", "DB 장애 대응 절차 작성"],
            ),
            CriterionSpec("장애 훈련으로 절차 검증", DONE, ["장애 훈련 결과 반영"]),
        ],
    ),
]

# 현재 분기 KPI
Q4_KPIS = {
    "dau": KpiSpec("DAU", "명", INC, 52000, 60000, 0.55, "biz", digits=0),
    "churn": KpiSpec("신규 고객 30일 이탈률", "%", DEC, 38, 30, 0.45, "biz"),
    "payment": KpiSpec("결제 실패율", "%", DEC, 1.2, 0.5, 0.7, "rnd", digits=2),
    "revenue": KpiSpec("월매출", "억원", INC, 42, 48, 0.5, "biz"),
    "auto": KpiSpec("문의 자동 분류율", "%", INC, 0, 80, 0.4, "rnd"),
    "profit": KpiSpec("영업이익", "억원", INC, 6.0, 7.5, 0.4, "mgmt"),
}


def seed(session: Session) -> None:
    rng = random.Random(SEED)
    # KPI 더미 값은 따로 뽑는다. (일지 데이터가 KPI 때문에 바뀌지 않도록)
    kpi_rng = random.Random(SEED + 1)
    diary = Diary(session, rng)

    # 시연 워크스페이스. SLACK_TEAM_ID가 없으면 비워 두고, 첫 Slack 로그인이 채운다.
    company = Company(name="10M_Heroes", slack_team_id=settings.slack_team_id or None)
    session.add(company)
    session.flush()
    dept = make_departments(session, company)
    co = {"company_id": company.id}
    nayoung = User(name="이나영", department_id=dept["mgmt"].id, **co)
    yerin = User(name="이예린", department_id=dept["mgmt"].id, **co)
    seoyeon = User(name="박서연", department_id=dept["rnd"].id, **co)  # Slack에 없는 다른 팀 동료
    # 시연용 로그인이 가입 화면 없이 마을로 가도록 가입·동의를 마친 상태로 둔다.
    for user in (nayoung, yerin, seoyeon):
        user.signed_up_at = user.consented_at = datetime(2026, 10, 1, 9)
    # 캐릭터·땅·마을 이름도 골라 둔다 (온보딩 없이 마을이 보이게).
    # --keep-accounts면 실제 계정 값으로 바뀐다.
    for user, (person, hat, outfit, land, village) in zip(
        (nayoung, yerin, seoyeon),
        [
            ("girl1", "sprout", "mint", "forest", "이나영의 숲속"),
            ("girl2", "blossom", "pink", "blossom", "이예린의 마을"),
            ("girl1", "mushroom", "lemon", "autumn", "서연의 단풍 마을"),
        ],
        strict=True,
    ):
        user.person_id, user.character_id, user.outfit_id = person, hat, outfit
        user.land_id, user.village_name = land, village
    session.add_all([nayoung, yerin, seoyeon])
    session.flush()

    q1, q2, q3, q4 = make_quarters(session, company)

    # ----- 지난 분기 (나이테) -----
    past_criteria: list[tuple[Goal, list[CriterionSpec]]] = []
    for quarter, row in zip([q1, q2, q3], PAST_GOALS, strict=True):
        company_title, goal_title, criteria, n_days, kpi_spec, hypothesis, specs = row
        company = CompanyGoal(quarter_id=quarter.id, title=company_title)
        session.add(company)
        session.flush()
        kpi = make_kpi(session, kpi_rng, quarter, dept, kpi_spec, quarter.end_date)
        goal = make_goal(
            session,
            quarter,
            company,
            goal_title,
            criteria,
            [nayoung],
            [(kpi, CONTRIB, hypothesis)],
            completed=True,
        )
        past_criteria.append((goal, specs))
        days = pick(rng, weekdays(quarter.start_date, quarter.end_date), n_days)
        fill_goal_days(diary, rng, nayoung, goal, days)

    # ----- 현재 분기 -----
    onboarding_co = CompanyGoal(
        quarter_id=q4.id, title="신규 고객 온보딩 경험 개선", description="첫 30일 이탈률 낮추기"
    )
    payment_co = CompanyGoal(
        quarter_id=q4.id, title="결제 안정성 강화", description="결제 실패율 0.5% 이하"
    )
    session.add_all([onboarding_co, payment_co])
    session.flush()
    kpi = {key: make_kpi(session, kpi_rng, q4, dept, spec, TODAY) for key, spec in Q4_KPIS.items()}

    guide = make_goal(
        session,
        q4,
        onboarding_co,
        "온보딩 가이드 리뉴얼",
        "가이드 5장 완성 후 신규 고객 3곳 사용성 검토",
        [nayoung],
        [
            (
                kpi["churn"],
                CONTRIB,
                "온보딩 가이드 개선 → 초기 사용 혼란 감소 → 신규 고객 30일 이탈률 감소",
            ),
            (kpi["dau"], CONTRIB, "온보딩을 마친 고객 증가 → 꾸준히 쓰는 고객 증가 → DAU 증가"),
        ],
    )
    payment = make_goal(
        session,
        q4,
        payment_co,
        "결제 모듈 안정화",
        "결제 실패율 0.5% 이하 2주 유지",
        [nayoung, yerin],
        [
            (kpi["payment"], MEASURED, "재시도·타임아웃 로직 개선 → 결제 실패율 감소"),
            (kpi["revenue"], CONTRIB, "결제 실패 감소 → 결제 완료 건수 증가 → 월매출 증가"),
        ],
    )
    inquiry = make_goal(
        session,
        q4,
        onboarding_co,
        "고객 문의 자동 분류",
        "문의 80% 자동 분류",
        [seoyeon],
        [
            (
                kpi["auto"],
                MEASURED,
                "분류 기준 정리와 라벨링 → 자동 분류 정확도 향상 → 문의 자동 분류율 상승",
            )
        ],
    )
    design = make_goal(
        session,
        q4,
        onboarding_co,
        "사내 디자인 시스템 정리",
        "공통 컴포넌트 20개 문서화",
        [nayoung],
        [
            (
                kpi["churn"],
                CONTRIB,
                "온보딩 화면에 공통 컴포넌트 적용 → 화면마다 다르던 버튼·안내 통일"
                " → 신규 고객 30일 이탈률 감소",
            )
        ],
    )

    q4_days = weekdays(q4.start_date, TODAY)
    recent = [d for d in q4_days if d > TODAY - timedelta(days=7)]
    older = [d for d in q4_days if d not in recent]
    october = [d for d in older if d.month == 10]

    # 이나영: 온보딩 가이드 23일(4층), 결제 13일, 디자인 시스템 4일(10월 이후 멈춤)
    # 같은 날 여러 목표를 하면 한 일지에 같이 적힌다.
    fill_goal_days(diary, rng, nayoung, guide, pick(rng, older, 20) + recent[:3])
    fill_goal_days(diary, rng, nayoung, payment, pick(rng, older, 11) + recent[3:4])
    fill_goal_days(diary, rng, nayoung, design, pick(rng, october, 4))

    # 이예린: 결제 14일 → 공동 목표 합계 27일(5층)
    fill_goal_days(diary, rng, yerin, payment, pick(rng, older, 13) + recent[-1:])
    # 박서연: 문의 분류 8일
    fill_goal_days(diary, rng, seoyeon, inquiry, pick(rng, older, 8))

    # 해결한 문제: 이예린 결제 4건(+비공개 1건), 박서연 문의 2건, 이나영 온보딩 1건
    add_solved(
        diary,
        yerin,
        payment,
        q4.start_date,
        [Line.solved(p, f) for p, f in SOLVED["결제 모듈 안정화"]]
        + [Line.solved(*PRIVATE_SOLVED, shared=False)],
    )
    add_solved(
        diary,
        seoyeon,
        inquiry,
        q4.start_date,
        [Line.solved(p, f) for p, f in SOLVED["고객 문의 자동 분류"]],
    )
    add_solved(
        diary,
        nayoung,
        guide,
        q4.start_date,
        [Line.solved(p, f) for p, f in SOLVED["온보딩 가이드 리뉴얼"]],
    )

    # 한 항목이 개인·공동 목표 둘 다에 연결되는 경우
    diary.add(
        nayoung,
        recent[0],
        [Line("결제 오류 고객 안내 문구를 가이드에 추가", Section.TODAY, [guide, payment])],
    )
    # 애매한 연결 → 우체통 확인 대상
    for text, day in zip(AMBIGUOUS_TEXTS, recent[1:3], strict=True):
        diary.add(
            nayoung, day, [Line(text, Section.TODAY, [guide, payment], status=LinkStatus.PENDING)]
        )
    # 계획만 적은 목표 → 작업일로 세지 않음
    diary.add(
        nayoung, recent[-1], [Line("디자인 시스템 컴포넌트 목록 정리", Section.PLAN, [design])]
    )

    diary.flush()
    session.flush()

    # 완료 기준은 일지 항목을 근거로 붙이므로 일지를 저장한 뒤에 만든다.
    for goal, specs in past_criteria:
        add_criteria(session, goal, specs)
    add_criteria(
        session,
        guide,
        [
            *GUIDE_CRITERIA,
        ],
    )
    add_criteria(
        session,
        design,
        [
            CriterionSpec(
                "컴포넌트 목록과 이름 규칙 정리",
                DOING,
                ["버튼 컴포넌트 variant 정리", "색상 토큰 이름 규칙 초안 작성"],
            ),
            CriterionSpec("공통 컴포넌트 20개 문서화", TODO),
        ],
    )
    session.commit()


# --keep-accounts: 지우기 전에 실제 Slack 계정·워크스페이스 설치 정보를 기억했다가,
# 같은 이름의 시드 인물에 다시 붙인다. 그러면 같은 Slack 계정으로 로그인했을 때 시드 마을이 보이고,
# 봇 설치(토큰·일지 채널)도 그대로 남는다.
COMPANY_KEEP = (
    "name",
    "slack_team_id",
    "slack_team_domain",
    "slack_bot_token_enc",
    "slack_bot_user_id",
    "installed_by_slack_user_id",
    "installed_at",
    "journal_channel_id",
)
USER_KEEP = (
    "email",
    "email_verified_at",
    "slack_user_id",
    "role",
    "session_version",
    "person_id",
    "character_id",
    "outfit_id",
    "land_id",
    "village_name",
)


PROFILE_FIELDS = {"person_id", "character_id", "outfit_id", "land_id", "village_name"}


def snapshot_accounts(session: Session) -> tuple[dict | None, dict[str, dict]]:
    """Slack 워크스페이스와 이어진 첫 회사, 그 회사 사람들(이름별 첫 계정)의 로그인·꾸미기 정보."""
    company = session.scalar(
        select(Company).where(Company.slack_team_id.is_not(None)).order_by(Company.id)
    )
    if company is None:
        return None, {}
    kept = {k: getattr(company, k) for k in COMPANY_KEEP}
    users: dict[str, dict] = {}
    for u in session.scalars(select(User).where(User.company_id == company.id).order_by(User.id)):
        users.setdefault(u.name, {k: getattr(u, k) for k in USER_KEEP})
    return kept, users


def restore_accounts(
    session: Session, company_values: dict | None, users: dict[str, dict]
) -> list[str]:
    """시드 회사·인물에 기억해 둔 값을 붙인다. 시드에 없는 이름은 돌려준다."""
    company = session.scalar(select(Company).order_by(Company.id))
    if company is None:
        return list(users)
    if company_values:
        for k, v in company_values.items():
            setattr(company, k, v)
    missing = []
    for name, values in users.items():
        user = session.scalar(select(User).where(User.company_id == company.id, User.name == name))
        if user is None:
            missing.append(name)
            continue
        for k, v in values.items():
            # 꾸미기는 실제 계정에서 고른 값만 덮는다 (안 고른 칸은 시드 기본값 유지)
            if v is not None or k not in PROFILE_FIELDS:
                setattr(user, k, v)
    session.commit()
    return missing


def reset(session: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(delete(table))
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ringtopia 시연 데이터")
    parser.add_argument("--reset", action="store_true", help="기존 데이터를 지우고 다시 넣는다")
    parser.add_argument(
        "--keep-accounts",
        action="store_true",
        help="--reset과 함께: 실제 Slack 계정·봇 설치 정보를 같은 이름의 시드 인물에 다시 붙인다",
    )
    args = parser.parse_args()
    if args.keep_accounts and not args.reset:
        raise SystemExit("--keep-accounts는 --reset과 함께 써 주세요.")

    with SessionLocal() as session:
        company_values, accounts = snapshot_accounts(session) if args.keep_accounts else (None, {})
        if args.reset:
            reset(session)
        elif session.scalar(select(User.id).limit(1)) is not None:
            raise SystemExit("이미 데이터가 있습니다. 다시 넣으려면 --reset 을 붙이세요.")
        seed(session)
        if args.keep_accounts:
            missing = restore_accounts(session, company_values, accounts)
            joined = ", ".join(n for n in accounts if n not in missing) or "없음"
            print(f"계정을 이어 붙였습니다: {joined}")
            if missing:
                print(f"시드에 같은 이름이 없어 빠진 계정: {', '.join(missing)}")
        print("시연 데이터를 넣었습니다.")


if __name__ == "__main__":
    main()
