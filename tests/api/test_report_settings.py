from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main
from core.database import search_settings


def test_the_button_restores_what_the_report_recommends_and_nothing_else(monkeypatch):
    monkeypatch.delenv("RERANKER_URL", raising=False)
    saved = {"rerank_top": 5, "bm25_share": 60, "hybrid": True, "chunk_size": 256, "chunk_overlap": 0, "guardrails": False,
             "instruction": "mine", "reranker": "aiteamrr", "ocr_engine": "tesseract", "model": "openai/gpt-oss-20b"}
    main.app.dependency_overrides[main._require_admin] = lambda: {"role": "admin"}
    try:
        with patch.object(search_settings, "_saved", lambda: saved), patch.object(search_settings, "_merge", saved.update):
            client = TestClient(main.app)
            before = {item["name"]: item for item in client.get("/api/admin/report-settings").json()["settings"]}
            after = {item["name"]: item for item in client.put("/api/admin/report-settings").json()["settings"]}
            values = search_settings.load()
    finally:
        main.app.dependency_overrides.clear()
    assert before["rerank_top"]["used"] == 5 and before["rerank_top"]["report"] == 6
    different = {name for name, item in after.items() if item["used"] != item["report"]}
    assert {"chunk_size", "chunk_overlap"} <= different <= set(search_settings.REPORT_SLOW)
    assert after["chunk_size"]["slow"] and saved["chunk_size"] == 256, "stored chunks are not touched"
    assert (values["embedding_top"], values["rerank_top"], values["bm25_share"], values["hybrid"]) == (30, 6, 50, True)
    assert saved["guardrails"] is False and saved["instruction"] == "mine"


def test_only_an_administrator_reaches_it():
    assert TestClient(main.app).put("/api/admin/report-settings").status_code in (401, 403)


def test_the_report_values_are_ones_the_application_accepts():
    report = search_settings.REPORT
    search_settings.validate({**search_settings.defaults(), **report})
    assert report["reranker"] in search_settings.RERANKERS and report["model"] in search_settings.ANSWER_MODELS
    assert report["ocr_engine"] in search_settings.OCR_ENGINES
