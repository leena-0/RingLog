# ruff: noqa: E501  (시연 문장이 길어 한 줄 길이 검사는 끈다)
"""배포 서버 시연 데이터. 실제 Slack 계정(이나영·이예린)과 봇 설치는 그대로 두고 나머지를 시연용으로 채운다.

    # 서버에서 (먼저 DB 백업)
    docker compose exec -T api python - < demo_seed.py

- 지금 DB의 회사(Slack 워크스페이스·봇 설치·일지 채널)와 사람 계정(이메일·Slack ID·역할·캐릭터·마을)을
  기억했다가, 모든 데이터를 지우고 시연 데이터를 넣은 뒤 같은 이름의 사람에게 다시 붙인다.
  그래서 같은 Slack 계정으로 로그인하면 시연 마을이 보인다. 캐릭터·가입 상태는 아래 촬영 설정을 따른다.
- 부서: 경영지원팀·서비스기획팀·개발팀·디자인팀·마케팅팀·고객성공팀
- 사람: 이나영(관리자, 서비스기획팀), 이예린(팀원, 고객성공팀), 박서연(개발팀), 김도윤(고객성공팀)
  이나영은 기획자라 고객 온보딩 가이드·결제 안정화 기획·디자인 시스템 정리를 맡는다.
  (경영지원팀으로 두면 결제 API·환불 버그 일을 하는 것처럼 보여 직무와 업무가 맞지 않았다)
- 시연: 관리자 이나영은 가입(부서 추가)·상위 목표 만들기만, 나머지는 팀원 이예린이 보여 준다.
  촬영 중 관리자가 상위 목표 3개를 새로 만들고, 이예린이 그 아래 '상담 지식베이스 정리'를 만든 뒤
  Slack 일지를 올린다. 그래서 이 목표와 그 상위 목표는 넣지 않는다.
- 2026년 1~3분기는 지난 분기(나이테), 4분기가 현재 분기.
- 4분기: 관리자가 정한 상위 목표 3개, KPI 8개(주간 측정값), 목표 8개
  (완공·공사 중·크레인 멈춤), 일지, 동료 해결 경험, 우체통 확인 대상.
- 방명록은 넣지 않는다 (촬영 중에 남긴다). 해결 노트는 이예린이 끝낸 카드 한 장(서연 정원에 꽃 한 송이)만 넣는다.
- 다음에 할 일: 해결 경험 검색 색인(python -m app.services.embeddings),
  분기 리포트(python -m app.reports.scheduler --once --now ...).

app/seed.py의 일지 생성 도구를 그대로 쓴다.
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import delete, select

from app import seed as S
from app.core.db import Base, SessionLocal
from app.models import (
    Company,
    CompanyGoal,
    CriterionStatus,
    Department,
    Flower,
    GoalStatus,
    HelpCard,
    HelpMessage,
    HelpSolution,
    JournalItem,
    LinkStatus,
    Resolution,
    User,
    UserRole,
)
from app.models.enums import HelpCardStatus

# 촬영 설정
# - 이나영·이예린 캐릭터·땅·마을 이름은 비워 둔다 → 로그인하면 온보딩부터 (촬영 중에 고른다)
# - 두 사람 다 가입 기록도 비워 둔다 → Slack 로그인 후 가입 화면부터
#   (관리자 이나영은 가입 화면에서 부서 추가를 보여 준다)
FRESH_PROFILE = {"이나영", "이예린"}
FRESH_SIGNUP = {"이나영", "이예린"}

DEPARTMENTS = [
    ("경영지원팀", "mgmt"),
    ("서비스기획팀", "plan"),
    ("개발팀", "dev"),
    ("디자인팀", "design"),
    ("마케팅팀", "mkt"),
    ("고객성공팀", "cs"),
]
# app/seed.py KPI 명세의 부서 code → 이 회사 부서
DEPT_ALIAS = {"biz": "plan", "rnd": "dev", "mgmt": "mgmt"}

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
USER_KEEP = ("email", "email_verified_at", "slack_user_id", "role", "session_version")
PROFILE_KEEP = ("person_id", "character_id", "outfit_id", "land_id", "village_name")

# 이름, 부서 code, 역할, (사람, 모자, 옷, 땅, 마을 이름)
PEOPLE = [
    ("이나영", "plan", UserRole.ADMIN, ("girl1", "sprout", "mint", "forest", "이나영의 숲속")),
    ("이예린", "cs", UserRole.MEMBER, ("girl2", "blossom", "pink", "blossom", "이예린의 마을")),
    (
        "박서연",
        "dev",
        UserRole.MEMBER,
        ("girl1", "mushroom", "lemon", "autumn", "서연의 단풍 마을"),
    ),
    ("김도윤", "cs", UserRole.MEMBER, ("boy1", "acorn", "sky", "snow", "도윤의 눈꽃 마을")),
]

# 지난 분기(나이테)에 더 넣는 완공 목표: (분기 번호, 사람, 목표 이름, 완료 기준, 작업일, 일지 문장 3개)
# 기존 분기별 목표(이나영 1개·이예린 1개)에 더해, 분기마다 3개 이상, 개수는 다르게 (합쳐서 이나영 3·4·5개, 이예린 4·3·4개).
# 같은 상위 목표·KPI 아래에 붙이고, 그 사람이 이미 일지를 쓴 날은 피해서 하루 일지가 두 건이 되지 않게 한다.
EXTRA_PAST_GOALS = [
    (
        1,
        "이나영",
        "신입 입사 안내 자료 정리",
        "입사 첫 주 안내 문서와 체크리스트를 만들어 팀 리뷰 후 공개",
        14,
        ["입사 첫 주 일정표 초안 작성", "계정 발급 체크리스트 정리", "신입 안내 문서 팀 리뷰 반영"],
    ),
    (
        1,
        "이나영",
        "분기 예산 집행 현황판 만들기",
        "부서별 예산 집행률을 한 시트에서 보고 월말에 공유",
        9,
        ["부서별 예산 항목 정리", "예산 집행률 시트 수식 작성", "월말 예산 현황 공유"],
    ),
    (
        1,
        "이예린",
        "환불 문의 답변 템플릿 정리",
        "환불 유형별 답변 템플릿을 만들어 팀이 같이 쓰기",
        15,
        ["환불 유형 분류 초안 작성", "환불 답변 템플릿 작성", "템플릿 팀 리뷰 반영"],
    ),
    (
        1,
        "이예린",
        "채팅 상담 운영 시간 안내 개선",
        "운영 시간 외 문의에 자동 안내 문구를 보내고 다음 날 우선 응대",
        7,
        ["운영 시간 외 안내 문구 작성", "자동 응답 설정 테스트", "다음 날 우선 응대 목록 정리"],
    ),
    (
        1,
        "이예린",
        "VIP 고객 응대 목록 정리",
        "VIP 고객 목록과 응대 담당자를 정리해 우선 응대 규칙 공유",
        8,
        ["VIP 고객 기준 정하기", "VIP 고객 목록 정리", "우선 응대 규칙 팀 공유"],
    ),
    (
        2,
        "이나영",
        "사내 공지 채널 정리",
        "공지 채널을 목적별로 나누고 채널 안내 문서를 공개",
        10,
        ["공지 채널 사용 현황 정리", "공지 채널 개편안 작성", "채널 안내 문서 공유"],
    ),
    (
        2,
        "이나영",
        "협력사 계약 문서 보관함 정리",
        "협력사 계약서를 한 폴더 규칙으로 모으고 만료일 알림 설정",
        12,
        ["협력사 계약서 목록 정리", "계약 문서 폴더 규칙 정하기", "계약 만료일 알림 설정"],
    ),
    (
        2,
        "이나영",
        "사무실 비품 관리 시트 정리",
        "비품 신청·재고를 한 시트로 모으고 월초에 재고 점검",
        6,
        ["비품 신청 양식 정리", "비품 재고 시트 만들기", "월초 비품 재고 점검"],
    ),
    (
        2,
        "이예린",
        "상담원 교육 자료 개편",
        "신규 상담원 교육 자료를 사례 중심으로 다시 쓰고 교육에 적용",
        16,
        ["교육 자료 목차 다시 짜기", "상담 사례 10개 정리", "신규 상담원 교육 진행"],
    ),
    (
        2,
        "이예린",
        "불만 고객 응대 가이드 작성",
        "불만 유형별 응대 순서를 정리해 팀 리뷰 후 공개",
        9,
        ["불만 문의 유형 정리", "불만 고객 응대 순서 작성", "응대 가이드 팀 리뷰 반영"],
    ),
    (
        3,
        "이나영",
        "연말 성과 평가 양식 개편",
        "성과 평가 양식을 목표·근거 중심으로 바꾸고 팀장 리뷰 완료",
        13,
        ["기존 평가 양식 문제점 정리", "목표·근거 중심 평가 양식 초안", "팀장 리뷰 의견 반영"],
    ),
    (
        3,
        "이나영",
        "사내 설문 운영 프로세스 정리",
        "사내 설문 요청부터 결과 공유까지 순서를 문서로 정리",
        8,
        ["사내 설문 요청 흐름 정리", "설문 결과 공유 양식 작성", "설문 운영 문서 공개"],
    ),
    (
        3,
        "이나영",
        "사내 교육 신청 절차 간소화",
        "교육 신청을 한 양식으로 받고 승인까지 3일 안에 끝내기",
        7,
        ["교육 신청 흐름 정리", "교육 신청 양식 하나로 합치기", "승인 절차 안내 공유"],
    ),
    (
        3,
        "이나영",
        "부서별 연락망 정리",
        "부서별 담당자 연락망을 한 문서로 모아 분기마다 갱신",
        5,
        ["부서별 담당자 목록 받기", "연락망 문서 정리", "연락망 공유 채널 고정"],
    ),
    (
        3,
        "이예린",
        "결제 문의 응대 스크립트 정비",
        "결제 실패·이중 결제 문의 스크립트를 최신 정책에 맞게 고치기",
        14,
        ["결제 문의 유형 다시 정리", "이중 결제 응대 스크립트 수정", "스크립트 팀 공유"],
    ),
    (
        3,
        "이예린",
        "상담 품질 점검표 도입",
        "상담 품질 점검표를 만들어 매주 5건씩 점검",
        10,
        ["상담 품질 점검 항목 정리", "주간 상담 품질 점검 진행", "점검 결과 팀 공유"],
    ),
    (
        3,
        "이예린",
        "주말 문의 응대 기준 정리",
        "주말에 바로 답할 긴급 문의 기준을 정하고 당번표에 반영",
        8,
        ["주말 긴급 문의 유형 정리", "주말 응대 기준 문서 작성", "당번표에 응대 기준 반영"],
    ),
]

# 새 목표의 일지 문장 (app/seed.py 사전에 보탠다)
S.DONE_TEXTS.update({title: texts for *_, title, _criteria, _days, texts in EXTRA_PAST_GOALS})
S.DONE_TEXTS.update(
    {
        "신규 고객 FAQ 개편": [
            "자주 묻는 질문 상위 30개 정리",
            "FAQ 답변 쉬운 말로 다시 쓰기",
            "FAQ 검색어 태그 추가",
        ],
        "고객 문의 응대 매뉴얼 개편": [
            "문의 유형별 응대 순서 정리",
            "환불 문의 답변 템플릿 작성",
            "매뉴얼 팀 리뷰 반영",
        ],
        "VOC 주간 리포트 자동화": [
            "VOC 태그 기준 정리",
            "주간 VOC 집계 쿼리 작성",
            "VOC 리포트 시트 템플릿 제작",
        ],
        "1차 응답 시간 단축": [
            "문의 접수 알림 채널 정리",
            "응답 대기 문의 우선순위 규칙 작성",
            "주말 당번표 개선",
        ],
        "VOC 분류 체계 정리": [
            "VOC 카테고리 초안 작성",
            "지난 분기 VOC 재분류",
            "분류 기준 팀 공유",
        ],
        "상담 이력 태그 정리": [
            "상담 이력 태그 초안 작성",
            "지난달 상담 이력 태그 달기",
            "태그 기준 팀 공유",
        ],
        "상담 지식베이스 정리": [
            "자주 쓰는 답변 지식베이스로 옮기기",
            "지식베이스 문서 목차 정리",
            "오래된 답변 문서 정리",
        ],
        "고객 만족도 설문 개편": [
            "설문 문항 줄이기",
            "설문 발송 시점 변경",
            "설문 결과 대시보드 정리",
        ],
    }
)
S.PLAN_TEXTS.update(
    {
        "VOC 주간 리포트 자동화": ["VOC 리포트 자동 발송 테스트"],
        "1차 응답 시간 단축": ["응답 시간 지표 대시보드 확인"],
    }
)
EXTRA_SOLVED = {
    "결제 모듈 안정화": [
        (
            "배포 후 결제 오류가 늘었는데 롤백 기준이 없어 대응이 늦어짐",
            "결제 실패율이 2%를 넘으면 바로 이전 버전으로 되돌리는 기준과 롤백 체크리스트를 만들어"
            " 대응 시간을 40분에서 10분으로 줄임",
        ),
    ],
    "고객 문의 자동 분류": [
        (
            "야간 장애 알림이 너무 많아 중요한 알림을 놓침",
            "알림을 심각도 3단계로 나누고 가장 높은 단계만 바로 전화가 가게,"
            " 나머지는 아침 요약으로 받게 바꿈",
        ),
    ],
    "1차 응답 시간 단축": [
        (
            "비밀번호 재설정 같은 반복 문의 응대에 하루 2시간 넘게 씀",
            "많이 들어오는 문의 10개를 답변 템플릿과 FAQ로 만들고, 문의 접수 화면에 FAQ를 먼저 보여"
            " 줘서 응대 시간을 40% 줄임",
        ),
        (
            "주말에 들어온 문의가 월요일 아침에 한꺼번에 몰림",
            "주말 당번을 2시간 단위로 나누고 긴급 문의만 바로 답하게 기준을 정해 월요일 대기 문의를 절반으로 줄임",
        ),
    ],
    "고객 문의 응대 매뉴얼 개편": [
        (
            "상담원마다 환불 안내가 달라 고객 재문의가 많음",
            "환불 유형 5가지별 답변 템플릿을 만들고 매주 한 번 응대 사례를 같이 보며 맞춤 → 재문의 30% 감소",
        ),
    ],
}
KPIS_CS = {
    "response": S.KpiSpec("1차 응답 시간", "분", S.DEC, 120, 60, 0.6, "cs", digits=0),
    "csat": S.KpiSpec("고객 만족도(CSAT)", "점", S.INC, 4.1, 4.5, 0.55, "cs", digits=2),
}


def snapshot(session) -> tuple[dict | None, dict[str, dict]]:
    """지금 회사(봇 설치 정보)와 사람 계정을 기억한다.

    봇을 설치한 회사가 없으면(Slack 팀을 .env로만 정한 경우) 회사 정보는 비우고 계정만 기억한다.
    계정은 회사와 상관없이 이름으로 찾고, 같은 이름이 둘이면 Slack이 이어진 계정을 고른다.
    """
    company = session.scalar(
        select(Company).where(Company.slack_team_id.is_not(None)).order_by(Company.id)
    )
    kept = {k: getattr(company, k) for k in COMPANY_KEEP} if company else None
    users: dict[str, dict] = {}
    for u in session.scalars(select(User).order_by(User.id)):
        if u.name not in users or (u.slack_user_id and not users[u.name]["slack_user_id"]):
            users[u.name] = {k: getattr(u, k) for k in USER_KEEP + PROFILE_KEEP}
    return kept, users


def _resolution(session, problem: str) -> Resolution:
    return session.scalar(
        select(Resolution)
        .join(JournalItem, JournalItem.id == Resolution.problem_item_id)
        .where(JournalItem.text == problem)
    )


def add_finished_help_card(session, yerin: User, pay, today) -> None:
    """이예린이 지난주에 끝낸 해결 노트 한 장. 목록에서 누르면 바로 리포트가 열린다.

    박서연의 '야간 장애 알림' 해결 경험을 골라서 서연 정원에 꽃이 한 송이 피어 있다.
    """
    when = datetime.combine(today - timedelta(days=5), datetime.min.time()).replace(hour=14)
    alarm = _resolution(session, "야간 장애 알림이 너무 많아 중요한 알림을 놓침")
    weekend = _resolution(session, "주말에 들어온 문의가 월요일 아침에 한꺼번에 몰림")
    label = _resolution(session, "문의 카테고리 기준이 사람마다 달라 라벨이 일치하지 않음")
    answers = {
        "blocker": "결제 실패 알림이 하루 200건 넘게 와서 정말 급한 장애 알림을 늦게 봐요",
        "tried": "알림 채널을 하나 더 만들어 나눠 봤는데 결국 둘 다 확인하게 돼요",
        "motivation": "결제 장애가 나면 고객 문의가 몰려서, 장애를 빨리 알아채 문의가 쌓이기 전에 안내하려고요",
        "period": "11월부터 12월 말까지",
        "role": "고객성공팀 4명 중 결제 문의 담당",
        "stack": "Slack 알림 채널, 결제 모니터링 대시보드, 채널톡",
        "task": "결제 장애 때 고객 안내 공지와 문의 응대",
        "process": "알림을 보고 장애 여부를 판단해서 개발팀에 공유하고 안내 문구를 올려요",
        "result": "알림을 놓쳐 안내가 30분 늦은 적이 두 번 있었어요",
    }
    card = HelpCard(
        user_id=yerin.id,
        title="결제 장애 알림이 너무 많아 중요한 걸 놓쳐요",
        goal_id=pay.id,
        status=HelpCardStatus.REPORTED,
        answers=answers,
        asked={k: 1 for k in answers} | {"audience": 1, "purpose": 1, "research": 1},
        last_asked=[],
        created_at=when,
        updated_at=when + timedelta(minutes=12),
        steps=[
            {"name": "대화 시작", "detail": "막힌 점부터 여쭤봤어요", "at": when.isoformat()},
            {
                "name": "상황 정리",
                "detail": "막힌 점·상세 정보·담당 업무를 모았어요",
                "at": (when + timedelta(minutes=6)).isoformat(),
            },
            {
                "name": "동료 해결 경험 검색",
                "detail": "3건 찾았어요",
                "at": (when + timedelta(minutes=7)).isoformat(),
            },
            {
                "name": "해결 경험 고르기",
                "detail": "1번 경험을 골랐어요",
                "at": (when + timedelta(minutes=10)).isoformat(),
            },
            {
                "name": "해결 가이드 작성",
                "detail": "고른 경험을 내 상황에 맞췄어요",
                "at": (when + timedelta(minutes=11)).isoformat(),
            },
            {
                "name": "꽃 피우기",
                "detail": "해결 경험을 남긴 동료 정원에 꽃을 피웠어요",
                "at": (when + timedelta(minutes=11)).isoformat(),
            },
        ],
    )
    talk = [
        (
            "assistant",
            "'결제 장애 알림이 너무 많아 중요한 걸 놓쳐요'에서 막히셨군요. '결제 모듈 안정화' 목표를 하다가 생긴 일이군요. 상황을 조금 여쭤보고, 비슷한 문제를 먼저 풀어 본 동료들의 해결 경험을 이름 없이 찾아 드릴게요.\n\n• 지금 정확히 어디에서 막혔나요? 어떤 증상이나 상황인지 알려 주세요.\n• 해결하려고 이미 시도해 본 것이 있나요?",
        ),
        (
            "user",
            "결제 실패 알림이 하루 200건 넘게 와서 정말 급한 장애 알림을 늦게 봐요. 채널을 하나 더 만들어 나눠 봤는데 결국 둘 다 보게 돼요.",
        ),
        (
            "assistant",
            "막힌 점, 시도해 본 것 정리했어요. 상세 정보를 조금 더 여쭤볼게요.\n• 어떤 계기로 이 활동을 시작했고, 최종적으로 달성하려는 목표는 무엇인가요?\n• 진행 과정에서 직접 활용하고 있는 기술, 방법론, 혹은 툴은 무엇인가요?\n• 전체 진행 기간은 언제부터 언제까지인가요?",
        ),
        (
            "user",
            "장애를 빨리 알아채서 문의가 쌓이기 전에 안내하려고요. Slack 알림 채널이랑 결제 모니터링 대시보드, 채널톡을 써요. 11월부터 12월 말까지예요.",
        ),
        (
            "assistant",
            "계기·목표, 기술·방법론·툴, 진행 기간 정리했어요. 담당 업무를 조금 더 여쭤볼게요.\n• 담당한 주요 업무 또는 역할을 적어 주세요.\n• 실제 작업은 어떤 방식으로, 어떤 과정을 거쳐서 진행하고 있나요?\n• 지금까지 나온 결과는 무엇이며, 이 과정을 통해 배운 점은 무엇인가요?",
        ),
        (
            "user",
            "고객성공팀 4명 중 결제 문의 담당이고, 장애 때 안내 공지랑 응대를 해요. 알림 보고 장애인지 판단해서 개발팀에 공유하고 안내 문구를 올려요. 알림을 놓쳐서 안내가 30분 늦은 적이 두 번 있었어요.",
        ),
        (
            "assistant",
            "정리 고마워요! 이 내용으로 비슷한 문제를 해결한 동료들의 경험을 찾아볼게요.",
        ),
    ]
    for i, (role, text) in enumerate(talk):
        card.messages.append(
            HelpMessage(role=role, text=text, created_at=when + timedelta(minutes=i))
        )
    picked = HelpSolution(
        resolution_id=alarm.id if alarm else None,
        rank=1,
        title="알림 심각도를 나눠 급한 것만 바로 받기",
        summary="알림을 심각도 3단계로 나누고 가장 높은 단계만 바로 전화가 가게, 나머지는 아침 요약으로 받게 바꿨어요.",
        why="알림이 너무 많아 중요한 알림을 놓치는 상황이 같아요.",
        similarity=0.82,
        chosen=True,
    )
    card.solutions = [
        picked,
        HelpSolution(
            resolution_id=weekend.id if weekend else None,
            rank=2,
            title="급한 문의만 먼저 답하는 기준 정하기",
            summary="주말 당번을 2시간 단위로 나누고 긴급 문의만 바로 답하게 기준을 정해 대기 문의를 절반으로 줄였어요.",
            why="몰려오는 것 중 급한 것을 먼저 골라내야 한다는 점이 비슷해요.",
            similarity=0.64,
        ),
        HelpSolution(
            resolution_id=label.id if label else None,
            rank=3,
            title="헷갈리는 사례로 판단 기준표 만들기",
            summary="헷갈리는 예시 30개로 기준표를 만들고 두 명이 교차로 판단해 다른 것만 다시 논의했어요.",
            why="무엇이 '급한 장애'인지 기준을 맞추는 데 참고할 수 있어요.",
            similarity=0.51,
        ),
    ]

    def rows(keys):
        return [{"label": label_, "text": answers[k]} for k, label_ in keys if answers.get(k)]  # noqa: E731

    card.report = {
        "detail": rows(
            [
                ("motivation", "계기·목표"),
                ("period", "진행 기간"),
                ("role", "역할·구성"),
                ("stack", "기술·방법론·툴"),
            ]
        ),
        "task": rows([("task", "담당 업무"), ("process", "진행 과정"), ("result", "결과·배운 점")]),
        "blocker": rows([("blocker", "막힌 점"), ("tried", "시도해 본 것")]),
        "solution": {"title": picked.title, "summary": picked.summary, "why": picked.why},
        "guide": {
            "headline": "결제 알림을 심각도별로 나눠 급한 장애만 바로 받는 것부터 해 보세요.",
            "steps": [
                "지난 2주 결제 알림을 '장애·일시 오류·정보' 3단계로 나눠 보세요.",
                "결제 실패율이 기준을 넘는 '장애' 단계만 담당자 전화·멘션으로 바로 받게 바꿔 보세요.",
                "나머지 알림은 1시간 요약이나 아침 요약으로 묶어 보세요.",
                "개발팀과 장애 판단 기준(실패율·지속 시간)을 한 줄로 합의해 보세요.",
            ],
            "check": "다음 장애 때 알림을 받고 고객 안내까지 10분 안에 올렸는지 확인해 보세요.",
        },
    }
    session.add(card)
    session.flush()
    if alarm:
        session.add(
            Flower(
                owner_user_id=alarm.user_id,
                help_card_id=card.id,
                resolution_id=alarm.id,
                topic=card.title,
                problem_text="야간 장애 알림이 너무 많아 중요한 알림을 놓침",
                solution_text=picked.summary,
                created_at=card.updated_at,
            )
        )


def main() -> None:  # noqa: PLR0915 (시연 데이터를 한 흐름으로 읽히게 둔다)
    rng = random.Random(S.SEED)
    kpi_rng = random.Random(S.SEED + 1)
    today = S.TODAY
    with SessionLocal() as session:
        company_values, accounts = snapshot(session)
        # 지우기부터 넣기까지 한 번에 커밋한다. 중간에 실패하면 아무것도 바뀌지 않는다
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(delete(table))

        company = Company(name="10M Heroes")
        for k, v in (company_values or {}).items():
            setattr(company, k, v)
        session.add(company)
        session.flush()

        dept = {
            code: Department(name=name, code=code, company_id=company.id)
            for name, code in DEPARTMENTS
        }
        session.add_all(dept.values())
        session.flush()
        kpi_dept = {**dept, **{alias: dept[code] for alias, code in DEPT_ALIAS.items()}}

        users: dict[str, User] = {}
        for name, code, role, (person, hat, outfit, land, village) in PEOPLE:
            u = User(
                name=name,
                company_id=company.id,
                department_id=dept[code].id,
                role=role,
                person_id=person,
                character_id=hat,
                outfit_id=outfit,
                land_id=land,
                village_name=village,
            )
            if name not in FRESH_SIGNUP:
                u.signed_up_at = u.consented_at = datetime(2026, 1, 5, 9)
            if name in FRESH_PROFILE:
                for k in PROFILE_KEEP:
                    setattr(u, k, None)
            kept = accounts.get(name, {})
            for k in USER_KEEP:
                if k in kept and k != "role":
                    setattr(u, k, kept[k])
            users[name] = u
        session.add_all(users.values())
        session.flush()
        nayoung, yerin, seoyeon, doyun = (users[n] for n, *_ in PEOPLE)
        diary = S.Diary(session, rng)

        q1, q2, q3, q4 = S.make_quarters(session, company)

        # ----- 지난 분기 (나이테): 분기마다 이나영·이예린 각 1개 + 아래 EXTRA_PAST_GOALS (분기마다 개수가 다름) -----
        past_criteria = []
        past_parents = {}  # 분기 → (상위 목표, 사람별 (KPI, 가설)) — 아래 EXTRA_PAST_GOALS가 같이 쓴다
        for quarter, row in zip([q1, q2, q3], S.PAST_GOALS, strict=True):
            company_title, goal_title, criteria, n_days, kpi_spec, hypothesis, specs = row
            cg = CompanyGoal(quarter_id=quarter.id, title=company_title)
            session.add(cg)
            session.flush()
            kpi = S.make_kpi(session, kpi_rng, quarter, kpi_dept, kpi_spec, quarter.end_date)
            goal = S.make_goal(
                session, quarter, cg, goal_title, criteria, [nayoung],
                [(kpi, S.CONTRIB, hypothesis)], completed=True,
            )  # fmt: skip
            past_criteria.append((goal, specs))
            days = S.pick(rng, S.weekdays(quarter.start_date, quarter.end_date), n_days)
            S.fill_goal_days(diary, rng, nayoung, goal, days)
            # 이예린도 1~3분기 나이테를 갖는다 (팀원 시연용)
            title = {
                q1: "상담 이력 태그 정리",
                q2: "VOC 분류 체계 정리",
                q3: "고객 만족도 설문 개편",
            }[quarter]
            spec = KPIS_CS["csat"]
            kpi2 = S.make_kpi(session, kpi_rng, quarter, kpi_dept, spec, quarter.end_date)
            g2 = S.make_goal(
                session, quarter, cg, title, "팀 리뷰 후 운영 반영", [yerin],
                [(kpi2, S.CONTRIB, "고객 목소리 정리 → 개선 우선순위 명확 → 고객 만족도 상승")],
                completed=True,
            )  # fmt: skip
            S.fill_goal_days(
                diary,
                rng,
                yerin,
                g2,
                S.pick(rng, S.weekdays(quarter.start_date, quarter.end_date), 12),
            )
            past_parents[quarter] = (
                cg,
                {
                    "이나영": (kpi, hypothesis),
                    "이예린": (kpi2, "고객 목소리 정리 → 개선 우선순위 명확 → 고객 만족도 상승"),
                },
            )

        # ----- 현재 분기: 관리자(이나영)가 정한 상위 목표 -----
        onboarding = CompanyGoal(
            quarter_id=q4.id,
            title="신규 고객 온보딩 경험 개선",
            description="첫 30일 이탈률 낮추기",
        )
        payment = CompanyGoal(
            quarter_id=q4.id, title="결제 안정성 강화", description="결제 실패율 0.5% 이하"
        )
        support = CompanyGoal(
            quarter_id=q4.id,
            title="고객 지원 품질 향상",
            description="1차 응답 60분 이내, CSAT 4.5",
        )
        session.add_all([onboarding, payment, support])
        session.flush()
        kpi = {
            key: S.make_kpi(session, kpi_rng, q4, kpi_dept, spec, today)
            for key, spec in S.Q4_KPIS.items()
        }
        kpi |= {
            key: S.make_kpi(session, kpi_rng, q4, kpi_dept, spec, today)
            for key, spec in KPIS_CS.items()
        }

        def goal(cg, title, criteria, members, links, *, completed_on=None):
            g = S.make_goal(session, q4, cg, title, criteria, members, links)
            if completed_on:
                g.status = GoalStatus.COMPLETED
                g.completed_at = datetime.combine(completed_on, datetime.min.time())
            return g

        guide = goal(onboarding, "온보딩 가이드 리뉴얼", "가이드 5장 완성 후 신규 고객 3곳 사용성 검토", [nayoung], [
            (kpi["churn"], S.CONTRIB, "온보딩 가이드 개선 → 초기 사용 혼란 감소 → 신규 고객 30일 이탈률 감소"),
            (kpi["dau"], S.CONTRIB, "온보딩을 마친 고객 증가 → 꾸준히 쓰는 고객 증가 → DAU 증가"),
        ])  # fmt: skip
        pay = goal(payment, "결제 모듈 안정화", "결제 실패율 0.5% 이하 2주 유지", [nayoung, yerin], [
            (kpi["payment"], S.MEASURED, "재시도·타임아웃 로직 개선 → 결제 실패율 감소"),
            (kpi["revenue"], S.CONTRIB, "결제 실패 감소 → 결제 완료 건수 증가 → 월매출 증가"),
        ])  # fmt: skip
        # 상위 목표가 '신규 고객 온보딩'이므로 가설도 온보딩 지표(이탈률)로 잇는다
        design = goal(onboarding, "사내 디자인 시스템 정리", "공통 컴포넌트 20개 문서화", [nayoung], [
            (kpi["churn"], S.CONTRIB, "온보딩 화면에 공통 컴포넌트 적용 → 화면마다 다르던 버튼·안내 통일 → 신규 고객 30일 이탈률 감소"),
        ])  # fmt: skip
        faq = goal(onboarding, "신규 고객 FAQ 개편", "FAQ 30개 개편 후 검색 성공률 확인", [nayoung], [
            (kpi["churn"], S.CONTRIB, "FAQ로 스스로 해결 → 초기 이탈 감소"),
        ], completed_on=today - timedelta(days=12))  # fmt: skip
        manual = goal(support, "고객 문의 응대 매뉴얼 개편", "문의 유형 10개 응대 매뉴얼 완성", [yerin], [
            (kpi["csat"], S.CONTRIB, "응대 기준 통일 → 재문의 감소 → 고객 만족도 상승"),
        ], completed_on=today - timedelta(days=20))  # fmt: skip
        voc = goal(support, "VOC 주간 리포트 자동화", "매주 월요일 VOC 리포트 자동 발송", [yerin, doyun], [
            (kpi["csat"], S.CONTRIB, "VOC를 빨리 공유 → 개선 속도 향상 → 고객 만족도 상승"),
        ])  # fmt: skip
        inquiry = goal(onboarding, "고객 문의 자동 분류", "문의 80% 자동 분류", [seoyeon], [
            (kpi["auto"], S.MEASURED, "분류 기준 정리와 라벨링 → 자동 분류 정확도 향상 → 자동 분류율 상승"),
        ])  # fmt: skip
        # 촬영 중 '목표 삭제'를 보여 줄 빈 부지. 이예린이 만들고 아직 일지가 없어 지워도 다른 기록이 남지 않는다
        goal(support, "채팅 상담 만족도 설문 도입", "상담 종료 후 만족도 설문을 붙이고 응답 100건 모으기", [yerin], [
            (kpi["csat"], S.MEASURED, "상담마다 만족도 확인 → 불만 원인 빨리 파악 → 고객 만족도 상승"),
        ])  # fmt: skip
        response = goal(support, "1차 응답 시간 단축", "1차 응답 평균 60분 이내 4주 유지", [doyun], [
            (kpi["response"], S.MEASURED, "우선순위 규칙과 템플릿 → 응답 대기 감소 → 1차 응답 시간 단축"),
        ])  # fmt: skip

        q4_days = S.weekdays(q4.start_date, today)
        recent = [d for d in q4_days if d > today - timedelta(days=7)]
        older = [d for d in q4_days if d not in recent]
        october = [d for d in older if d.month == 10]
        before = lambda g: [d for d in older if d <= g.completed_at.date()]  # noqa: E731

        S.fill_goal_days(diary, rng, nayoung, guide, S.pick(rng, older, 20) + recent[:3])  # 4층대
        S.fill_goal_days(diary, rng, nayoung, pay, S.pick(rng, older, 11) + recent[3:4])
        S.fill_goal_days(diary, rng, yerin, pay, S.pick(rng, older, 11))  # 공동 24일
        S.fill_goal_days(diary, rng, nayoung, design, S.pick(rng, october, 4))  # 크레인 멈춤
        S.fill_goal_days(diary, rng, nayoung, faq, S.pick(rng, before(faq), 15))  # 완공
        S.fill_goal_days(diary, rng, yerin, manual, S.pick(rng, before(manual), 16))  # 완공
        S.fill_goal_days(diary, rng, yerin, voc, S.pick(rng, older, 6) + recent[:2])
        S.fill_goal_days(diary, rng, doyun, voc, S.pick(rng, older, 5))
        S.fill_goal_days(diary, rng, seoyeon, inquiry, S.pick(rng, older, 9))
        S.fill_goal_days(diary, rng, doyun, response, S.pick(rng, older, 12) + recent[1:3])

        # 동료 해결 경험 (해결 노트 도우미가 찾는 기록)
        # app/seed.py 판과 상관없이 같은 문제가 두 번 들어가지 않게, 목표마다 문제 문장으로 중복을 뺀다
        solved: dict[str, list[tuple[str, str]]] = {}
        taken: set[str] = set()
        for source in (EXTRA_SOLVED, S.SOLVED):  # 이 파일의 배정이 먼저
            for k, pairs in source.items():
                for problem, fix in pairs:
                    if problem not in taken:
                        taken.add(problem)
                        solved.setdefault(k, []).append((problem, fix))
        for user, g in [
            (yerin, pay),
            (seoyeon, inquiry),
            (nayoung, guide),
            (doyun, response),
            (yerin, manual),
        ]:
            pairs = [S.Line.solved(p, f) for p, f in solved.get(g.title, [])]
            if g is pay:
                pairs.append(S.Line.solved(*S.PRIVATE_SOLVED, shared=False))
            if pairs:
                S.add_solved(diary, user, g, q4.start_date, pairs)

        # 한 항목이 개인·공동 목표 둘 다에 연결
        diary.add(
            nayoung,
            recent[0],
            [S.Line("결제 오류 고객 안내 문구를 가이드에 추가", S.Section.TODAY, [guide, pay])],
        )
        # 애매한 연결 → 우체통 확인 대상 (이나영 2건, 이예린 1건)
        for text, day in zip(S.AMBIGUOUS_TEXTS, recent[1:3], strict=True):
            diary.add(
                nayoung,
                day,
                [S.Line(text, S.Section.TODAY, [guide, pay], status=LinkStatus.PENDING)],
            )
        diary.add(
            yerin,
            recent[-2],
            [
                S.Line(
                    "결제 실패 문의 응대 사례 모음 정리",
                    S.Section.TODAY,
                    [pay, voc],
                    status=LinkStatus.PENDING,
                )
            ],
        )
        diary.add(
            yerin,
            recent[-3],
            [
                S.Line(
                    "환불 지연 고객 안내 문구 정리",
                    S.Section.TODAY,
                    [pay, voc],
                    status=LinkStatus.PENDING,
                )
            ],
        )
        # 계획만 적은 항목 → 작업일 아님
        diary.add(
            nayoung,
            recent[-1],
            [S.Line("디자인 시스템 컴포넌트 목록 정리", S.Section.PLAN, [design])],
        )

        diary.flush()
        session.flush()

        # ----- 지난 분기 추가 완공 목표 (EXTRA_PAST_GOALS) -----
        # 기존 데이터가 그대로 나오게 따로 만든 난수와 일지를 쓴다. 이미 일지를 쓴 날은 피한다.
        extra_rng = random.Random(2027)
        extra_diary = S.Diary(session, extra_rng)
        by_number = {q.quarter: q for q in (q1, q2, q3)}
        for number, name, title, criteria, n_days, _texts in EXTRA_PAST_GOALS:
            quarter, person = by_number[number], users[name]
            cg, kpis = past_parents[quarter]
            kpi, hypothesis = kpis[name]
            goal = S.make_goal(
                session,
                quarter,
                cg,
                title,
                criteria,
                [person],
                [(kpi, S.CONTRIB, hypothesis)],
                completed=True,
            )
            busy = diary.worked_days(person) | extra_diary.worked_days(person)
            free = [d for d in S.weekdays(quarter.start_date, quarter.end_date) if d not in busy]
            S.fill_goal_days(extra_diary, extra_rng, person, goal, S.pick(extra_rng, free, n_days))
        extra_diary.flush()
        session.flush()

        add_finished_help_card(session, yerin, pay, today)

        for g, specs in past_criteria:
            S.add_criteria(session, g, specs)
        D, P, T = CriterionStatus.DONE, CriterionStatus.IN_PROGRESS, CriterionStatus.TODO
        S.add_criteria(session, guide, S.GUIDE_CRITERIA)
        S.add_criteria(session, design, [
            S.CriterionSpec("컴포넌트 목록과 이름 규칙 정리", P, ["버튼 컴포넌트 variant 정리", "색상 토큰 이름 규칙 초안 작성", "온보딩 화면 공통 컴포넌트 목록 작성"]),
            S.CriterionSpec("공통 컴포넌트 20개 문서화", T),
        ])  # fmt: skip
        S.add_criteria(session, faq, [
            S.CriterionSpec("FAQ 30개 답변 개편", D, ["FAQ 답변 쉬운 말로 다시 쓰기"]),
            S.CriterionSpec("FAQ 검색 태그 적용", D, ["FAQ 검색어 태그 추가"]),
        ])  # fmt: skip
        S.add_criteria(session, manual, [
            S.CriterionSpec("문의 유형별 응대 순서 정리", D, ["문의 유형별 응대 순서 정리"]),
            S.CriterionSpec("환불 답변 템플릿 완성", D, ["환불 문의 답변 템플릿 작성"]),
        ])  # fmt: skip
        S.add_criteria(session, voc, [
            S.CriterionSpec("VOC 태그 기준 확정", D, ["VOC 태그 기준 정리"]),
            S.CriterionSpec("주간 리포트 자동 발송", P, ["주간 VOC 집계 쿼리 작성"]),
        ])  # fmt: skip

        session.commit()
        joined = [n for n in accounts if n in users]
        print(f"시연 데이터를 넣었습니다. 이어 붙인 계정: {', '.join(joined) or '없음'}")
        dropped = [n for n in accounts if n not in users]
        if dropped:
            print(f"시연 인물에 없어 빠진 계정: {', '.join(dropped)}")


main()
