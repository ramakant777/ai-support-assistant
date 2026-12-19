"""Keyword search over a folder of Markdown files, one article per heading."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "be",
        "can",
        "do",
        "does",
        "for",
        "how",
        "i",
        "in",
        "is",
        "it",
        "my",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "with",
        "work",
        "you",
        "your",
    ]
)


@dataclass(frozen=True)
class Article:
    source: str
    text: str


def _tokens(text: str) -> list[str]:
    words = (w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS)
    # Light plural handling, so "refunds" matches "refund".
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words]


class KnowledgeBase:
    def __init__(self, articles: list[Article]) -> None:
        self._articles = articles
        self._words = [Counter(_tokens(f"{a.source} {a.text}")) for a in articles]

    @classmethod
    def from_directory(cls, directory: Path) -> "KnowledgeBase":
        articles = []
        for path in sorted(directory.glob("*.md")):
            for section in re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]:
                heading, _, body = section.partition("\n")
                articles.append(Article(f"{path.stem}: {heading.strip()}", body.strip()))
        return cls(articles)

    def search(self, query: str, limit: int = 3) -> list[Article]:
        total = len(self._articles)
        scores = [0.0] * total
        for word in set(_tokens(query)):
            matches = [i for i, words in enumerate(self._words) if word in words]
            for i in matches:
                # Rare words count for more than words found in most articles.
                scores[i] += math.log(1 + total / len(matches))
        order = sorted(range(total), key=lambda i: scores[i], reverse=True)
        return [self._articles[i] for i in order[:limit] if scores[i] > 0]
