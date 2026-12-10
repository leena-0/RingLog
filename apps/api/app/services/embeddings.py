"""해결 경험 임베딩. 막힌 일 도우미가 비슷한 동료 경험을 찾는 검색 인덱스다.

해결 경험(Resolution)마다 '문제: … / 해결: …'을 한 문장으로 임베딩한다.
벡터는 SQLite BLOB에 float32로 저장하고 파이썬에서 내적한다. 회사 규모의 일지(수만 건 이하)는
이걸로 충분하다. 더 커지면 sqlite-vec 같은 벡터 인덱스로 바꾼다.

    uv run python -m app.services.embeddings          # 임베딩이 없는 해결 경험을 모두 만든다
    uv run python -m app.services.embeddings --all    # 모두 다시 만든다
"""

import argparse
import logging
import math
from array import array
from collections.abc import Sequence
from typing import Protocol

import httpx
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Resolution, ResolutionEmbedding

logger = logging.getLogger("ringlog.embeddings")

BATCH_SIZE = 32


class EmbedError(Exception):
    """임베딩을 만들지 못했다. 다음 인덱싱 때 다시 시도된다."""


class Embedder(Protocol):
    model: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """texts와 같은 순서로 벡터를 돌려준다."""
        ...


class OllamaEmbedder:
    """로컬 Ollama 임베딩. 한국어에 강한 bge-m3를 기본으로 쓴다."""

    def __init__(
        self,
        model: str = settings.embed_model,
        base_url: str = settings.llm_base_url,
        timeout: float = settings.llm_timeout,
    ) -> None:
        self.model = model
        self.client = httpx.Client(base_url=base_url, timeout=timeout)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            res = self.client.post(
                "/api/embed",
                json={
                    "model": self.model,
                    "input": list(texts),
                    "keep_alive": settings.llm_keep_alive,
                },
            )
            res.raise_for_status()
            vectors = res.json()["embeddings"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise EmbedError(f"{self.model} 임베딩 실패: {e}") from e
        if len(vectors) != len(texts):
            raise EmbedError(f"{self.model} 임베딩 수가 다름: {len(vectors)} != {len(texts)}")
        return vectors


# ---------- 벡터 ----------


def normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    return [x / norm for x in vector] if norm else list(vector)


def pack(vector: Sequence[float]) -> bytes:
    """정규화한 뒤 float32 바이트로 만든다."""
    return array("f", normalize(vector)).tobytes()


def unpack(blob: bytes) -> array:
    vec = array("f")
    vec.frombytes(blob)
    return vec


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    """둘 다 정규화되어 있으면 코사인 유사도."""
    return sum(x * y for x, y in zip(a, b, strict=False))


def document(r: Resolution) -> str:
    return f"문제: {r.problem}\n해결: {r.solution}"


# ---------- 인덱싱 ----------


def to_index(session: Session, embedder: Embedder, *, force: bool = False) -> list[Resolution]:
    """임베딩이 없거나 다른 모델로 만든 해결 경험."""
    query = (
        select(Resolution)
        .outerjoin(ResolutionEmbedding, ResolutionEmbedding.resolution_id == Resolution.id)
        .order_by(Resolution.id)
    )
    if not force:
        query = query.where(
            or_(
                ResolutionEmbedding.resolution_id.is_(None),
                ResolutionEmbedding.model != embedder.model,
            )
        )
    return list(session.scalars(query))


def index_resolutions(session: Session, rows: Sequence[Resolution], embedder: Embedder) -> int:
    """해결 경험 임베딩을 만들어 저장한다. 만든 수를 돌려준다. 실패하면 EmbedError."""
    done = 0
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start : start + BATCH_SIZE]
        vectors = embedder.embed([document(r) for r in batch])
        ids = [r.id for r in batch]
        session.execute(
            delete(ResolutionEmbedding).where(ResolutionEmbedding.resolution_id.in_(ids))
        )
        session.add_all(
            ResolutionEmbedding(resolution_id=i, model=embedder.model, vector=pack(v))
            for i, v in zip(ids, vectors, strict=True)
        )
        session.commit()
        done += len(batch)
    return done


def index_missing(session: Session, embedder: Embedder, *, force: bool = False) -> int:
    return index_resolutions(session, to_index(session, embedder, force=force), embedder)


def main() -> None:
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="해결 경험 임베딩 인덱싱")
    parser.add_argument("--all", action="store_true", help="이미 있는 임베딩도 다시 만든다")
    args = parser.parse_args()
    with SessionLocal() as session:
        count = index_missing(session, OllamaEmbedder(), force=args.all)
    print(f"임베딩 {count}건")


if __name__ == "__main__":
    main()
