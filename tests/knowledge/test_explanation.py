import json
from types import SimpleNamespace

import pytest

from core.agents.knowledge.explanation import ExplainRequest, explain

REQUEST = ExplainRequest(question="shikegaqa là ai", searched=["Shikegaqa là ai?"], reply="Không đủ dữ liệu [S0]",
                         passages=[{"source_id": "S1", "content": "Ông Sakaguchi."}])


def _llm(reply):
    return SimpleNamespace(generate=lambda prompt, **_: reply)


def test_only_names_in_the_question_and_passages_that_were_read_are_kept():
    reply = "```json\n" + json.dumps({"reason": "Không đoạn nào nhắc.", "names": ["Shikegaqa", "shikegaqa", "Sakaguchi", " "],
                                      "closest": [{"source": "S1", "note": "người khác"}, {"source": "S9", "note": "bịa"}]}) + "\n```"
    counted = []
    told = explain(_llm(reply), REQUEST, lambda names: counted.extend(names) or {"total": 1, "names": []})
    assert [name.casefold() for name in counted] == ["shikegaqa"]
    assert told["closest"] == [{"source": "S1", "note": "người khác"}] and told["reason"] == "Không đoạn nào nhắc."


def test_a_reply_that_is_not_json_is_an_error():
    with pytest.raises(ValueError):
        explain(_llm("Tôi không biết"), REQUEST)


def test_only_an_administrator_can_ask():
    from app.main import _require_admin, app

    route = next(route for route in app.routes if getattr(route, "path", "") == "/api/admin/explain-answer")
    assert _require_admin in [dependency.call for dependency in route.dependant.dependencies]
