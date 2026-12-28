"""The chapter and section a passage of a Word file comes from.

Only Word files: their headings are marked in the file. A PDF's are guessed from its layout, and a wrong heading
moved the right passage down the results (measured 2026-12-28)."""

import re


def _plain(text: str) -> str:
    return re.sub(r"[\s|*#]+", " ", text or "").strip()


def word_sections(elements: list[dict]) -> list[tuple[str, tuple[str, ...]]]:
    """The parsed text blocks under a heading, each with its headings; empty for any other kind of file."""
    sections = []
    for element in elements or []:
        metadata = element.get("metadata") or {}
        if metadata.get("format") != "DOCX":
            continue
        # A figure or table caption is styled as a heading too, but it is not a section.
        path = tuple(title[:100] for title in metadata.get("section_path") or [] if not re.match(r"(Hình|Bảng) \d", title))
        text = _plain(element.get("text"))
        if path and len(text) >= 4:
            sections.append((text, path))
    return sections


def heading_of(passage: str, sections: list[tuple[str, tuple[str, ...]]]) -> str:
    """"Chapter > section" for the section most of the passage belongs to."""
    passage, held = _plain(passage), {}
    for text, path in sections:
        size = len(text)
        if text not in passage:  # a long block can be cut by the passage's edge
            parts = (size * quarters // 4 for quarters in (3, 2, 1)) if size > 120 else ()
            size = next((part for part in parts if text[:part] in passage or text[-part:] in passage), 0)
        if size:
            held[path] = held.get(path, 0) + size
    return " > ".join(max(held, key=held.get)) if held else ""


def saved_sections(connection, document_id: str | None = None) -> dict[str, list]:
    """word_sections of every stored Word file, or of one document."""
    rows = connection.execute(
        """SELECT document_id, elements FROM public.document_processing_outputs
           WHERE elements @> '[{"metadata": {"format": "DOCX"}}]' AND (%s::text IS NULL OR document_id = %s)""",
        (document_id, document_id)).fetchall()
    return {key: word_sections(elements) for key, elements in rows}
