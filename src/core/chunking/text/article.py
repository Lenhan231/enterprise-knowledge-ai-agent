"""Chunk legal text one article (Điều / Article) per chunk, title first."""

from __future__ import annotations

import re
from typing import Any

from core.chunking.config import ChunkingConfig
from core.chunking.text.chunk_builder import build_text_chunk, build_text_chunks
from core.chunking.text.router import split_text

_ARTICLE = re.compile(r"^\s*(?:Điều|Dieu|Article)\s+\d+[A-Za-z]?\s*[.:]\s*\S", re.IGNORECASE)
_CHAPTER = re.compile(r"^\s*(?:Chương|Chapter)\s+[IVXLC\d]+\b", re.IGNORECASE)
_CLAUSE = re.compile(r"^\s*(?:\d+|[a-zđ]|[ivx]+)[.)]\s+\S|^\s*\([a-zđ0-9]+\)\s+\S", re.IGNORECASE)
_TOC_TITLE = re.compile(r"^\s*(?:MỤC LỤC|TABLE OF CONTENTS|CONTENTS)\s*$", re.IGNORECASE)
_TOC_LINE = re.compile(r"(?:\.{4,}|…{2,}|(?:\.\s){4,})\s*\d*\s*$")
MIN_ARTICLES = 2


def _split_clauses(title: str, lines: list[str], size: int) -> list[list[str]]:
    """Group body lines under one article, splitting only at clause starts."""
    groups: list[list[str]] = []
    current: list[str] = []
    length = len(title)
    pieces: list[str] = []
    for line in lines:  # a scanned paragraph can arrive as one very long line
        if len(line) > size * 3 // 2:
            pieces.extend(split_text(line, size=size, overlap=0, strategy="sentence"))
        else:
            pieces.append(line)
    for line in pieces:
        # Prefer clause/point starts; otherwise never let one chunk pass 1.5x the size.
        if current and length + len(line) > size and (_CLAUSE.match(line) or length + len(line) > size * 3 // 2):
            groups.append(current)
            current, length = [], len(title)
        current.append(line)
        length += len(line) + 1
    if current:
        groups.append(current)
    return groups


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
    for article in articles:
        heading = " > ".join(part for part in (article["chapter"], article["title"]) if part)
        groups = _split_clauses(heading, article["lines"], config.size) or [[]]
        for part, lines in enumerate(groups):
            metadata = {**article["metadata"], "article_title": article["title"],
                        "section_title": heading, "article_part": part + 1}
            if article["chapter"]:
                metadata["chapter"] = article["chapter"]
            body = "\n".join(lines)
            text = f"Section: {heading}\n{body}" if body else f"Section: {heading}"
            built.append((article["order"], part, build_text_chunk(text, metadata, config, index=part)))
    for order, line, metadata in loose:
        for index, chunk in enumerate(build_text_chunks(
            line, metadata, ChunkingConfig("sentence", config.size, config.overlap),
        )):
            built.append((order, index, chunk))
    return built
