"""A clone without any API key still reads invoices."""

import os
from unittest.mock import patch

import pytest

from document_processing.invoice.text_processor import _provider_with_a_key

MODAL = "https://modal.test"


@pytest.mark.parametrize("asked, keys, url, used", [
    ("gemini", {"GEMINI_API": "k", "GROQ_API_KEY": "k"}, MODAL, "gemini"),
    ("groq", {"GROQ_API_KEY": "k"}, "", "groq"), ("modal", {}, MODAL, "modal"),
    ("gemini", {"GROQ_API_KEY": "k"}, "", "groq"),
    ("gemini", {}, "", "local"), ("groq", {"GROQ_API_KEY": ""}, "", "local"), ("modal", {}, "", "local"),
])
def test_an_invoice_goes_to_a_provider_this_computer_can_use(asked, keys, url, used):
    with patch.dict(os.environ, keys, clear=True):
        assert _provider_with_a_key(asked, url) == used
