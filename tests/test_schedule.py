import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from conftest import TEST_URL, load
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from repair_agent.config import ROOT
from repair_agent.graph import DayContext, build_day_graph
from repair_agent.line import ScriptedLine
from repair_agent.models import CustomerReply
from repair_agent.postgres import Postgres


def insert(pg, visit, day, technician, slot):
    pg.conn.execute("INSERT INTO schedule (visit_id, visit_date, technician_id, slot_id) VALUES (%s, %s, %s, %s)",
                    (visit, day, technician, slot))


def test_database_rejects_double_booking_and_off_shift(pg, day):
    pg.conn.execute("DELETE FROM schedule WHERE visit_id = 'V02'")
    with pytest.raises(UniqueViolation):
        insert(pg, "V02", day, "T1", "09-11")   # V01 is there
    with pytest.raises(ForeignKeyViolation):
        insert(pg, "V02", day, "T1", "14-16")   # Imran does not work then


def test_eight_callers_race_for_the_last_slot(pg, day):
    """Only one 16-18 place is free. Eight visits from other slots ask for it at the same moment."""
    visits = [f"V0{n}" for n in range(1, 9)]
    barrier = Barrier(len(visits))

    def grab(visit):
        db = Postgres(TEST_URL)
        barrier.wait()
        try:
            return db.hold_slot(visit, day, "16-18")
        finally:
            db.close()

    with ThreadPoolExecutor(len(visits)) as pool:
        winners = [r for r in pool.map(grab, visits) if r]
    assert winners == ["T3"]
    assert len(pg.schedule(day)) == 10   # the losers kept their own slots


def test_whole_day_then_human_review(pg, mongo, brain, day):
    script = load("day_script.json")
    graph = build_day_graph(InMemorySaver())
    context = DayContext(pg, mongo, brain, lambda visit: ScriptedLine(script[visit]))
    run = {"configurable": {"thread_id": "t"}, "recursion_limit": 200}

    state = graph.invoke({"visit_date": day}, run, context=context)
    assert state["called"] == [f"V{n:02}" for n in range(1, 11)] + ["W1", "W2", "W4", "W3"]
    rows = pg.schedule(day)
    assert max(Counter((r["technician"], r["slot"]) for r in rows).values()) == 1
    held = {r["visit"] for r in rows if r["state"] == "held"}
    assert held == {"V06", "V08", "V10"}
    paused = graph.get_state(run).interrupts[0].value["cases"]
    assert {c["visit_id"] for c in paused} == {"V06", "V07", "V08", "V09", "V10"}

    graph.invoke(Command(resume={"V06": "release", "V08": "confirm"}), run, context=context)
    rows = {r["visit"]: r["state"] for r in pg.schedule(day)}
    assert "V06" not in rows and rows["V08"] == "confirmed"
    assert {c["visit_id"] for c in mongo.open_human_cases()} == {"V07", "V09", "V10"}


def test_finetune_samples_match_the_schema():
    lines = (ROOT / "data" / "finetune_samples.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 10
    for line in lines:
        assistant = json.loads(line)["messages"][-1]
        CustomerReply.model_validate(json.loads(assistant["content"]), strict=True)
