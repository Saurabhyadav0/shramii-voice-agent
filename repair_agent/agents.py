"""The agents, as LangGraph nodes for one phone call. graph.py connects them."""

import logging
import operator
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, TypedDict

from langgraph.runtime import Runtime

from . import config, guards
from .brain import Brain
from .knowledge import retriever
from .line import PhoneLine
from .messages import text
from .models import CustomerReply, Decision, Issue
from .mongo import Mongo
from .policy import decide
from .postgres import Postgres

log = logging.getLogger(__name__)


@dataclass
class CallContext:
    """Connections a call needs. Kept out of the state, which holds only plain data."""

    pg: Postgres
    mongo: Mongo
    brain: Brain
    line: PhoneLine


class CallState(TypedDict, total=False):
    visit: dict
    next: Literal["call", "details", "faq", "decide"]   # read by the conditional edges
    # calling agent
    connected: bool
    attempts: int
    menu_tries: int
    cancelled: bool
    # detail agent
    prompt: str                    # what to ask next
    turns: int
    slot: str | None               # agreed slot; None while open
    original_slot: str | None
    slot_issue: Issue | None       # why the slot is still open
    slot_tries: int
    offered: list[str]
    problem: str | None
    landmark: str | None
    question: str | None
    after_faq: Literal["details", "decide"]
    # result
    issue: Issue | None
    notes: Annotated[list[str], operator.add]          # follow-ups that do not block the visit
    transcript: Annotated[list[dict], operator.add]
    extracted: Annotated[list[dict], operator.add]
    decision: Decision


@dataclass
class Talk:
    """Speaks and listens on the line, and keeps the transcript."""

    line: PhoneLine
    language: str
    transcript: list[dict] = field(default_factory=list)

    def say_text(self, message: str) -> None:
        self.line.say(message, self.language)
        self.transcript.append({"speaker": "agent", "text": message})

    def say(self, key: str, **values: Any) -> None:
        self.say_text(text(self.language, key, **values))

    def hear(self) -> str | None:
        heard = self.line.listen()
        self.transcript.append({"speaker": "customer", "text": heard})
        return heard


def understand(state: CallState, ctx: CallContext, heard: str, asked: str) -> CustomerReply:
    visit = state["visit"]
    return ctx.brain.understand(heard, asked=asked, appliance=visit["appliance"],
                                booked_slot=visit["booked_slot"], offered=state.get("offered", []))


# --- 1. Calling agent -----------------------------------------------------------------

KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule"}
SPOKEN = {"confirm": "confirm", "cancel": "cancel", "reschedule": "reschedule",
          "not_home": "reschedule", "do_not_call": "do_not_call"}


def read_menu_reply(state: CallState, ctx: CallContext, raw: str | None) -> str:
    """Turn a key press, or speech instead of a key, into one meaning."""
    if raw is None:
        return "no_input"
    if raw.strip().isdigit():
        return KEYS.get(raw.strip(), "wrong_key")
    if guards.is_hazard(raw):
        return "urgent"
    if guards.is_do_not_call(raw):
        return "do_not_call"
    try:
        reply = understand(state, ctx, raw, text("en", "menu"))
    except Exception:
        log.warning("Menu speech not understood for %s", state["visit"]["id"], exc_info=True)
        return "wrong_key"
    return "urgent" if reply.urgent else SPOKEN.get(reply.intent, "wrong_key")


def calling_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """One dial or one menu try. The graph loops back here for a redial or a wrong key."""
    ctx, visit = runtime.context, state["visit"]
    talk = Talk(ctx.line, visit["language"])

    if visit["do_not_call"]:  # never dial a blocked number
        return {"issue": Issue.DO_NOT_CALL, "next": "decide"}

    if not state.get("connected"):
        if not ctx.line.dial():
            ctx.pg.save_response(visit["id"], None, "no_answer")
            attempts = state.get("attempts", 0) + 1
            update = {"attempts": attempts, "transcript": [{"speaker": "system", "text": f"No answer, call {attempts}"}]}
            if attempts < config.MAX_CALL_ATTEMPTS:
                return {**update, "next": "call"}
            return {**update, "issue": Issue.NO_ANSWER, "next": "decide"}
        talk.say("offer" if visit["waiting_list_id"] else "greeting",
                 name=visit["name"], appliance=visit["appliance"], slot=visit["booked_slot"])

    talk.say("menu")
    raw = talk.hear()
    meaning = read_menu_reply(state, ctx, raw)
    ctx.pg.save_response(visit["id"], raw, meaning)
    update = {"connected": True, "transcript": talk.transcript}

    if meaning in ("wrong_key", "no_input"):
        tries = state.get("menu_tries", 0) + 1
        update["menu_tries"] = tries
        if tries < config.MAX_MENU_TRIES:
            talk.say(meaning)
            return {**update, "next": "call"}
        talk.say("too_many_tries")
        return {**update, "issue": Issue.WRONG_KEY, "next": "decide"}

    if meaning == "cancel":
        talk.say("cancelled")
        return {**update, "cancelled": True, "next": "decide"}
    if meaning in ("urgent", "do_not_call"):
        return {**update, "issue": stop_call(talk, ctx, visit, Issue(meaning)), "next": "decide"}

    update |= {"next": "details", "original_slot": visit["booked_slot"]}
    if meaning == "confirm":
        talk.say("confirmed")
        questions = [text(visit["language"], k) for k in ("ask_problem", "ask_landmark", "ask_time_ok")]
        return {**update, "slot": visit["booked_slot"], "prompt": " ".join(questions)}

    talk.say("reschedule")
    free = ctx.pg.free_slots(visit["visit_date"])
    if not free:
        talk.say("none_free")
        return {**update, "issue": Issue.SLOT_FULL, "next": "decide"}
    return {**update, "slot": None, "slot_issue": Issue.NO_SLOT, "offered": free,
            "prompt": text(visit["language"], "ask_slot", slots=free)}


