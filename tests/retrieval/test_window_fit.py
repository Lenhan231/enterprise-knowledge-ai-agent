from types import SimpleNamespace

from core.tokenization.embedding_chunker import rq2_windows


def test_a_window_that_grows_when_retokenized_is_shrunk_to_fit():
    def tokenizer(text, return_offsets_mapping=False, **kwargs):
        if return_offsets_mapping:
            return {"offset_mapping": [(i, i + 1) for i in range(len(text))]}
        return {"input_ids": [0] * (len(text) + 1)}  # a slice on its own costs one extra token

    windows = rq2_windows(SimpleNamespace(tokenizer=tokenizer), "x" * 20, size=8, stride=4)
    assert windows and all(len(tokenizer(part)["input_ids"]) <= 8 for part in windows)
