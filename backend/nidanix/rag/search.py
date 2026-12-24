"""Hybrid runbook search: BM25, plus embeddings when a key is configured, joined by rank fusion."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from ..db import Database, RunbookChunk

log = logging.getLogger(__name__)
Embed = Callable[[list[str]], Awaitable[list[list[float]]]]
STOPWORDS = frozenset(
    "a an and are as at be by can do for from has have how i if in is it its of on or that the then "
    "this to was what when which why will with you your".split()
)


@dataclass(frozen=True)
class Chunk:
    id: str
    title: str
    content: str


@dataclass(frozen=True)
class Hit(Chunk):
    score: float


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower().replace("_", " "))
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in words if w not in STOPWORDS]


def load_runbooks(folder: Path) -> list[Chunk]:
    """Split every Markdown file at its second-level headings."""
    chunks = []
    for path in sorted(folder.glob("*.md")):
        first, *sections = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        title, _, intro = first.removeprefix("# ").partition("\n")
        for heading, _, body in [("", "", intro), *(section.partition("\n") for section in sections)]:
            if body := " ".join(body.split()):
                slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-") or "intro"
                name = f"{title.strip()} / {heading.strip()}" if heading else title.strip()
                chunks.append(Chunk(f"{path.stem}#{slug}", name, body))
    return chunks


class RunbookSearch:
    def __init__(self, chunks: list[Chunk], embed: Embed | None = None, vectors: dict[str, list[float]] | None = None):
        self._chunks, self._embed, self._vectors = chunks, embed, vectors or {}
        self._terms = [Counter(tokenize(f"{c.title} {c.title} {c.content}")) for c in chunks]
        self._lengths = [sum(t.values()) for t in self._terms]
        self._average = sum(self._lengths) / max(1, len(chunks))
        self._frequency = Counter(term for terms in self._terms for term in terms)

    @classmethod
    async def create(
        cls, folder: Path, database: Database | None = None, embed: Embed | None = None, model: str = ""
    ) -> RunbookSearch:
        chunks = load_runbooks(folder)
        if database is None or embed is None:
            return cls(chunks)
        try:
            return cls(chunks, embed, await _sync_vectors(database, chunks, embed, model))
        except Exception:
            log.exception("embeddings unavailable, using keyword search only")
            return cls(chunks)

    def _bm25(self, query: str) -> list[int]:
        total, scores = len(self._chunks), []
        for index, terms in enumerate(self._terms):
            score = 0.0
            for term in set(tokenize(query)):
                if count := terms.get(term, 0):
                    idf = math.log(1 + (total - self._frequency[term] + 0.5) / (self._frequency[term] + 0.5))
                    norm = 1.5 * (0.25 + 0.75 * self._lengths[index] / self._average)
                    score += idf * count * 2.5 / (count + norm)
            if score > 0:
                scores.append((score, index))
        return [index for _, index in sorted(scores, key=lambda s: (-s[0], s[1]))]

    async def _semantic(self, query: str) -> list[int]:
        if not self._embed or not self._vectors:
            return []
        try:
            vector = (await self._embed([query]))[0]
        except Exception:  # noqa: BLE001 - search still works without embeddings
            log.warning("query embedding failed, using keyword search only")
            return []
        scored = [
            (_cosine(vector, self._vectors[c.id]), i) for i, c in enumerate(self._chunks) if c.id in self._vectors
        ]
        return [index for _, index in sorted(scored, key=lambda s: (-s[0], s[1]))[:10]]

    async def search(self, query: str, limit: int = 2) -> list[Hit]:
        fused: dict[int, float] = {}
        for ranking in (self._bm25(query)[:10], await self._semantic(query)):
            for rank, index in enumerate(ranking, 1):
                fused[index] = fused.get(index, 0.0) + 1 / (60 + rank)
        best = sorted(fused.items(), key=lambda item: (-item[1], item[0]))[:limit]
        return [
            Hit(self._chunks[i].id, self._chunks[i].title, self._chunks[i].content, round(score, 5))
            for i, score in best
        ]


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


async def _sync_vectors(database: Database, chunks: list[Chunk], embed: Embed, model: str) -> dict[str, list[float]]:
    async with database.session() as session:
        stored = {row.id: row for row in await session.scalars(select(RunbookChunk))}
    hashes = {c.id: hashlib.sha256(f"{c.title}\n{c.content}".encode()).hexdigest() for c in chunks}
    stale = [
        c
        for c in chunks
        if c.id not in stored
        or stored[c.id].content_hash != hashes[c.id]
        or stored[c.id].embedding_model != model
        or not stored[c.id].embedding
    ]
    vectors = await embed([f"{c.title}\n{c.content}" for c in stale]) if stale else []
    async with database.session() as session:
        for chunk, vector in zip(stale, vectors, strict=True):
            await session.merge(
                RunbookChunk(
                    id=chunk.id,
                    title=chunk.title,
                    content=chunk.content,
                    content_hash=hashes[chunk.id],
                    embedding=vector,
                    embedding_model=model,
                )
            )
        for old in stored.keys() - hashes.keys():
            await session.delete(await session.get_one(RunbookChunk, old))
    fresh = {c.id: v for c, v in zip(stale, vectors, strict=True)}
    return {c.id: fresh.get(c.id) or stored[c.id].embedding for c in chunks}