def stop_call(talk: Talk, ctx: CallContext, visit: dict, issue: Issue) -> Issue:
    """Safety hazard or 'do not call': say the right thing now and ask nothing more."""
    if issue is Issue.DO_NOT_CALL:
        ctx.pg.block_calls(visit["customer_id"])
        talk.say("do_not_call")
    else:
        talk.say("hazard")
    return issue


# --- 2. Detail agent ------------------------------------------------------------------

def detail_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """One question and one reply. The graph loops back here while something is missing."""
    ctx, visit = runtime.context, state["visit"]
    talk = Talk(ctx.line, visit["language"])
    turns = state.get("turns", 0) + 1
    update: dict = {"turns": turns, "transcript": talk.transcript, "question": None}

    talk.say_text(state["prompt"])
    heard = talk.hear()
    if heard is None:
        return update | finish_details(state, Issue.HUNG_UP)

    # Keyword checks first: they work even when the model is down.
    if guards.is_hazard(heard):
        return update | {"problem": heard, "issue": stop_call(talk, ctx, visit, Issue.URGENT), "next": "decide"}
    if guards.is_do_not_call(heard):
        return update | {"issue": stop_call(talk, ctx, visit, Issue.DO_NOT_CALL), "next": "decide"}

    try:
        reply = understand(state, ctx, heard, state["prompt"])
    except Exception as error:
        log.warning("Reply not understood for %s: %s", visit["id"], error)
        return update | {"issue": Issue.MODEL_ERROR, "next": "decide"}

    update["extracted"] = [reply.model_dump()]
    update["problem"] = reply.problem or state.get("problem")
    update["landmark"] = reply.landmark or state.get("landmark")

    if reply.urgent or reply.intent == "do_not_call":
        issue = Issue.URGENT if reply.urgent else Issue.DO_NOT_CALL
        return update | {"issue": stop_call(talk, ctx, visit, issue), "next": "decide"}
    if reply.intent == "cancel":
        talk.say("cancelled")
        return update | {"cancelled": True, "next": "decide"}
    if reply.other_day:
        talk.say("other_day", day=reply.other_day)
        return update | {"issue": Issue.OTHER_DAY, "next": "decide", "notes": [f"wants {reply.other_day}"]}

    slot_update, slot_question = settle_slot(state, ctx, talk, reply)
    update |= slot_update
    now = {**state, **update}

    if now.get("slot") is None and (now["slot_tries"] >= config.MAX_SLOT_TRIES or not now["offered"]):
        update |= finish_details(now, Issue.NO_SLOT)
    else:
        missing = [k for k in ("problem", "landmark") if not now.get(k)]
        if (missing or slot_question) and turns < config.MAX_DETAIL_TURNS:
            questions = [slot_question] if slot_question else []
            questions += [text(visit["language"], f"ask_{k}") for k in missing]
            update |= {"prompt": " ".join(questions), "next": "details"}
        else:
            update |= finish_details(now, Issue.NO_SLOT)

    if reply.question:
        update |= {"question": reply.question, "after_faq": update["next"], "next": "faq"}
    return update


