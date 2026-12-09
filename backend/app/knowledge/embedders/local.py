"""
HospitalOps AI — Fast Deterministic Local Embedder.

Generates 384-dimensional dense vectors using hashed token n-grams and term weighting.
Properties:
- 100% offline and deterministic: identical text produces identical embeddings.
- Sub-millisecond latency with zero PyTorch / CUDA initialization overhead.
- Strictly L2-normalized (unit vector length).
- Safe for unit tests, local test environments, and air-gapped deployments.
"""

from __future__ import annotations

import hashlib
import math
import re

from app.knowledge.embedders.base import EmbeddingProvider

# Function words carry no topic; without removing them, "what is the ..." questions
# match each other instead of the document that answers them.
_STOPWORDS = frozenset(
    "a an and are as at be been but by can could do does for from had has have how i if in into is it its "
    "may might must my no not of on or our should so than that the their them then there these they this "
    "to was we were what when where which who whom why will with would you your".split()
)


def _stem(token: str) -> str:
    """Very light suffix stripping so 'beds'/'bed' and 'ratios'/'ratio' share a feature."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


class LocalDeterministicEmbedder(EmbeddingProvider):
    """Lightweight deterministic feature-hashing embedder for testing and offline local dev."""

    def __init__(self, dimension: int = 384) -> None:
        self._dim = dimension
        self._provider_name = "local_deterministic"
        self._model_name = "deterministic-ngram-384"
        self._model_version = "1.1"  # 1.1: stopwords + light stemming + sublinear tf

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_single(query)

    def _embed_single(self, text: str) -> list[float]:
        if not text.strip():
            # Unit vector with default direction
            vec = [0.0] * self._dim
            vec[0] = 1.0
            return vec

        vec = [0.0] * self._dim
        tokens = [_stem(t) for t in re.findall(r"\b\w+\b", text.lower()) if t not in _STOPWORDS]
        if not tokens:
            vec[0] = 1.0
            return vec

        # Unigrams (weight 1) and bigrams (weight 0.5) hashed into the vector space.
        counts: dict[str, float] = {}
        for t in tokens:
            counts[t] = counts.get(t, 0.0) + 1.0
        for i in range(len(tokens) - 1):
            bg = f"{tokens[i]}_{tokens[i + 1]}"
            counts[bg] = counts.get(bg, 0.0) + 0.5
        for feat, c in counts.items():
            h = int(hashlib.md5(feat.encode("utf-8")).hexdigest()[:8], 16)
            idx = h % self._dim
            sign = 1.0 if (h >> 31) & 1 == 0 else -1.0
            vec[idx] += sign * (1.0 + math.log(c))  # sublinear term frequency

        # L2-normalize
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 1e-12:
            vec = [x / norm for x in vec]
        else:
            vec[0] = 1.0

        return vec
