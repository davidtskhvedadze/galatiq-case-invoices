from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from pipeline.approve import (
    MAX_REVISIONS,
    Critique,
    Decision,
    PolicyResult,
    Proposal,
    apply_policy,
    case_file,
    critique,
    finalize,
    propose,
)
from pipeline.ingest import extract, load_text
from pipeline.pay import PaymentResult, check_duplicate, pay
from pipeline.schema import Invoice
from pipeline.validate import DB_PATH, Flag, validate


class State(TypedDict, total=False):
    invoice_path: str
    db_path: str
    invoice: Invoice
    flags: list[Flag]
    policy: PolicyResult
    case: str
    proposal: Proposal
    verdict: Critique
    revisions: int
    model_error: str
    decision: Decision
    payment: PaymentResult
    status: str  # paid, held (a person must look) or rejected (the vendor must fix it)
    error: str


def ingest_node(state: State) -> dict:
    try:
        return {"invoice": extract(load_text(state["invoice_path"]))}
    except Exception as error:
        return {"status": "held", "error": f"Could not read the invoice ({type(error).__name__}: {error})."}


def validate_node(state: State) -> dict:
    invoice, db_path = state["invoice"], state["db_path"]
    flags = validate(invoice, db_path) + check_duplicate(invoice, db_path)
    policy = apply_policy(invoice, flags)
    return {"flags": flags, "policy": policy, "case": case_file(invoice, flags, policy), "revisions": 0}


def propose_node(state: State) -> dict:
    verdict = state.get("verdict")  # set only when the critic has already rejected a proposal
    try:
        proposal = propose(state["case"], feedback=verdict.issues if verdict else None, db_path=state["db_path"])
    except Exception as error:
        return {"model_error": type(error).__name__}
    return {"proposal": proposal, "revisions": state["revisions"] + (1 if verdict else 0)}


def critique_node(state: State) -> dict:
    try:
        return {"verdict": critique(state["case"], state["proposal"])}
    except Exception as error:
        return {"model_error": type(error).__name__}


def decide_node(state: State) -> dict:
    decision = finalize(
        state["policy"], state.get("proposal"), state.get("verdict"), state["revisions"], state.get("model_error")
    )
    if decision.outcome == "approve":
        return {"decision": decision}
    return {"decision": decision, "status": "held" if decision.outcome == "review" else "rejected"}


def pay_node(state: State) -> dict:
    payment = pay(state["invoice"], state["db_path"])
    return {"payment": payment, "status": "paid" if payment.status == "paid" else "held"}


def after_ingest(state: State) -> str:
    return "validate" if "invoice" in state else END


def after_propose(state: State) -> str:
    return "decide" if "model_error" in state else "critique"


def after_critique(state: State) -> str:
    if "model_error" in state or state["verdict"].agrees or state["revisions"] == MAX_REVISIONS:
        return "decide"
    return "propose"  # the loop: back to the approver with the critic's issues


def after_decide(state: State) -> str:
    return "pay" if state["decision"].outcome == "approve" else END


builder = StateGraph(State)
builder.add_node("ingest", ingest_node)
builder.add_node("validate", validate_node)
builder.add_node("propose", propose_node)
builder.add_node("critique", critique_node)
builder.add_node("decide", decide_node)
builder.add_node("pay", pay_node)

builder.add_edge(START, "ingest")
builder.add_conditional_edges("ingest", after_ingest, ["validate", END])
builder.add_edge("validate", "propose")
builder.add_conditional_edges("propose", after_propose, ["critique", "decide"])
builder.add_conditional_edges("critique", after_critique, ["propose", "decide"])
builder.add_conditional_edges("decide", after_decide, ["pay", END])
builder.add_edge("pay", END)

app = builder.compile()


def run(invoice_path: str, db_path: str = DB_PATH, on_stage=None) -> State:
    """Process one invoice. Whatever goes wrong, the result is 'held', never a crash and never a payment."""
    state: State = {"invoice_path": invoice_path, "db_path": db_path}
    try:
        for mode, chunk in app.stream(state, stream_mode=["updates", "values"]):
            if mode == "values":
                state = chunk  # the whole state after the latest step
            elif on_stage:
                for stage, update in chunk.items():
                    on_stage(stage, update)  # only what that stage added or changed
    except Exception as error:
        return {**state, "status": "held", "error": f"Pipeline error ({type(error).__name__}: {error}). A person must check."}
    return state