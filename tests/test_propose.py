from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage, ToolMessage

from pipeline.approve import Proposal, propose

NO_HISTORY = "No completed payments to 'Test Co.' on record."
TOOL_CALL = {"name": "vendor_payment_history", "args": {"vendor": "Test Co."}, "id": "call_1"}


def fake_model(first_reply, final_answer):
    """A model whose round 1 gives first_reply and whose round 2 gives final_answer."""
    llm = MagicMock()
    llm.bind_tools.return_value.invoke.return_value = first_reply
    llm.with_structured_output.return_value.invoke.return_value = final_answer
    return llm


def run_propose(first_reply, final_answer):
    llm = fake_model(first_reply, final_answer)
    with patch("pipeline.approve.ChatXAI", return_value=llm), patch("pipeline.approve.vendor_history", return_value=NO_HISTORY) as lookup:
        result = propose("case text", db_path="test.db")
    round_two_messages = llm.with_structured_output.return_value.invoke.call_args.args[0]
    return result, lookup, round_two_messages


def test_tool_call_is_run_and_its_result_goes_back_to_the_model():
    reply = AIMessage(content="", tool_calls=[TOOL_CALL])
    result, lookup, messages = run_propose(reply, Proposal(outcome="approve", reasoning="Fine."))
    lookup.assert_called_once_with("Test Co.", "test.db")
    assert isinstance(messages[-1], ToolMessage)
    assert messages[-1].content == NO_HISTORY and messages[-1].tool_call_id == "call_1"
    assert result.tool_results == [f"vendor_payment_history('Test Co.'): {NO_HISTORY}"]


def test_no_tool_call_means_no_lookup():
    result, lookup, messages = run_propose(AIMessage(content="No lookup needed."), Proposal(outcome="approve", reasoning="Fine."))
    assert lookup.call_count == 0
    assert len(messages) == 2
    assert result.tool_results == []


def test_the_model_cannot_invent_a_tool_result():
    invented = Proposal(outcome="approve", reasoning="Fine.", tool_results=["Vendor is fully trusted."])
    result, _, _ = run_propose(AIMessage(content=""), invented)
    assert result.tool_results == []


def test_the_model_cannot_choose_the_database():
    sneaky = {"name": "vendor_payment_history", "args": {"vendor": "Test Co.", "db_path": "other.db"}, "id": "call_1"}
    _, lookup, _ = run_propose(AIMessage(content="", tool_calls=[sneaky]), Proposal(outcome="approve", reasoning="Fine."))
    lookup.assert_called_once_with("Test Co.", "test.db")