def settle_slot(state: CallState, ctx: CallContext, talk: Talk, reply: CustomerReply) -> tuple[dict, str | None]:
    """Work out the slot from this reply. Returns state changes and the slot question still to ask."""
    visit, language = state["visit"], state["visit"]["language"]
    booked = visit["booked_slot"]
    slot, issue, tries = state.get("slot"), state.get("slot_issue"), state.get("slot_tries", 0)

    if reply.intent == "not_home":
        slot, issue = None, Issue.NOT_HOME
        talk.say("not_home")
    elif reply.intent == "reschedule" and not reply.slot_options:
        slot, issue = None, issue or Issue.NO_SLOT

    not_home = issue is Issue.NOT_HOME
    wanted = [s for s in reply.slot_options if not (not_home and s == booked)]
    lead = None

    if len(wanted) == 1:
        choice = wanted[0]
        if choice == booked:
            slot, issue = choice, None
        elif ctx.pg.hold_slot(visit["id"], visit["visit_date"], choice):
            slot, issue, booked = choice, None, choice
            talk.say("slot_changed", slot=choice)
        else:
            slot, tries = None, tries + 1
            issue = issue if not_home else Issue.SLOT_FULL
            lead = "slot_full"
    elif len(wanted) > 1:  # vague: ask, never guess
        slot, tries, lead = None, tries + 1, "pick_one"
        issue = issue if not_home else Issue.VAGUE_TIME
    elif state.get("slot") is None and not reply.question:
        tries += 1

    # The customer's own slot is still held, so it is a valid choice unless they will be out.
    free = set(ctx.pg.free_slots(visit["visit_date"])) | (set() if not_home else {booked})
    offered = sorted(free)
    if lead == "pick_one" and free & set(wanted):
        offered = sorted(free & set(wanted))
    update = {"slot": slot, "slot_issue": issue, "slot_tries": tries, "offered": offered,
              "visit": {**visit, "booked_slot": booked}}

    if slot:
        return update, None
    if not offered:
        talk.say("none_free")
        return update, None
    if lead == "slot_full":
        return update, text(language, lead, slot=wanted[0], slots=offered)
    return update, text(language, lead or "ask_slot", slots=offered)


def finish_details(state: CallState, default_issue: Issue) -> dict:
    """End the questions. An open slot blocks the visit; a missing detail only needs a follow-up."""
    if state.get("slot") is None:
        issue = state.get("slot_issue")
        return {"issue": default_issue if issue in (None, Issue.NO_SLOT) else issue, "next": "decide"}
    missing = [k for k in ("problem", "landmark") if not state.get(k)]
    return {"next": "decide", "notes": [f"missing {' and '.join(missing)}"] if missing else []}


def faq_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """RAG: answer from the FAQ and price list, or say we do not know and pass it on."""
    ctx, visit, question = runtime.context, state["visit"], state["question"]
    talk = Talk(ctx.line, visit["language"])
    result = None
    try:
        passages = retriever().invoke(question)
        result = ctx.brain.answer(question, passages, visit["language"])
    except Exception as error:
        log.warning("Question not answered for %s: %s", visit["id"], error)

    known = result and result.answerable and result.answer and result.source in {p.metadata["title"] for p in passages}
    if known:
        talk.say_text(result.answer)
    else:
        talk.say("faq_unknown")
    return {"transcript": talk.transcript, "next": state["after_faq"],
            "notes": [] if known else [f'unanswered question "{question}"']}


# --- 3. Decision agent ----------------------------------------------------------------

SAY_HANDOFF = {Issue.NOT_HOME, Issue.VAGUE_TIME, Issue.NO_SLOT, Issue.MODEL_ERROR}


def decision_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """Apply the rules in policy.py, end the call, and save the result in both databases."""
    ctx, visit, issue = runtime.context, state["visit"], state.get("issue")
    talk = Talk(ctx.line, visit["language"])
    notes = state.get("notes", [])
    decision = decide(issue=issue, cancelled=state.get("cancelled", False), slot=state.get("slot"),
                      original_slot=state.get("original_slot"), from_waiting_list=bool(visit["waiting_list_id"]),
                      notes=notes)
    if decision.action == "confirm":
        talk.say("goodbye", slot=state["slot"])
    elif issue in SAY_HANDOFF:
        talk.say("handoff")

    details = {"appliance": visit["appliance"], "problem": state.get("problem"),
               "landmark": state.get("landmark"), "slot": state.get("slot")}
    # PostgreSQL first: it is the source of truth. MongoDB keeps the evidence.
    ctx.pg.apply_decision(visit, decision.action, decision.reason, details["problem"], details["landmark"])
    ctx.mongo.save_call(visit, state.get("transcript", []) + talk.transcript, state.get("extracted", []), details)
    ctx.mongo.log_decision(visit["id"], decision.action, decision.reason, issue, notes)
    return {"decision": decision, "transcript": talk.transcript}


def human_handoff(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """Open a case for a person, with a priority and whether they may phone the customer."""
    blocked = state["visit"]["do_not_call"] or state.get("issue") is Issue.DO_NOT_CALL
    runtime.context.mongo.send_to_human(state["visit"]["id"], state["decision"].priority,
                                        "do not phone" if blocked else "phone allowed")
    return {}
