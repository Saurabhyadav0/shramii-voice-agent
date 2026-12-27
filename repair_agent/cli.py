"""Command line. Run `uv run repair-agent --help`."""

import argparse
import json
import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.conninfo import make_conninfo

from . import config
from .agents import CallContext
from .brain import BrokenBrain, make_brain
from .graph import CALL_GRAPH, DayContext, build_day_graph, run_call
from .knowledge import retriever
from .line import ConsoleLine, ScriptedLine
from .mongo import Mongo
from .postgres import Postgres

DATA = config.ROOT / "data"
DOCS = config.ROOT / "docs"


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@contextmanager
def databases():
    pg, mongo = Postgres(config.POSTGRES_URL), Mongo(config.MONGO_URL, config.MONGO_DB)
    try:
        yield pg, mongo
    finally:
        pg.close()
        mongo.close()


def reset(pg: Postgres, mongo: Mongo) -> None:
    pg.reset(load("mock_data.json"), config.tomorrow())
    mongo.reset()


@contextmanager
def day_graph():
    """The day graph saves its state in PostgreSQL (schema langgraph), so `review` can resume it later."""
    with psycopg.connect(config.POSTGRES_URL, autocommit=True) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS langgraph")
    with PostgresSaver.from_conn_string(make_conninfo(config.POSTGRES_URL, options="-c search_path=langgraph")) as saver:
        saver.setup()
        yield build_day_graph(saver), saver


def day_config() -> dict:
    return {"configurable": {"thread_id": f"day-{config.tomorrow()}"}, "recursion_limit": 200, "run_name": "repair_day"}


def ready_brain():
    """Make the brain and try one reply, so a bad key fails here and not in the middle of the calls."""
    brain = make_brain(config.LLM_MODEL)
    if config.LLM_MODEL != "offline":
        try:
            brain.understand("ok", asked="Does the time suit you?", appliance="AC", booked_slot="09-11", offered=[])
        except Exception as error:
            raise SystemExit(f"The model {config.LLM_MODEL} is not usable: {error}")
    return brain


def table(rows: list[dict]) -> str:
    if not rows:
        return "(none)"
    cells = [list(rows[0])] + [["" if v is None else str(v) for v in r.values()] for r in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(cells[0]))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in cells]
    return "\n".join([lines[0], "  ".join("-" * w for w in widths), *lines[1:]])


def print_schedule(pg: Postgres) -> None:
    print(f"\nSchedule for {config.tomorrow()} (held = waiting for a person, do not send yet)\n")
    print(table(pg.schedule(config.tomorrow())))


def print_cases(mongo: Mongo) -> None:
    print("\nOpen cases for a person\n")
    print(table([{"visit": c["visit_id"], "priority": c["human"]["priority"], "contact": c["human"]["contact_rule"],
                  "reason": c["reason"]} for c in mongo.open_human_cases()]))


# --- commands -------------------------------------------------------------------------

def cmd_setup(args) -> None:
    with databases() as (pg, mongo):
        reset(pg, mongo)
        print_schedule(pg)


def scripted_day(pg: Postgres, mongo: Mongo, show: bool) -> DayContext:
    script = load("day_script.json")

    def open_line(visit_id: str) -> ScriptedLine:
        if show:
            print(f"\n--- {visit_id} {pg.get_visit(visit_id)['name']}")
        return ScriptedLine(script.get(visit_id, []), show)

    return DayContext(pg, mongo, ready_brain(), open_line)


def cmd_run_day(args) -> None:
    with databases() as (pg, mongo), day_graph() as (graph, saver):
        reset(pg, mongo)
        saver.delete_thread(day_config()["configurable"]["thread_id"])
        graph.invoke({"visit_date": config.tomorrow()}, day_config(), context=scripted_day(pg, mongo, not args.quiet))
        print_schedule(pg)
        print_cases(mongo)
        print("\nThe graph is paused for the person. Continue with: uv run repair-agent review")


