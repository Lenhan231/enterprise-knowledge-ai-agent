"""Chunk legal text one article (Điều / Article) per chunk, title first.

The unit is the article itself, as in the benchmarked pipeline: no character-length cuts.
The token layer later windows articles over the embedding limit, keeping the Section line.
"""

from __future__ import annotations

import re
from typing import Any

from core.chunking.config import ChunkingConfig
from core.chunking.text.chunk_builder import build_text_chunk, build_text_chunks

_ARTICLE = re.compile(r"^\s*(?:Điều|Dieu|Article)\s+\d+[A-Za-z]?\s*[.:]\s*\S", re.IGNORECASE)
_CHAPTER = re.compile(r"^\s*(?:Chương|Chapter)\s+[IVXLC\d]+\b", re.IGNORECASE)
_TOC_TITLE = re.compile(r"^\s*(?:MỤC LỤC|TABLE OF CONTENTS|CONTENTS)\s*$", re.IGNORECASE)
_TOC_LINE = re.compile(r"(?:\.{4,}|…{2,}|(?:\.\s){4,})\s*\d*\s*$")
MIN_ARTICLES = 2


def build_article_chunks(
    entries: list[tuple[int, str, dict[str, Any]]],
    config: ChunkingConfig,
) -> list[tuple[int, int, dict[str, Any]]] | None:
    """Return (source_order, index, chunk) or None when the text has no article structure."""
    articles: list[dict[str, Any]] = []
    loose: list[tuple[int, str, dict[str, Any]]] = []
    chapter, chapter_open = "", False
    current: dict[str, Any] | None = None
    for order, text, metadata in entries:
        for raw in text.splitlines():
            line = raw.strip()
            if not line or _TOC_LINE.search(line) or _TOC_TITLE.match(line):
                continue
            if _CHAPTER.match(line):
                chapter, current, chapter_open = line, None, True
            elif _ARTICLE.match(line):
                chapter_open = False
                current = {"order": order, "title": line, "chapter": chapter[:80].rstrip(),  # OCR can fuse a page into a heading
                           "lines": [], "metadata": metadata}
                articles.append(current)
            elif chapter_open and current is None:
                chapter = f"{chapter} {line}"  # the chapter title often sits on the next line
            elif current is not None:
                current["lines"].append(line)
            else:
                loose.append((order, line, metadata))
    if len(articles) < MIN_ARTICLES:
        return None

    built: list[tuple[int, int, dict[str, Any]]] = []
    for number, article in enumerate(articles, start=1):
        heading = " > ".join(part for part in (article["chapter"], article["title"]) if part)
        # Metadata mirrors the Zalo Legal corpus: the article title is the only structural field
        # (the chapter stays in the passage text as the "Section:" line).
        metadata = {**article["metadata"], "article_title": article["title"]}
        body = "\n".join(article["lines"])
        text = f"Section: {heading}\n{body}" if body else f"Section: {heading}"
        # One chunk per article. The embedding step cuts windows by token and repeats the Section line.
        built.append((article["order"], 0, build_text_chunk(text, metadata, config, index=0)))
    for order, line, metadata in loose:
        for index, chunk in enumerate(build_text_chunks(
            line, metadata, ChunkingConfig("sentence", config.size, config.overlap),
        )):
            built.append((order, index, chunk))
    return built
