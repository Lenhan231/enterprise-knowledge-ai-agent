"""A picture in the chat box: its words come back as text to check, and nothing is asked or kept."""

import base64
import os
from io import BytesIO
from unittest.mock import patch

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.agents import router

SECRET = "test-only-picture-question-secret-32-chars"
URL = "/api/agents/picture-question"


@pytest.fixture
def send():
    application = FastAPI()
    application.include_router(router)
    token = jwt.encode({"sub": "someone", "role": "employee"}, SECRET, algorithm="HS256")
    with patch.dict(os.environ, {"AUTH_SECRET_KEY": SECRET, "DOCUMENT_VISION_CAPTIONS": "true"}), \
            TestClient(application) as client:
        yield lambda content, signed_in=True: client.post(
            URL, files={"picture": ("a.jpg", content)}, headers={"Authorization": f"Bearer {token}"} if signed_in else {})


def jpeg():
    output = BytesIO()
    Image.new("RGB", (30, 20), "white").save(output, "JPEG")
    return output.getvalue()


def test_words_in_the_picture_are_returned(send):
    with patch("core.llm.groq_provider.GroqProvider") as provider:
        provider.return_value.generate.return_value = "Nghỉ phép báo trước mấy ngày?"
        response = send(jpeg())
    assert response.json() == {"text": "Nghỉ phép báo trước mấy ngày?"}
    prompt, picture = provider.return_value.generate.call_args.args[0][0]["content"]
    assert "Chép lại" in prompt["text"] and picture["image_url"].startswith("data:image/png;base64,")


def test_signed_out_other_files_large_files_and_the_off_switch_never_reach_the_model(send):
    with patch("core.llm.groq_provider.GroqProvider") as provider:
        assert send(jpeg(), signed_in=False).status_code == 401
        assert send(b"not a picture").status_code == 422
        assert send(b"0" * (4 * 1024 * 1024 + 1)).status_code == 413
        with patch.dict(os.environ, {"DOCUMENT_VISION_CAPTIONS": "false"}):
            assert send(jpeg()).status_code == 403
    provider.assert_not_called()


def test_busy_model_asks_to_try_again(send):
    class RateLimitError(Exception):
        pass
    with patch("core.llm.groq_provider.GroqProvider") as provider:
        provider.return_value.generate.side_effect = RateLimitError
        response = send(jpeg())
    assert response.status_code == 503 and "đông" in response.json()["detail"]


def test_without_a_groq_key_the_words_are_read_with_ocr(send):
    parsed = {"elements": [{"text": "Nghỉ phép"}, {"text": ""}, {"text": "12 ngày"}]}
    with patch("core.llm.groq_provider.GroqProvider") as provider, \
            patch("core.services.client.post", return_value=parsed) as post, \
            patch.dict(os.environ, {"FAST_PDF_PROCESSING_URL": "http://quick.test"}):
        provider.return_value.has_keys = False
        provider.return_value.generate.side_effect = RuntimeError("image input is not supported")
        assert send(jpeg()).json() == {"text": "Nghỉ phép\n12 ngày"}
        url, path, sent = post.call_args.args
    assert (url, path, sent["config"]) == ("http://quick.test", "/parse", {"parser_engine": "fast_pdf"})
    assert base64.b64decode(sent["content"]).startswith(b"%PDF-")