def cmd_review(args) -> None:
    with databases() as (pg, mongo), day_graph() as (graph, _):
        paused = graph.get_state(day_config())
        if not paused.interrupts:
            print("Nothing is waiting for review. Start with: uv run repair-agent run-day")
            return
        answers = {}
        print("Per case: c = confirm the held visit, r = release the slot, d = done, Enter = leave open\n")
        for case in paused.interrupts[0].value["cases"]:
            print(f"{case['visit_id']} [{case['priority']}, {case['contact_rule']}] {case['reason']}")
            key = input("  > ").strip().lower()
            if key in ("c", "r", "d"):
                answers[case["visit_id"]] = {"c": "confirm", "r": "release", "d": "done"}[key]
        graph.invoke(Command(resume=answers), day_config(), context=scripted_day(pg, mongo, True))
        print_schedule(pg)
        print_cases(mongo)


def run_case(pg: Postgres, mongo: Mongo, case: dict, brain, show: bool, run_config: dict | None = None) -> dict:
    """Reset the data, run one scripted call, and compare the result with the expected one."""
    reset(pg, mongo)
    result = run_call(case["visit"], CallContext(pg, mongo, brain, ScriptedLine(case["script"], show)), run_config)
    decision = result["decision"]
    actual = {"action": decision.action, "issue": result.get("issue"), "human": decision.needs_human,
              "slot": pg.get_visit(case["visit"])["booked_slot"], "responses": pg.responses(case["visit"])}
    passed = all(actual[key] == value for key, value in case["expect"].items())
    return {"case": case, "result": result, "actual": actual, "passed": passed}


def cmd_cases(args) -> None:
    cases = [c for c in load("test_cases.json") if not args.only or c["case"].startswith(args.only)]
    with databases() as (pg, mongo):
        brain, outcomes = ready_brain(), []
        for case in cases:
            print(f"\n=== Case {case['case']}: {case['behaviour']}")
            outcome = run_case(pg, mongo, case, brain, True, {"run_name": f"case {case['case']}"})
            outcomes.append(outcome)
            print(f"   => {outcome['actual']['action'].upper()}: {outcome['result']['decision'].reason}"
                  f"  [{'PASS' if outcome['passed'] else 'FAIL'}]")
        reset(pg, mongo)
    print(f"\n{sum(o['passed'] for o in outcomes)} of {len(outcomes)} passed (model: {config.LLM_MODEL})")
    if not args.only:
        (DOCS / "test-results.md").write_text(case_report(outcomes), encoding="utf-8")
        print("Saved docs/test-results.md")
    if not all(o["passed"] for o in outcomes):
        raise SystemExit(1)


def case_report(outcomes: list[dict]) -> str:
    lines = ["# Results for the 8 test cases", "",
             f"Written by `uv run repair-agent cases` on {datetime.now():%Y-%m-%d %H:%M}. Model: `{config.LLM_MODEL}`.", ""]
    if config.LLM_MODEL == "offline":
        lines += ["**This run used the offline keyword rules, not a language model.** It proves the routing, the rules "
                  "and the databases. Set `LLM_MODEL` and run it again to test real language understanding.", ""]
    lines += ["| Case | Customer behaviour | Decision | Sent to human | Saved key responses | Check |", "|---|---|---|---|---|---|"]
    for o in outcomes:
        a = o["actual"]
        lines.append(f"| {o['case']['case']} | {o['case']['behaviour']} | **{a['action']}**: {o['result']['decision'].reason} "
                     f"| {'yes' if a['human'] else 'no'} | {', '.join(a['responses'])} | {'pass' if o['passed'] else 'FAIL'} |")
    for o in outcomes:
        lines += ["", f"## Case {o['case']['case']}: {o['case']['behaviour']}", ""]
        for t in o["result"]["transcript"]:
            lines.append(f"- **{t['speaker'].title()}:** {t['text'] if t['text'] is not None else '(silence)'}")
    return "\n".join(lines) + "\n"


def cmd_call(args) -> None:
    with databases() as (pg, mongo):
        reset(pg, mongo)
        result = run_call(args.visit, CallContext(pg, mongo, ready_brain(), ConsoleLine(args.speak)))
        print(f"\n=> {result['decision'].action.upper()}: {result['decision'].reason}")


