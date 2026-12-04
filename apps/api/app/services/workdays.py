from sqlalchemy import Select, select

from app.models import GoalLink, ItemType, Journal, JournalItem, LinkStatus


def work_days_query() -> Select[tuple[int, int, object]]:
    """작업일로 세는 (goal_id, user_id, work_date) 목록. 같은 사람·목표·날짜는 한 번만 나온다.

    확정된 연결 중 '수행' 항목만 센다. 계획·어려움 항목과 우체통 확인 대상(PENDING)은 빠진다.
    """
    return (
        select(GoalLink.goal_id, Journal.user_id, Journal.work_date)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(GoalLink.status == LinkStatus.CONFIRMED, JournalItem.item_type == ItemType.DONE)
        .distinct()
    )
