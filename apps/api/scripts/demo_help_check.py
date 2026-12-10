# ruff: noqa: E501
"""시연 새 노트로 동료 해결 경험이 몇 개 추천되는지 미리 본다. demo_seed.py·embeddings 다음에 실행.

    # 로컬 (apps/api, Ollama 켜 둔 채)
    uv run python scripts/demo_help_check.py
    # 서버
    docker compose exec -T api python - < demo_help_check.py

실제 해결 노트와 같은 검색(help_agent.search)을 쓴다. 검색어는 시연 대본의 막힌 업무 이름과 답으로 만든다.
(실제 대화에서는 AI가 답을 정리한 문장으로 검색하므로 점수가 조금 다를 수 있다)
"""

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import Resolution, ResolutionEmbedding, User
from app.services.embeddings import OllamaEmbedder, dot, normalize, unpack
from app.services.help_agent import MAX_PER_AUTHOR, MAX_SOLUTIONS, search

ME = "이예린"
QUERY = "\n".join(
    [
        "반복 문의 응대에 시간이 너무 많이 들어요",
        "비밀번호 재설정, 환불 일정 같은 똑같은 문의가 하루 40건 넘게 와서 응대에만 하루 2시간 넘게"
        " 써요.",
        "답변 문구를 메모장에 모아 복사해서 쓰는데 사람마다 문구가 달라서 재문의가 생겨요.",
        "채널톡으로 문의를 받고 노션에 답변을 정리해요.",
        "고객성공팀 4명 중 환불·결제 문의 담당이에요.",
    ]
)


def main() -> None:
    embedder = OllamaEmbedder()
    with SessionLocal() as session:
        me = session.scalar(select(User).where(User.name == ME))
        if me is None:
            print(f"{ME} 계정이 없어요. demo_seed.py를 먼저 실행하세요.")
            return
        rows = session.execute(
            select(Resolution, ResolutionEmbedding.vector, User.name)
            .join(ResolutionEmbedding, ResolutionEmbedding.resolution_id == Resolution.id)
            .join(User, User.id == Resolution.user_id)
            .where(
                User.company_id == me.company_id,
                Resolution.user_id != me.id,
                Resolution.shared.is_(True),
                ResolutionEmbedding.model == embedder.model,
            )
        ).all()
        if not rows:
            print("검색할 동료 해결 경험이 없어요. 먼저 python -m app.services.embeddings")
            return
        q = normalize(embedder.embed([QUERY])[0])
        print(f"기준 유사도 {settings.solution_min_similarity} 이상, 한 사람 최대 {MAX_PER_AUTHOR}개,"
              f" 최대 {MAX_SOLUTIONS}개\n")  # fmt: skip
        print("[모든 동료 경험 점수]")
        for r, v, name in sorted(rows, key=lambda x: -dot(q, unpack(x[1]))):
            score = dot(q, unpack(v))
            mark = "O" if score >= settings.solution_min_similarity else " "
            print(f" {mark} {score:.3f}  {name}  {r.problem}")
        found = search(session, embedder, me.id, [QUERY])
        print(f"\n[실제로 추천되는 경험] {len(found)}개")
        names = {u.id: u.name for u in session.scalars(select(User))}
        for i, f in enumerate(found, 1):
            print(f" {i}. {f.score:.3f}  {names[f.resolution.user_id]}  {f.resolution.problem}")
        if len(found) < MAX_SOLUTIONS:
            print("\n3개보다 적어요. 동료 경험을 더 넣어야 해요.")


if __name__ == "__main__":
    main()
