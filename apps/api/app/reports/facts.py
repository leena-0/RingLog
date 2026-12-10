"""리포트에 들어가는 숫자와 근거. 모두 DB에서 코드로 계산한다. LLM은 여기 숫자를 바꾸지 못한다.

인정 기준 (작업일과 성과)
- 확정(confirmed) 연결의 수행(done) 항목만 인정한다.
- 같은 사람·목표·날짜는 항목이 여러 개여도 작업일 1일이다. (services/workdays.py와 같은 규칙)
- 확인 대기(pending)·거절(rejected) 연결은 작업일·성과에서 빼고 부록에만 적는다.
- 어려움([문제])과 해결([해결]) 항목은 목표에 연결하지 않으므로 작업일·성과에 들어가지 않는다.
  [문제]·[해결] 한 쌍(Resolution)이 있으면 '해결', 없으면 '미해결'로 따로 보여준다.

접근 범위
- 리포트 주인(user_id)이 참여자인 목표만 다룬다.
- 인용·근거·LLM 입력에는 리포트 주인의 일지만 쓴다. 공동 목표라도 동료 일지 원문은 넣지 않는다.
  동료 기록은 건물 층수(작업일 합계) 숫자로만 반영된다.

기준 시점
- KPI 값과 층수는 기간 마지막 날 기준이다. (지난 기간 리포트를 나중에 만들어도 같은 값)
- 완료 기준 상태는 이력이 없어 생성 시점의 값이다.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    CompanyGoal,
    CriterionStatus,
    Department,
    Goal,
    GoalCriterion,
    GoalKind,
    GoalKpi,
    GoalLink,
    GoalMember,
    GoalStatus,
    ItemType,
    Journal,
    JournalItem,
    Kpi,
    KpiDirection,
    KpiRole,
    LinkStatus,
    Quarter,
    Resolution,
    User,
)
from app.reports.periods import Period, local_now
from app.services.kpis import Trend, change, progress
from app.services.workdays import WORK_DAYS_PER_FLOOR, work_days_query

RECOGNITION_RULE = (
    "확정(confirmed)된 목표 연결의 수행(done) 항목만 성과로 인정합니다. "
    "같은 사람·목표·날짜는 항목이 여러 개여도 작업일 1일로 셉니다. "
    "두 목표에 함께 연결된 항목은 목표마다 근거로 보여 주지만 인정 항목 합계에서는 한 번만 셉니다. "
    "확인 대기(pending)·거절(rejected) 연결은 작업일과 성과에서 빠지며 부록에 따로 적습니다. "
    "막힌 점([문제])과 해결 기록([해결])도 작업일과 성과에 넣지 않으며, 해결 기록이 없으면 "
    "미해결로 표시합니다."
)

EXCERPT_CONTEXT = 80  # 원문 발췌에서 강조 부분 앞뒤로 보여줄 최대 글자 수


# ---------- 원문 근거 ----------


@dataclass(frozen=True)
class Evidence:
    """일지 항목 하나의 원문 근거. quote = raw_text[start_offset:end_offset] (코드가 자름)."""

    item_id: int
    journal_id: int
    work_date: date
    item_type: ItemType
    quote: str
    before: str  # 강조 앞 문맥
    after: str  # 강조 뒤 문맥
    cut_before: bool  # 앞 문맥을 잘랐는지 (… 표시)
    cut_after: bool
    slack_url: str | None
    start: int = 0  # 원문에서 강조 시작 위치 (같은 일지 인용을 한 덩어리로 묶을 때 쓴다)

    @property
    def lo(self) -> int:
        return self.start - len(self.before)

    @property
    def hi(self) -> int:
        return self.start + len(self.quote) + len(self.after)


def span_ok(raw: str, start: int, end: int, text: str) -> bool:
    """저장된 위치가 원문 범위 안이고, 그 구간이 항목 문장과 같은지."""
    return 0 <= start < end <= len(raw) and raw[start:end] == text


_SLACK_CHANNEL = re.compile(r"^[CGD][A-Z0-9]{2,}$")
_SLACK_TS = re.compile(r"^\d+\.\d+$")


def slack_url(base: str | None, channel: str | None, ts: str | None) -> str | None:
    """Slack 메시지 링크. 워크스페이스 주소나 실제 채널 ID가 없으면(시드 데이터 등) None."""
    if not (base and channel and ts):
        return None
    if not _SLACK_CHANNEL.match(channel) or not _SLACK_TS.match(ts):
        return None
    return f"{base.rstrip('/')}/archives/{channel}/p{ts.replace('.', '')}"


_MARKER_ONLY = re.compile(r"^[\s\-*•◦▪]*(?:\d+[.)])?\s*$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def excerpt_bounds(raw: str, start: int, end: int) -> tuple[int, int]:
    """발췌 범위: 강조 부분이 있는 줄. 줄 앞쪽이 목록 기호뿐이고 윗줄이 덜 들여쓴 줄이면
    (묶음 제목, 섹션 제목) 윗줄까지 보여준다.

    한 줄이 길면 앞뒤 EXCERPT_CONTEXT 글자까지만 보여준다.
    """
    lo = raw.rfind("\n", 0, start) + 1
    if lo > 0 and _MARKER_ONLY.match(raw[lo:start]):
        prev = raw.rfind("\n", 0, lo - 1) + 1
        if _indent(raw[prev : lo - 1]) < _indent(raw[lo:start]):
            lo = prev
    hi = raw.find("\n", end)
    hi = len(raw) if hi < 0 else hi
    return max(lo, start - EXCERPT_CONTEXT), min(hi, end + EXCERPT_CONTEXT)


def evidence(item: JournalItem, base_url: str | None = None) -> Evidence | None:
    """원문 구간이 맞지 않으면 인용하지 않는다(None)."""
    j = item.journal
    raw, s, e = j.raw_text, item.start_offset, item.end_offset
    if not span_ok(raw, s, e, item.text):
        return None
    lo, hi = excerpt_bounds(raw, s, e)
    return Evidence(
        item_id=item.id,
        journal_id=j.id,
        work_date=j.work_date,
        item_type=item.item_type or ItemType.OTHER,
        quote=raw[s:e],
        before=raw[lo:s],
        after=raw[e:hi],
        cut_before=lo > 0,
        cut_after=hi < len(raw),
        slack_url=slack_url(base_url, j.slack_channel_id, j.slack_ts),
        start=s,
    )


@dataclass(frozen=True)
class QuoteBlock:
    """같은 일지의 인용을 한 번만 보여주는 덩어리. segments = (글, 강조 여부).

    한 일지 문장에서 항목 두 개를 뽑으면 같은 문단이 두 번 연달아 나왔다. 발췌 범위가 겹치는
    같은 일지 인용은 한 문단으로 합치고 각 항목을 강조한다.
    """

    segments: tuple[tuple[str, bool], ...]
    cut_before: bool
    cut_after: bool
    work_date: date
    item_ids: tuple[int, ...]
    slack_url: str | None


def merge_quotes(evs: list[Evidence]) -> list[QuoteBlock]:
    """순서를 지키며, 같은 일지에서 발췌 범위가 겹치거나 맞닿는 인용을 한 덩어리로 묶는다."""
    groups: list[list[Evidence]] = []
    for e in evs:
        for g in groups:
            if g[0].journal_id == e.journal_id and any(e.lo <= o.hi and o.lo <= e.hi for o in g):
                g.append(e)
                break
        else:
            groups.append([e])
    out = []
    for g in groups:
        g = sorted(dict.fromkeys(g), key=lambda e: e.start)
        lo, hi = min(e.lo for e in g), max(e.hi for e in g)
        text = [""] * (hi - lo)  # 원문 [lo, hi)를 발췌들로 다시 채운다
        for e in g:
            for i, ch in enumerate(e.before + e.quote + e.after):
                text[e.lo - lo + i] = ch
        marks = [False] * (hi - lo)
        for e in g:
            for i in range(e.start - lo, e.start - lo + len(e.quote)):
                marks[i] = True
        segments: list[tuple[str, bool]] = []
        for ch, m in zip(text, marks, strict=True):
            if segments and segments[-1][1] == m:
                segments[-1] = (segments[-1][0] + ch, m)
            else:
                segments.append((ch, m))
        first = min(g, key=lambda e: e.lo)
        last = max(g, key=lambda e: e.hi)
        out.append(
            QuoteBlock(
                segments=tuple(segments),
                cut_before=first.cut_before,
                cut_after=last.cut_after,
                work_date=g[0].work_date,
                item_ids=tuple(e.item_id for e in g),
                slack_url=g[0].slack_url,
            )
        )
    return out


# ---------- KPI ----------


@dataclass(frozen=True)
class KpiFacts:
    kpi_id: int
    name: str
    unit: str
    direction: KpiDirection
    role: KpiRole
    hypothesis: str | None
    baseline: float
    target: float
    current: float  # 기준일까지 마지막 측정값 (없으면 시작값)
    measured_on: date | None
    achievement_pct: float | None  # 측정 대상만. 소수 첫째 자리
    window_start_value: float  # 기간 직전 값
    delta: float  # 기간 변화량 = 기간 끝 값 - 기간 직전 값
    trend: Trend


def kpi_facts(link: GoalKpi, quarter: Quarter, period: Period) -> KpiFacts:
    """기간과 KPI 분기가 겹치는 구간으로 계산한다. (반기 리포트의 3분기 KPI는 3분기 끝 기준)"""
    kpi: Kpi = link.kpi
    start = max(period.start, quarter.start_date)
    end = min(period.end, quarter.end_date)
    p = progress(kpi, end)
    c = change(kpi, start, end)
    measured = link.role == KpiRole.MEASURED
    return KpiFacts(
        kpi_id=kpi.id,
        name=kpi.name,
        unit=kpi.unit,
        direction=kpi.direction,
        role=link.role,
        hypothesis=link.hypothesis,
        baseline=kpi.baseline,
        target=kpi.target,
        current=p.current,
        measured_on=p.measured_on,
        achievement_pct=round(p.achievement * 100, 1) if measured else None,
        window_start_value=c.start_value,
        delta=c.delta,
        trend=c.trend,
    )


# ---------- 목표 ----------


@dataclass(frozen=True)
class CriterionFacts:
    seq: int
    title: str
    status: CriterionStatus  # 본인(참여자) 보고
    done_at: datetime | None
    deliverable_url: str | None
    reported_by: str | None
    evidence: list[Evidence]  # 리포트 주인의 기간 내 근거만


@dataclass(frozen=True)
class LinkNote:
    """작업일에서 빠진 연결 (pending/rejected)."""

    evidence: Evidence | None
    item_id: int
    item_text: str
    work_date: date
    item_type: ItemType
    goal_id: int
    goal_title: str
    status: LinkStatus


@dataclass(frozen=True)
class PendingNote:
    """지금 우체통에서 확인을 기다리는 일지 항목 하나 (기간 무관). 후보 목표가 여럿일 수 있다."""

    item_id: int
    item_text: str
    work_date: date
    goal_titles: list[str]
    evidence: Evidence | None


@dataclass(frozen=True)
class StalledPlan:
    """기간 중 계획에 적었지만, 그 뒤 같은 일을 했다는 수행 기록이 없는 일."""

    text: str
    dates: list[date]  # 계획에 적은 날 (오래된 순)
    goal_titles: list[str]
    evidence: Evidence  # 마지막으로 계획에 적은 원문

    @property
    def times(self) -> int:
        return len(self.dates)


@dataclass
class GoalFacts:
    goal_id: int
    title: str
    kind: GoalKind
    is_shared: bool
    status: GoalStatus
    completed_at: datetime | None
    company_title: str | None
    done_criteria: str | None
    period_days: int = 0  # 기간 중 내 작업일
    my_total_days: int = 0  # 기간 끝까지 내 누적 작업일
    goal_total_days: int = 0  # 기간 끝까지 참여자 작업일 합 (건물)
    floors: int = 0  # 기간 끝 층수
    floors_before: int = 0  # 기간 시작 전 층수
    done_items: int = 0  # 기간 중 인정된 수행 항목 수
    done_by_date: list[tuple[date, list[Evidence]]] = field(default_factory=list)
    unquotable_items: int = 0  # 인정됐지만 원문 위치가 맞지 않아 인용하지 못한 항목 수
    kpis: list[KpiFacts] = field(default_factory=list)
    criteria: list[CriterionFacts] = field(default_factory=list)

    @property
    def floors_gained(self) -> int:
        return self.floors - self.floors_before

    @property
    def active_at_end(self) -> bool:
        return self.status != GoalStatus.COMPLETED


@dataclass(frozen=True)
class TaggedItem:
    """blocker/plan 항목과 연결된 목표 이름 (거절된 연결은 제외)."""

    evidence: Evidence
    goal_titles: list[str]


@dataclass(frozen=True)
class BlockerFacts:
    """막힌 점(어려움 항목)과 같은 일지의 해결 기록. 해결 기록은 작업일·성과가 아니다."""

    evidence: Evidence  # 막힌 점 원문
    goal_titles: list[str]
    solution: Evidence | None = None  # [해결] 원문. 없으면 미해결
    shared: bool = True  # False = 해결 경험을 막힌 일 도우미에 공유하지 않음 (비공개)

    @property
    def resolved(self) -> bool:
        return self.solution is not None


@dataclass(frozen=True)
class PriorityCandidate:
    """다음 주 우선순위 후보. 코드가 계산하고 LLM은 정리만 한다.

    같은 계획 문장을 여러 날 적었으면 한 후보로, 두 목표에 걸린 확인 대기 항목도 한 후보로 묶는다.
    """

    key: str  # plan:<첫 item_id> / idle:<goal_id> / pending:<item_id>
    source: str  # plan / idle / pending
    text: str
    goal_title: str | None  # 여러 목표면 쉼표로 잇는다
    item_ids: tuple[int, ...] = ()
    note: str | None = None  # 코드가 계산한 사실 (예: 계획 3번 · 수행 기록 없음)


@dataclass
class ReportFacts:
    user_id: int
    user_name: str
    department: str | None
    period: Period
    generated_at: datetime
    goals: list[GoalFacts]
    blockers: list[BlockerFacts]
    plans: list[TaggedItem]
    excluded: list[LinkNote]  # 기간 중 pending/rejected 연결
    pending_now: list[PendingNote]  # 지금 확인을 기다리는 내 항목 (기간 무관, 우체통과 같은 기준)
    item_counts: dict[str, int]  # 기간 중 내 항목 수 (유형별)
    recognized: dict[int, date]  # 인정된 수행 항목 (item_id → 날짜). 원문 확인 실패도 포함
    all_items: dict[int, Evidence]  # 기간 중 원문이 확인된 내 항목 (LLM이 고를 수 있는 ID)

    stalled_plans: list[StalledPlan] = field(default_factory=list)

    @property
    def pending_total(self) -> int:
        """지금 확인을 기다리는 일지 항목 수. 우체통 숫자와 같다 (후보 목표가 둘이어도 1건)."""
        return len(self.pending_now)

    @property
    def multi_goal_items(self) -> int:
        """두 목표 이상에 인정된 수행 항목 수. 목표별 인정 항목을 더하면 이만큼 더 많다."""
        counts: dict[int, int] = defaultdict(int)
        for g in self.goals:
            for _, evs in g.done_by_date:
                for e in evs:
                    counts[e.item_id] += 1
        return sum(1 for n in counts.values() if n > 1)

    @property
    def rejected_in_period(self) -> list[LinkNote]:
        return [n for n in self.excluded if n.status == LinkStatus.REJECTED]

    @property
    def total_period_days(self) -> int:
        """목표별 작업일 합. 같은 날 두 목표를 했으면 2일이다. (건물 층수 규칙과 같다)"""
        return sum(g.period_days for g in self.goals)

    @property
    def active_dates(self) -> int:
        """인정된 수행 항목이 있는 서로 다른 날짜 수."""
        return len(set(self.recognized.values()))

    @property
    def total_done_items(self) -> int:
        """인정된 수행 항목 수. 두 목표에 연결된 항목도 1개로 센다."""
        return len(self.recognized)

    @property
    def recognized_evidence(self) -> dict[int, Evidence]:
        return {i: self.all_items[i] for i in self.recognized if i in self.all_items}

    @property
    def idle_goals(self) -> list[GoalFacts]:
        """기간 중 내 작업일이 없는 진행 중 목표."""
        return [g for g in self.goals if g.active_at_end and g.period_days == 0]

    @property
    def resolved_blockers(self) -> list[BlockerFacts]:
        return [b for b in self.blockers if b.resolved]

    @property
    def unresolved_blockers(self) -> list[BlockerFacts]:
        return [b for b in self.blockers if not b.resolved]

    @property
    def resolution_evidence(self) -> dict[int, BlockerFacts]:
        """해결 항목 id → 그 막힌 점. 리뷰가 문제 해결을 근거로 쓸 때만 고를 수 있다."""
        return {b.solution.item_id: b for b in self.resolved_blockers if b.solution}

    @property
    def pending_in_period(self) -> list[LinkNote]:
        return [n for n in self.excluded if n.status == LinkStatus.PENDING]

    def priority_candidates(self) -> list[PriorityCandidate]:
        plans: dict[str, list[TaggedItem]] = {}
        for p in self.plans:
            plans.setdefault(p.evidence.quote.strip(), []).append(p)
        stalled = {_plan_key(sp.text): sp for sp in self.stalled_plans}
        out = []
        for text, group in plans.items():
            sp = stalled.get(_plan_key(text))
            out.append(
                PriorityCandidate(
                    f"plan:{group[0].evidence.item_id}",
                    "plan",
                    text,
                    ", ".join(dict.fromkeys(t for p in group for t in p.goal_titles)) or None,
                    tuple(p.evidence.item_id for p in group),
                    note=(
                        f"계획 {sp.times}번 · 수행 기록 없음" if sp.times > 1 else "수행 기록 없음"
                    )
                    if sp
                    else None,
                )
            )
        out += [
            PriorityCandidate(f"idle:{g.goal_id}", "idle", g.title, g.title)
            for g in self.idle_goals
        ]
        pending: dict[int, list[LinkNote]] = {}
        for n in self.pending_in_period:
            pending.setdefault(n.item_id, []).append(n)
        out += [
            PriorityCandidate(
                f"pending:{item_id}",
                "pending",
                notes[0].item_text,
                ", ".join(n.goal_title for n in notes),
                (item_id,),
            )
            for item_id, notes in pending.items()
        ]
        return out


def _goals_for(session: Session, user_id: int, period: Period) -> list[Goal]:
    """user가 참여자이고 기간과 분기가 겹치며, 기간 전에 완료되지 않은 목표."""
    goals = session.scalars(
        select(Goal)
        .join(GoalMember, GoalMember.goal_id == Goal.id)
        .join(Quarter, Quarter.id == Goal.quarter_id)
        .where(
            GoalMember.user_id == user_id,
            Quarter.start_date <= period.end,
            Quarter.end_date >= period.start,
        )
        .options(
            selectinload(Goal.kpi_links).selectinload(GoalKpi.kpi).selectinload(Kpi.measurements),
            selectinload(Goal.criteria)
            .selectinload(GoalCriterion.evidence)
            .selectinload(JournalItem.journal),
        )
        .order_by(Goal.quarter_id, Goal.id)
    ).all()
    return [g for g in goals if g.completed_at is None or g.completed_at.date() >= period.start]


def _work_day_rows(
    session: Session, goal_ids: list[int], until: date
) -> set[tuple[int, int, date]]:
    """until까지 참여자의 (goal_id, user_id, work_date). 참여자가 아닌 사람의 기록은 뺀다."""
    if not goal_ids:
        return set()
    query = (
        work_days_query()
        .join(
            GoalMember,
            and_(GoalMember.goal_id == GoalLink.goal_id, GoalMember.user_id == Journal.user_id),
        )
        .where(GoalLink.goal_id.in_(goal_ids), Journal.work_date <= until)
    )
    return {(g, u, d) for g, u, d in session.execute(query).all()}


def _my_items(session: Session, user_id: int, period: Period) -> list[JournalItem]:
    return list(
        session.scalars(
            select(JournalItem)
            .join(Journal, Journal.id == JournalItem.journal_id)
            .where(
                Journal.user_id == user_id,
                Journal.work_date >= period.start,
                Journal.work_date <= period.end,
            )
            .options(selectinload(JournalItem.links), selectinload(JournalItem.journal))
            .order_by(Journal.work_date, Journal.id, JournalItem.seq)
        )
    )


def pending_now(session: Session, user_id: int, base_url: str | None) -> list[PendingNote]:
    """지금 확인을 기다리는 내 일지 항목 (우체통 '확인 필요'와 같은 묶음: 항목마다 1건)."""
    rows = session.execute(
        select(GoalLink.journal_item_id, Goal.title)
        .join(Goal, Goal.id == GoalLink.goal_id)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(Journal.user_id == user_id, GoalLink.status == LinkStatus.PENDING)
        .order_by(Journal.work_date, JournalItem.id, GoalLink.confidence.desc())
    ).all()
    titles: dict[int, list[str]] = {}
    for item_id, title in rows:
        titles.setdefault(item_id, []).append(title)
    if not titles:
        return []
    items = {
        it.id: it
        for it in session.scalars(
            select(JournalItem)
            .where(JournalItem.id.in_(titles))
            .options(selectinload(JournalItem.journal))
        )
    }
    return [
        PendingNote(
            item_id=i,
            item_text=items[i].text,
            work_date=items[i].journal.work_date,
            goal_titles=t,
            evidence=evidence(items[i], base_url),
        )
        for i, t in titles.items()
    ]


_PLAN_TAIL = re.compile(r"\s*(?:할\s*)?(?:예정(?:입니다)?|계획(?:입니다)?)\s*[.。]?$")


def _plan_key(text: str) -> str:
    """계획 문장 비교용: '~ 할 예정' 꼬리와 공백을 뺀다."""
    return re.sub(r"\s+", "", _PLAN_TAIL.sub("", text.strip()))


STALE_AFTER_DAYS = (
    3  # 한 번만 적은 계획은 기간 끝에서 이만큼 지나도 수행 기록이 없을 때만 미뤄진 것으로 본다
)


def stalled_plans(
    plans: list["TaggedItem"], done: list[Evidence], until: date
) -> list[StalledPlan]:
    """계획에 적은 뒤 같은 날이나 그 뒤에 그 일을 했다는 수행 기록이 없는 계획.

    같은 일인지는 띄어쓰기를 뺀 문장이 서로를 포함하는지로 본다. (LLM 없이 코드로 계산)
    두 번 이상 적었거나, 한 번 적고 STALE_AFTER_DAYS일 넘게 지난 것만 넣는다.
    (금요일에 '다음 주에 할 일'로 적은 계획은 아직 미룬 것이 아니다)
    """
    groups: dict[str, list[TaggedItem]] = {}
    for p in plans:
        groups.setdefault(_plan_key(p.evidence.quote), []).append(p)
    out = []
    for key, group in groups.items():
        if not key:
            continue
        first = min(p.evidence.work_date for p in group)
        did = any(
            e.work_date >= first
            and (key in (k := re.sub(r"\s+", "", e.quote)) or (len(k) >= 4 and k in key))
            for e in done
        )
        if did:
            continue
        group = sorted(group, key=lambda p: p.evidence.work_date)
        dates = sorted({p.evidence.work_date for p in group})
        if len(dates) < 2 and (until - dates[-1]).days < STALE_AFTER_DAYS:
            continue
        out.append(
            StalledPlan(
                text=group[-1].evidence.quote.strip(),
                dates=dates,
                goal_titles=list(dict.fromkeys(t for p in group for t in p.goal_titles)),
                evidence=group[-1].evidence,
            )
        )
    return sorted(out, key=lambda s: (-s.times, s.dates[0]))


def collect(
    session: Session,
    user_id: int,
    period: Period,
    *,
    slack_base_url: str | None = None,
    now: datetime | None = None,
) -> ReportFacts:
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"사용자 {user_id}를 찾을 수 없습니다.")
    dept = session.get(Department, user.department_id) if user.department_id else None
    goals = _goals_for(session, user_id, period)
    goal_ids = [g.id for g in goals]
    quarters = {q.id: q for q in session.scalars(select(Quarter))}
    companies = dict(
        session.execute(
            select(CompanyGoal.id, CompanyGoal.title).where(
                CompanyGoal.id.in_([g.company_goal_id for g in goals if g.company_goal_id])
            )
        ).all()
    )
    reporters = dict(
        session.execute(
            select(User.id, User.name).where(
                User.id.in_({c.reported_by_id for g in goals for c in g.criteria} - {None})
            )
        ).all()
    )

    rows = _work_day_rows(session, goal_ids, period.end)
    before = period.start - timedelta(days=1)

    items = _my_items(session, user_id, period)
    all_items: dict[int, Evidence] = {}
    for it in items:
        ev = evidence(it, slack_base_url)
        if ev is not None:
            all_items[it.id] = ev

    goal_by_id = {g.id: g for g in goals}
    recognized: dict[int, date] = {}
    done_items: dict[int, list[JournalItem]] = defaultdict(list)
    excluded: list[LinkNote] = []
    blockers: list[BlockerFacts] = []
    plans: list[TaggedItem] = []
    # 내 [문제]·[해결] 쌍: 막힌 점 항목 id → 해결 경험
    pairs = {
        r.problem_item_id: r
        for r in session.scalars(
            select(Resolution).where(
                Resolution.user_id == user_id,
                Resolution.problem_item_id.in_([it.id for it in items]),
            )
        )
    }
    counts = {t.value: 0 for t in ItemType}
    for it in items:
        counts[(it.item_type or ItemType.OTHER).value] += 1
        links = [ln for ln in it.links if ln.goal_id in goal_by_id]
        for ln in links:
            if ln.status == LinkStatus.CONFIRMED and it.item_type == ItemType.DONE:
                done_items[ln.goal_id].append(it)
                recognized[it.id] = it.journal.work_date
            elif ln.status in (LinkStatus.PENDING, LinkStatus.REJECTED):
                excluded.append(
                    LinkNote(
                        evidence=all_items.get(it.id),
                        item_id=it.id,
                        item_text=it.text,
                        work_date=it.journal.work_date,
                        item_type=it.item_type or ItemType.OTHER,
                        goal_id=ln.goal_id,
                        goal_title=goal_by_id[ln.goal_id].title,
                        status=ln.status,
                    )
                )
        if it.item_type in (ItemType.BLOCKER, ItemType.PLAN) and it.id in all_items:
            titles = [
                goal_by_id[ln.goal_id].title for ln in links if ln.status != LinkStatus.REJECTED
            ]
            if it.item_type == ItemType.PLAN:
                plans.append(TaggedItem(all_items[it.id], titles))
                continue
            pair = pairs.get(it.id)
            solution = all_items.get(pair.solution_item_id) if pair else None
            blockers.append(
                BlockerFacts(all_items[it.id], titles, solution, pair.shared if pair else True)
            )

    out_goals: list[GoalFacts] = []
    for g in goals:
        g_rows = [(u, d) for gid, u, d in rows if gid == g.id]
        mine = [d for u, d in g_rows if u == user_id]
        total_at_end = len(g_rows)
        total_before = sum(1 for _, d in g_rows if d <= before)
        by_date: dict[date, list[Evidence]] = defaultdict(list)
        unquotable = 0
        for it in done_items[g.id]:
            ev = all_items.get(it.id)
            if ev is None:
                unquotable += 1
            else:
                by_date[ev.work_date].append(ev)
        quarter = quarters[g.quarter_id]
        out_goals.append(
            GoalFacts(
                goal_id=g.id,
                title=g.title,
                kind=g.kind,
                is_shared=g.is_shared,
                status=g.status,
                completed_at=g.completed_at,
                company_title=companies.get(g.company_goal_id),
                done_criteria=g.done_criteria,
                period_days=sum(1 for d in mine if period.contains(d)),
                my_total_days=len(mine),
                goal_total_days=total_at_end,
                floors=total_at_end // WORK_DAYS_PER_FLOOR,
                floors_before=total_before // WORK_DAYS_PER_FLOOR,
                done_items=len(done_items[g.id]),
                done_by_date=sorted(by_date.items()),
                unquotable_items=unquotable,
                kpis=[kpi_facts(link, quarter, period) for link in g.kpi_links],
                criteria=[
                    CriterionFacts(
                        seq=c.seq,
                        title=c.title,
                        status=c.status,
                        done_at=c.done_at,
                        deliverable_url=c.deliverable_url,
                        reported_by=reporters.get(c.reported_by_id),
                        evidence=[
                            all_items[i.id]
                            for i in c.evidence
                            if i.id in all_items  # 내 일지 + 기간 안 + 원문 확인된 것만
                        ],
                    )
                    for c in g.criteria
                ],
            )
        )

    return ReportFacts(
        user_id=user.id,
        user_name=user.name,
        department=dept.name if dept else None,
        period=period,
        generated_at=now or local_now(),
        goals=out_goals,
        blockers=blockers,
        plans=plans,
        excluded=excluded,
        pending_now=pending_now(session, user_id, slack_base_url),
        stalled_plans=stalled_plans(
            plans,
            [all_items[i] for i in recognized if i in all_items],
            min(period.end, (now or local_now()).date()),
        ),
        item_counts=counts,
        recognized=recognized,
        all_items=all_items,
    )


# ---------- 표시 형식 (숫자를 문자열로 만드는 곳도 코드 한 곳) ----------


def fmt_num(value: float, unit: str = "") -> str:
    v = round(value, 3)
    if v == int(v):
        text = f"{int(v):,}"
    else:
        text = f"{v:,.3f}".rstrip("0").rstrip(".")
    return f"{text}{unit}"


def fmt_delta(value: float, unit: str = "") -> str:
    """변화량. 단위가 %인 값의 차이는 퍼센트포인트(%p)다. (0.79% → 0.76%는 –0.03%p)"""
    if unit == "%":
        unit = "%p"
    if round(value, 3) == 0:
        return f"0{unit}"
    # 빼기는 – (U+2013). 수학 기호 U+2212는 리포트 글꼴(NanumGothic)에 없어서
    # 쓰면 다른 한글 글꼴이 함께 담겨 PDF가 커진다
    return ("+" if value > 0 else "–") + fmt_num(abs(value), unit)