def cmd_schedule(args) -> None:
    with databases() as (pg, _):
        print_schedule(pg)


def cmd_human_cases(args) -> None:
    with databases() as (_, mongo):
        print_cases(mongo)


def cmd_show_call(args) -> None:
    with databases() as (_, mongo):
        doc = mongo.calls.find_one({"visit_id": args.visit}, sort=[("saved_at", -1)])
        print(json.dumps(doc, indent=2, ensure_ascii=False, default=str) if doc else "No saved call for this visit.")


def cmd_ask(args) -> None:
    passages = retriever().invoke(args.question)
    print("Retrieved:", ", ".join(p.metadata["title"] for p in passages))
    print(make_brain(config.LLM_MODEL).answer(args.question, passages, args.language).model_dump_json(indent=2))


def cmd_graph(args) -> None:
    print("%% one call\n" + CALL_GRAPH.get_graph().draw_mermaid())
    print("%% whole day\n" + build_day_graph().get_graph().draw_mermaid())


def share_when_saved(client, run_id: uuid.UUID) -> str:
    """LangSmith needs a few seconds to save a new run. Until then, sharing it returns 404."""
    from langsmith.utils import LangSmithNotFoundError

    for _ in range(20):
        try:
            return client.share_run(run_id)
        except LangSmithNotFoundError:
            time.sleep(3)
    raise SystemExit(f"LangSmith has not saved run {run_id}. Check the key and LANGSMITH_ENDPOINT.")


def cmd_traces(args) -> None:
    """Run one good call and one with a simulated model outage, both traced in LangSmith."""
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from langsmith import Client
    from langsmith.utils import tracing_is_enabled

    if not tracing_is_enabled():
        raise SystemExit("Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env first.")
    cases = {c["case"]: c for c in load("test_cases.json")}
    runs = [("successful", cases["7"], ready_brain()), ("failed", cases["5"], BrokenBrain())]
    ids = {}
    with databases() as (pg, mongo):
        for label, case, brain in runs:
            ids[label] = uuid.uuid4()
            outcome = run_case(pg, mongo, case, brain, True,
                               {"run_id": ids[label], "run_name": f"{label} call", "tags": [label]})
            print(f"   => {outcome['result']['decision'].reason}\n")
        reset(pg, mongo)
    wait_for_all_tracers()
    client = Client()
    for label, run_id in ids.items():
        if args.share:
            print(f"{label}: {share_when_saved(client, run_id)}")
        else:
            print(f"{label}: run id {run_id} (private; add --share for a public link)")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="   [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(prog="repair-agent", description="Repair visit voice agent")
    sub = parser.add_subparsers(required=True, metavar="command")

    def add(name: str, func, text: str):
        command = sub.add_parser(name, help=text)
        command.set_defaults(func=func)
        return command

    add("setup", cmd_setup, "create tables and load mock data")
    add("run-day", cmd_run_day, "call all 10 customers, fill freed slots, then pause for a person")\
        .add_argument("--quiet", action="store_true", help="hide the conversations")
    add("review", cmd_review, "answer the open human cases and resume the paused day")
    add("cases", cmd_cases, "run the 8 test cases and save docs/test-results.md")\
        .add_argument("only", nargs="?", help="one case, e.g. 6 or 4a")
    call = add("call", cmd_call, "play the customer yourself")
    call.add_argument("visit", nargs="?", default="V01", help="V01 to V10")
    call.add_argument("--speak", action="store_true", help="read the agent's lines aloud (macOS)")
    add("schedule", cmd_schedule, "tomorrow's schedule by technician (SQL)")
    add("human-cases", cmd_human_cases, "cases sent to a person (MongoDB)")
    add("show-call", cmd_show_call, "one saved call document (MongoDB)").add_argument("visit")
    ask = add("ask", cmd_ask, "test the FAQ and price list search")
    ask.add_argument("question")
    ask.add_argument("--language", choices=["en", "hi"], default="en")
    add("graph", cmd_graph, "print the graphs as Mermaid")
    add("traces", cmd_traces, "record a successful and a failed LangSmith trace")\
        .add_argument("--share", action="store_true", help="make both traces public and print the links")
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
