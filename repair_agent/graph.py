"""LangGraph wiring. The call graph handles one customer; the day graph runs all of them."""

import operator
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from .agents import CallContext, CallState, calling_agent, decision_agent, detail_agent, faq_agent, human_handoff
from .brain import Brain
from .line import PhoneLine
from .mongo import Mongo
from .postgres import Postgres


def build_call_graph():
    graph = StateGraph(CallState, context_schema=CallContext)
    for node in (calling_agent, detail_agent, faq_agent, decision_agent, human_handoff):
        graph.add_node(node.__name__, node)

    def follow_next(state: CallState) -> str:
        return state["next"]

    graph.add_edge(START, "calling_agent")
    graph.add_conditional_edges("calling_agent", follow_next, {
        "call": "calling_agent", "details": "detail_agent", "decide": "decision_agent"})
    graph.add_conditional_edges("detail_agent", follow_next, {
        "details": "detail_agent", "faq": "faq_agent", "decide": "decision_agent"})
    graph.add_conditional_edges("faq_agent", follow_next, {
        "details": "detail_agent", "decide": "decision_agent"})
    graph.add_conditional_edges("decision_agent", lambda s: s["decision"].needs_human, {
        True: "human_handoff", False: END})
    graph.add_edge("human_handoff", END)
    return graph.compile(checkpointer=False, name="customer_call")


CALL_GRAPH = build_call_graph()


def run_call(visit_id: str, ctx: CallContext, run_config: dict | None = None) -> CallState:
    return CALL_GRAPH.invoke({"visit": ctx.pg.get_visit(visit_id)}, run_config, context=ctx)


# --- the whole day --------------------------------------------------------------------

@dataclass
class DayContext:
    pg: Postgres
    mongo: Mongo
    brain: Brain
    open_line: Callable[[str], PhoneLine]   # visit id -> phone line


class DayState(TypedDict, total=False):
    visit_date: date
    queue: list[str]                                  # visits still to call
    called: Annotated[list[str], operator.add]
    slot_released: bool


def load_visits(state: DayState, runtime: Runtime[DayContext]) -> dict:
    return {"queue": runtime.context.pg.uncalled_visits(state["visit_date"])}


def customer_call(state: DayState, runtime: Runtime[DayContext]) -> dict:
    """Run the call graph for the first visit in the queue."""
    ctx, (visit_id, *rest) = runtime.context, state["queue"]
    run_call(visit_id, CallContext(ctx.pg, ctx.mongo, ctx.brain, ctx.open_line(visit_id)),
             {"run_name": f"call {visit_id}"})
    return {"queue": rest, "called": [visit_id]}


def fill_waiting_list(state: DayState, runtime: Runtime[DayContext]) -> dict:
    """Offer each free slot to the waiting list. New offers are phoned like any other visit."""
    pg, mongo, day = runtime.context.pg, runtime.context.mongo, state["visit_date"]
    queue = []
    for slot in pg.free_slots(day):
        while slot in pg.free_slots(day) and (offer := pg.offer_to_waiting_list(day, slot)):
            mongo.log_decision(offer["id"], "offer", f"{slot} is free and {offer['name']} has waited longest for it.",
                               None, [])
            queue.append(offer["id"])
    return {"queue": queue}


def human_review(state: DayState, runtime: Runtime[DayContext]) -> dict:
    """Pause until a person answers {visit_id: 'confirm' | 'release' | 'done'}. Unanswered cases stay open."""
    pg, mongo = runtime.context.pg, runtime.context.mongo
    cases = [{"visit_id": c["visit_id"], "reason": c["reason"], "action": c["action"], **c["human"]}
             for c in mongo.open_human_cases()]
    if not cases:
        return {"slot_released": False}
    answers = interrupt({"cases": cases})   # the graph stops here and is resumed by `review`

    released = False
    for case in cases:
        visit_id, answer = case["visit_id"], answers.get(case["visit_id"])
        if answer not in ("confirm", "release", "done"):
            continue
        if case["action"] == "hold" and answer != "done":
            pg.apply_decision(pg.get_visit(visit_id), answer, f"Decided by a person: {answer}.")
            released |= answer == "release"
        mongo.close_human_case(visit_id, answer)
    return {"slot_released": released}


def build_day_graph(checkpointer=None):
    graph = StateGraph(DayState, context_schema=DayContext)
    for node in (load_visits, customer_call, fill_waiting_list, human_review):
        graph.add_node(node.__name__, node)

    graph.add_edge(START, "load_visits")
    graph.add_conditional_edges("load_visits", lambda s: bool(s["queue"]), {
        True: "customer_call", False: "fill_waiting_list"})
    graph.add_conditional_edges("customer_call", lambda s: bool(s["queue"]), {
        True: "customer_call", False: "fill_waiting_list"})
    graph.add_conditional_edges("fill_waiting_list", lambda s: bool(s["queue"]), {
        True: "customer_call", False: "human_review"})
    graph.add_conditional_edges("human_review", lambda s: s["slot_released"], {
        True: "fill_waiting_list", False: END})
    return graph.compile(checkpointer=checkpointer, name="repair_day")
