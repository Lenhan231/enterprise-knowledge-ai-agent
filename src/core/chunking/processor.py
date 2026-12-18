"""Create shared text and table chunks from normalized parser output."""
# Used by both the chunking worker and the backend API's standard upload path.

from __future__ import annotations

import math
from typing import Any

from core.chunking.config import ChunkingConfig
from core.chunking.table.chunker import build_table_chunks
from core.chunking.table.references import resolve_table_references
from core.chunking.text.article import build_article_chunks
from core.chunking.text.chunk_builder import build_text_chunks


class ChunkingProcessor:
    """Downstream chunking stage shared by production and Upload Test."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.chunking = ChunkingConfig.from_config(self.config)

    def process(self, parsed: dict[str, Any]) -> dict[str, Any]:
        elements = parsed.get("elements", [])
        tables = parsed.get("tables", [])
        ordered_chunks: list[tuple[int, int, dict[str, Any]]] = []

        groups = list(self._text_groups(elements))
        text_config = self.chunking
        if text_config.strategy == "article":
            # One pipeline for everything: article chunks (or plain section blocks when the text has no
            # articles), with every table folded into the passage it belongs to. Token windows are cut at embedding
            # time, exactly like the benchmarked pipeline; no sentence splitting.
            article_chunks = build_article_chunks(groups, text_config)
            if article_chunks is not None:
                ordered_chunks.extend(article_chunks)
            else:
                for source_order, text, metadata in self._page_blocks(groups):
                    ordered_chunks.append((source_order, 0, {"text": text, "metadata": {**metadata, "rq2_windows": True}}))
            self._fold_tables(ordered_chunks, self._table_entries(elements, tables))
            ordered_chunks.sort(key=lambda item: (item[0], item[1]))
            groups = []
            tables_done = True
        else:
            tables_done = False
        for source_order, text, metadata in groups:
            for index, chunk in enumerate(build_text_chunks(text, metadata, text_config)):
                ordered_chunks.append((source_order, index, chunk))

        for source_order, table, metadata in ([] if tables_done else self._table_entries(elements, tables)):
            for index, chunk in enumerate(build_table_chunks(
                table, self.chunking, metadata=metadata,
            )):
                ordered_chunks.append((source_order, index, chunk))

        ordered_chunks.sort(key=lambda item: (item[0], item[1]))
        chunks = self._merge_short_text_chunks([item[2] for item in ordered_chunks])
        for index, chunk in enumerate(chunks):
            chunk["text"] = str(chunk.get("text") or "").strip()
            chunk["metadata"].update({
                "chunk_index": index,
                "actual_char_count": len(chunk["text"]),
            })

        output = dict(parsed)
        output["chunks"] = chunks
        return output

    MIN_BLOCK_CHARS = 300

    @classmethod
    def _page_blocks(cls, groups):
        """Without articles, one block per page (a slide or a page of prose); a block under MIN_BLOCK_CHARS is
        carried into the next one so titles and one-line fragments never stand alone."""
        blocks: list[list] = []
        for source_order, text, metadata in groups:
            key = (metadata.get("page_number"), metadata.get("sheet_name"), metadata.get("slide_number"))
            if blocks and blocks[-1][3] == key:
                blocks[-1][1] += "\n\n" + text
            else:
                blocks.append([source_order, text, metadata, key])
        merged, carry = [], None
        for index, (order, text, metadata, key) in enumerate(blocks):
            if carry is not None:
                order, text, metadata = carry[0], carry[1] + "\n\n" + text, carry[2]
                carry = None
            if len(text) < cls.MIN_BLOCK_CHARS and index + 1 < len(blocks):
                carry = (order, text, metadata)
                continue
            merged.append((order, text, metadata))
        return merged

    def _fold_tables(self, ordered_chunks: list, entries) -> None:
        """Append each table's text to the passage just before it; a table with no passage before it stands alone."""
        for source_order, table, metadata in entries:
            text = "\n".join(
                chunk["text"] for chunk in build_table_chunks(table, self.chunking, metadata=metadata)
            ).strip()
            if not text:
                continue
            owner = max((item for item in ordered_chunks if item[0] <= source_order),
                        key=lambda item: (item[0], item[1]), default=None)
            if owner is None:
                ordered_chunks.append((source_order, 0, {"text": text, "metadata": {**metadata, "rq2_windows": True}}))
                continue
            chunk = owner[2]
            chunk["text"] = f"{chunk['text'].rstrip()}\n\n{text}"
            chunk["metadata"].setdefault("table_indices", []).append(metadata.get("table_index"))

    @staticmethod
    def _text_groups(elements: list[dict[str, Any]]):
        groups: list[tuple[int, str, dict[str, Any]]] = []
        pending_text = ""
        pending_metadata: dict[str, Any] | None = None
        pending_key: tuple[Any, ...] | None = None
        pending_order = 0

        def flush() -> None:
            nonlocal pending_text, pending_metadata, pending_key
            if pending_text and pending_metadata is not None:
                groups.append((pending_order, pending_text, pending_metadata))
            pending_text = ""
            pending_metadata = None
            pending_key = None

        for source_order, element in enumerate(elements):
            metadata = dict(element.get("metadata") or {})
            element_type = str(metadata.get("element_type") or metadata.get("layout_type") or "text").lower()
            if element_type == "table" or "table_ref" in element:
                flush()
                continue
            text = str(element.get("text") or "").strip()
            if not text:
                continue
            path = metadata.get("section_path")
            section = tuple(path) if isinstance(path, list) else (str(metadata.get("section_title") or ""),)
            key = (
                metadata.get("page_number"), metadata.get("sheet_name"),
                metadata.get("slide_number"), metadata.get("paragraph_index"),
                section, element_type,
            )
            if pending_text and key == pending_key:
                pending_text += "\n\n" + text
                if metadata.get("source_elements"):
                    pending_metadata["source_elements"] = [
                        *pending_metadata.get("source_elements", []), *metadata["source_elements"],
                    ]
            else:
                flush()
                pending_text = text
                pending_metadata = metadata
                pending_key = key
                pending_order = source_order
        flush()
        return groups

    @staticmethod
    def _table_entries(elements: list[dict[str, Any]], tables: list[dict[str, Any]]):
        referenced = resolve_table_references(elements, tables)
        for table_ref, (source_order, metadata) in referenced.items():
            table_metadata = tables[table_ref].get("metadata") or {}
            for key in ("section_title", "section_path", "heading_level"):
                if not metadata.get(key) and table_metadata.get(key):
                    metadata[key] = table_metadata[key]
            if not metadata.get("section_title") and metadata.get("section_path"):
                metadata["section_title"] = metadata["section_path"][-1]
            if not metadata.get("section_title") and source_order:
                metadata.update(ChunkingProcessor._adjacent_table_section(
                    elements[source_order - 1], metadata,
                ))
            metadata.setdefault("table_index", tables[table_ref].get("table_index", table_ref))

        entries = []
        for table_ref, table in enumerate(tables):
            if table_ref in referenced:
                source_order, metadata = referenced[table_ref]
            else:
                source_order = len(elements) + table_ref
                metadata = dict(table.get("metadata") or {})
                metadata.setdefault("table_index", table.get("table_index", table_ref))
            metadata.update({"element_type": "table", "layout_type": "table"})
            entries.append((source_order, table, metadata))
        return entries

    @staticmethod
    def _adjacent_table_section(heading: dict[str, Any], table_metadata: dict[str, Any]) -> dict[str, Any]:
        """Recover only an immediately preceding, geometrically adjacent heading."""
        metadata = heading.get("metadata") or {}
        if (metadata.get("element_type") or metadata.get("layout_type")) not in {"title", "section_header"}:
            return {}
        if metadata.get("page_number") is None or metadata.get("page_number") != table_metadata.get("page_number"):
            return {}
        if any(m.get("bbox_coordinate_origin") != "TOPLEFT" for m in (metadata, table_metadata)):
            return {}
        boxes = [m.get("bbox") for m in (metadata, table_metadata)]
        if any(not isinstance(box, list) or len(box) != 4 or any(
            not isinstance(v, (int, float)) or not math.isfinite(v) for v in box
        ) for box in boxes):
            return {}
        h, t = boxes
        if h[0] >= h[2] or h[1] >= h[3] or t[0] >= t[2] or t[1] >= t[3]:
            return {}
        # shortcut: infer only adjacent same-page headings; complex layouts need explicit parser links.
        if not (0 <= t[1] - h[3] <= 2 * (h[3] - h[1]) and t[0] <= (h[0] + h[2]) / 2 <= t[2]):
            return {}
        title = str(metadata.get("section_title") or heading.get("text") or "").strip()
        if not title:
            return {}
        section = {key: metadata[key] for key in ("section_path", "heading_level") if metadata.get(key)}
        section["section_title"] = title
        if metadata.get("source_elements"):
            section["source_elements"] = [*table_metadata.get("source_elements", []), *metadata["source_elements"]]
        return section

    def _merge_short_text_chunks(self, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Merge heading-only fragments into nearby prose before downstream indexing."""
        merged: list[dict[str, Any]] = []

        def retain_sources(target: dict, source: dict) -> None:
            if source.get("source_elements"):
                values = list(target.get("source_elements", []))
                values.extend(item for item in source["source_elements"] if item not in values)
                target["source_elements"] = values

        def location(metadata: dict[str, Any]) -> tuple[Any, ...]:
            path = metadata.get("section_path")
            section = tuple(path) if isinstance(path, list) else (str(metadata.get("section_title") or ""),)
            return (metadata.get("page_number"), metadata.get("sheet_name"), metadata.get("slide_number"), section)

        def join_text(left: str, right: str, metadata: dict[str, Any]) -> str:
            title = str(metadata.get("section_title") or "").strip()
            prefix = f"Section: {title}" if title else ""
            parts = []
            for value in (left.strip(), right.strip()):
                if prefix and value.startswith(prefix + "\n"):
                    value = value[len(prefix):].lstrip("\n")
                if value:
                    parts.append(value)
            body = "\n\n".join(parts)
            return f"{prefix}\n{body}" if prefix and body else body

        for index, chunk in enumerate(chunks):
            text = str(chunk.get("text") or "").strip()
            metadata = chunk.get("metadata") or {}
            element = str(metadata.get("element_type") or metadata.get("layout_type") or "text").lower()
            if metadata.get("article_title") or metadata.get("rq2_windows"):
                merged.append(chunk)  # one article or section block stays one chunk, however short
                continue
            if index + 1 < len(chunks):
                next_metadata = chunks[index + 1].get("metadata") or {}
                title = str(metadata.get("section_title") or "").strip()
                heading = text.splitlines()[0].strip().strip("#* ") if text else ""
                if title and location(metadata) == location(next_metadata) and heading == title and str(next_metadata.get("section_title") or "").strip() == title:
                    retain_sources(next_metadata, metadata)
                    continue
            if element in {"text", "title", "paragraph"} and 0 < len(text) < 80 and index + 1 < len(chunks):
                following = chunks[index + 1]
                following_metadata = following.get("metadata") or {}
                following_type = str(following_metadata.get("element_type") or following_metadata.get("layout_type") or "text").lower()
                following_text = str(following.get("text") or "")
                if (
                    following_type in {"text", "paragraph"}
                    and location(metadata) == location(following_metadata)
                    and len(text) + len(following_text) + 2 <= self.chunking.size
                ):
                    following["text"] = join_text(text, following_text, following_metadata)
                    retain_sources(following_metadata, metadata)
                    continue
            if element in {"text", "title", "paragraph"} and 0 < len(text) < 80 and merged:
                previous = merged[-1]
                previous_metadata = previous.get("metadata") or {}
                previous_type = str(previous_metadata.get("element_type") or previous_metadata.get("layout_type") or "text").lower()
                previous_text = str(previous.get("text") or "")
                if (
                    previous_type in {"text", "paragraph"}
                    and location(metadata) == location(previous_metadata)
                    and len(previous_text) + len(text) + 2 <= self.chunking.size
                ):
                    previous["text"] = join_text(previous_text, text, previous_metadata)
                    retain_sources(previous_metadata, metadata)
                    continue
            merged.append(chunk)
        return merged
