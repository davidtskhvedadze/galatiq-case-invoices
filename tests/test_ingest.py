from unittest.mock import MagicMock, patch

import pytest

from pipeline.ingest import ExtractionError, extract
from pipeline.schema import Invoice, LineItem

GOOD = Invoice(invoice_number="INV-1", vendor="Test", total=250.0, items=[LineItem(item="WidgetA", quantity=1)])
NO_NUMBER = GOOD.model_copy(update={"invoice_number": None})
NO_NUMBER_ANSWER = {"raw": None, "parsed": NO_NUMBER, "parsing_error": None}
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
    with patch("pipeline.ingest.ChatXAI", return_value=llm):
        assert extract("any text") == GOOD
    assert extractor.invoke.call_count == 2


def test_gives_up_after_three_bad_answers():
    llm, extractor = fake_model([BAD_ANSWER, BAD_ANSWER, BAD_ANSWER])
    with patch("pipeline.ingest.ChatXAI", return_value=llm):
        with pytest.raises(ExtractionError):
            extract("any text")
    assert extractor.invoke.call_count == 3
    
def test_asks_again_when_a_key_field_is_empty():  # invoice_1012.txt
    llm, extractor = fake_model([NO_NUMBER_ANSWER, GOOD_ANSWER])
    with patch("pipeline.ingest.ChatXAI", return_value=llm):
        assert extract("any text").invoice_number == "INV-1"
    assert extractor.invoke.call_count == 2
    assert "invoice_number" in extractor.invoke.call_args.args[0][-1][1]


def test_accepts_a_field_that_is_still_empty_after_asking_once():  # invoice_1009.json has no vendor
    llm, extractor = fake_model([NO_NUMBER_ANSWER, NO_NUMBER_ANSWER])
    with patch("pipeline.ingest.ChatXAI", return_value=llm):
        assert extract("any text").invoice_number is None
    assert extractor.invoke.call_count == 2


def test_keeps_the_valid_answer_if_the_second_look_breaks_the_schema():
    llm, extractor = fake_model([NO_NUMBER_ANSWER, BAD_ANSWER, BAD_ANSWER])
    with patch("pipeline.ingest.ChatXAI", return_value=llm):
        assert extract("any text") == NO_NUMBER
    assert extractor.invoke.call_count == 3