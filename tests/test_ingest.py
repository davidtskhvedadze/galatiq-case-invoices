from unittest.mock import MagicMock, patch

import pytest

from ingest import ExtractionError, extract
from schema import Invoice, LineItem

GOOD = Invoice(vendor="Test", items=[LineItem(item="WidgetA", quantity=1)])
BAD_ANSWER = {"raw": None, "parsed": None, "parsing_error": ValueError("quantity must be an integer")}
GOOD_ANSWER = {"raw": None, "parsed": GOOD, "parsing_error": None}


def fake_model(answers):
    extractor = MagicMock()
    extractor.invoke.side_effect = answers
    llm = MagicMock()
    llm.with_structured_output.return_value = extractor
    return llm, extractor


def test_recovers_after_one_bad_answer():
    llm, extractor = fake_model([BAD_ANSWER, GOOD_ANSWER])
    with patch("ingest.ChatXAI", return_value=llm):
        assert extract("any text") == GOOD
    assert extractor.invoke.call_count == 2


def test_gives_up_after_three_bad_answers():
    llm, extractor = fake_model([BAD_ANSWER, BAD_ANSWER, BAD_ANSWER])
    with patch("ingest.ChatXAI", return_value=llm):
        with pytest.raises(ExtractionError):
            extract("any text")
    assert extractor.invoke.call_count == 3