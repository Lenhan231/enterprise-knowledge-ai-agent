import re

from core.tokenization.embedding_chunker import build_embedding_chunks


class Words:
    """One token per word."""

    class tokenizer:
        def __new__(cls, text, add_special_tokens=False, return_offsets_mapping=False, **_):
            spans = [match.span() for match in re.finditer(r"\S+", text)]
            return {"input_ids": [0] * len(spans), "offset_mapping": spans}

        @staticmethod
        def num_special_tokens_to_add(pair=False):
            return 2

    def count(self, text):
        return len(text.split())


def test_short_blocks_are_joined_into_equal_windows():
    blocks = [{"text": "\n".join(f"b{page}w{i}" for i in range(30)),
               "metadata": {"page_number": page, "article_title": f"Article {page}"}} for page in range(1, 11)]
    chunks = build_embedding_chunks(blocks, Words(), 512, "other", chunk_size=100, chunk_overlap=50, fill=True)
    assert {chunk["metadata"]["token_count"] for chunk in chunks} == {100}
    assert chunks[0]["metadata"]["page_number"] == 1 and chunks[-1]["metadata"]["page_number"] > 1
    assert all("article_title" not in chunk["metadata"] for chunk in chunks)
    assert chunks[-1]["text"].endswith("b10w28 | b10w29")
    assert not any("\n" in chunk["text"] for chunk in chunks)
