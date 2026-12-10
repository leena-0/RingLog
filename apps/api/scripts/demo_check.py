"""시연 데이터가 잘 들어갔는지 본다. (서버) docker compose exec -T api python - < demo_check.py"""
import sqlite3, os
db = os.environ.get("DB") or ("/data/ringlog.db" if os.path.exists("/data/ringlog.db") else "ringlog.db")
c = sqlite3.connect(db)
q = lambda s: c.execute(s).fetchall()
print("회사:", q("select name, slack_team_id is not null from companies"))
print("부서:", [r[0] for r in q("select name from departments order by id")])
print("\n[사람] 이름 | 역할 | Slack연결 | 가입완료")
for r in q("select name, role, slack_user_id is not null, signed_up_at is not null from users order by id"):
    print("  ", r)
print("\n[분기별 목표]")
for r in q("select qu.quarter, g.title, g.status from goals g join quarters qu on qu.id=g.quarter_id order by qu.quarter, g.id"):
    print("  ", r)
print("\n4분기 상위 목표:", [r[0] for r in q("select cg.title from company_goals cg join quarters qu on qu.id=cg.quarter_id where qu.quarter=4")])
print("4분기 KPI 수:", q("select count(*) from kpis k join quarters qu on qu.id=k.quarter_id where qu.quarter=4")[0][0])
print("\n우체통 확인 대기(사람별):", q("select u.name, count(distinct i.id) from goal_links l join journal_items i on i.id=l.journal_item_id join journals j on j.id=i.journal_id join users u on u.id=j.user_id where l.status='pending' group by u.name"))
print("해결 경험 / 검색 색인:", q("select count(*) from resolutions")[0][0], "/", q("select count(*) from resolution_embeddings")[0][0])
print("해결 노트:", q("select u.name, h.title, h.status from help_cards h join users u on u.id=h.user_id"))
print("꽃:", q("select u.name, count(*) from flowers f join users u on u.id=f.owner_user_id group by u.name"))
print("방명록:", q("select count(*) from guestbook_entries")[0][0])
print("\n[우체통 리포트]")
for r in q("select u.name, m.kind, m.title, length(m.pdf) from mailbox_items m join users u on u.id=m.user_id order by u.name, m.period_start"):
    print("  ", r)
