"""시연용 리포트를 미리 만든다. demo_seed.py 다음에 실행한다.

    # 서버에서
    docker compose exec -T api python - < demo_reports.py            # LLM 문장 포함
    docker compose exec -T api python - --no-llm < demo_reports.py   # 숫자·근거만 (빠름)

    # 로컬 (apps/api 에서, PowerShell)
    uv run python -c "exec(open('scripts/demo_reports.py', encoding='utf-8').read())"

정기 스케줄러는 '업무일지 AI 분석에 동의한 사람'에게만 리포트를 만든다.
시연에서는 이나영·이예린이 촬영 중에 가입(동의)하므로, 그 전에 나이테 PDF와
우체통 리포트가 있도록 여기서 동의와 상관없이 만든다.

- 1~3분기 분기 리포트 (나이테를 누르면 받는 PDF) + 상반기 리포트
- 지난주 주간 리포트 (스케줄러를 켜면 Slack DM으로 간다)
- 이미 있는 것은 건너뛴다. 여러 번 실행해도 된다.
"""

import sys
from datetime import timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Quarter, User
from app.reports.periods import half_of, half_period, local_now, quarter_period, week_of
from app.reports.render import render_pdf
from app.reports.scheduler import _at, _exists
from app.reports.service import KIND_OF, build_report, to_mailbox

PEOPLE = ["이나영", "이예린"]


def main() -> None:
    use_llm = "--no-llm" not in sys.argv
    llm = None
    if use_llm:
        from app.reports.narrative import report_llm

        llm = report_llm()
    try:
        from app.slack.clients import WorkspaceClients

        base_url_for = WorkspaceClients(SessionLocal).base_url
    except Exception:  # Slack 설정이 없으면 원문 링크 없이 만든다
        base_url_for = None

    with SessionLocal() as session:
        users = list(session.scalars(select(User).where(User.name.in_(PEOPLE))))
        if not users:
            print("이나영·이예린 계정이 없어요. demo_seed.py를 먼저 실행하세요.")
            return
        company_id = users[0].company_id
        quarters = list(
            session.scalars(
                select(Quarter).where(Quarter.company_id == company_id).order_by(Quarter.end_date)
            )
        )
        today = local_now()
        jobs = []  # (기간, 만든 시각)
        for q in quarters:
            due = _at(q.end_date + timedelta(days=1)) + timedelta(minutes=30)
            if due > today:  # 아직 끝나지 않은 분기 (4분기)
                continue
            jobs.append((quarter_period(q), due))
            if q.quarter in (2, 4):
                half = half_period(session, company_id, q.year, half_of(q.quarter))
                if half is not None:
                    jobs.append((half, due))
        monday = today.date() - timedelta(days=today.weekday())
        jobs.append((week_of(monday - timedelta(days=7)), today))

        url = None
        if base_url_for is not None:
            try:
                url = base_url_for(company_id)
            except Exception:
                url = None

        made, skipped = [], 0
        for user in users:
            for period, now in jobs:
                kind = KIND_OF[period.kind]
                if _exists(session, user.id, kind, period):
                    skipped += 1
                    continue
                report = build_report(
                    session, user.id, period, llm=llm, slack_base_url=url, now=now,
                    render=render_pdf,
                )  # fmt: skip
                item = to_mailbox(report, now)
                session.add(item)
                session.commit()
                made.append(f"{user.name} · {item.title}")
                print(f"만듦: {user.name} · {item.title}", flush=True)
        print(f"리포트 {len(made)}건을 만들었어요. (이미 있어서 건너뜀 {skipped}건)")


if __name__ == "__main__":
    main()
