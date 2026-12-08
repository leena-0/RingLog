"""우체통 리포트를 Slack DM으로 보낸다. (PDF 첨부 + 확인할 연결 수)

필요한 봇 권한: im:write(DM 열기), chat:write, files:write(PDF 업로드). slack-manifest.yml 참고.
"""

from typing import Protocol

from slack_sdk import WebClient

from app.models import MailboxItem, ReportKind


class Deliverer(Protocol):
    def send(self, slack_user_id: str, text: str, pdf: bytes, filename: str, title: str) -> None:
        """실패하면 예외를 던진다."""
        ...


class SlackDeliverer:
    def __init__(self, client: WebClient) -> None:
        self.client = client

    def send(self, slack_user_id: str, text: str, pdf: bytes, filename: str, title: str) -> None:
        channel = self.client.conversations_open(users=slack_user_id)["channel"]["id"]
        self.client.files_upload_v2(
            channel=channel, file=pdf, filename=filename, title=title, initial_comment=text
        )


def dm_text(item: MailboxItem, user_name: str) -> str:
    if item.kind == ReportKind.WEEKLY:
        week = item.title.removeprefix("주간 리포트 ")
        head = f"{user_name}님, 지난주({week}) 주간 리포트가 도착했어요."
    else:
        head = (
            f"{user_name}님, {item.title}가 도착했어요.\n"
            "셀프리뷰를 대신하는 문서가 아니라, 셀프리뷰를 쓸 때 참고할 근거 자료예요."
        )
    if item.pending_link_count:
        n = item.pending_link_count
        tail = f"확인할 연결이 {n}건 있어요. Ringtopia 우체통에서 확인해 주세요."
    else:
        tail = "확인할 연결은 없어요."
    return f"{head}\n{tail}"
