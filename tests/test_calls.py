import pytest
from conftest import load

from repair_agent.agents import CallContext
from repair_agent.brain import BrokenBrain
from repair_agent.graph import run_call
from repair_agent.line import ScriptedLine


@pytest.mark.parametrize("case", load("test_cases.json"), ids=lambda c: c["case"])
def test_assignment_case(case, pg, mongo, brain):
    result = run_call(case["visit"], CallContext(pg, mongo, brain, ScriptedLine(case["script"])))
    expect, decision = case["expect"], result["decision"]
    assert (decision.action, result.get("issue"), decision.needs_human) == (
        expect["action"], expect["issue"], expect["human"])
    assert pg.responses(case["visit"]) == expect["responses"]
    if "slot" in expect:
        assert pg.get_visit(case["visit"])["booked_slot"] == expect["slot"]
    assert len(mongo.open_human_cases()) == int(expect["human"])


def call(pg, mongo, brain, visit, *attempts):
    return run_call(visit, CallContext(pg, mongo, brain, ScriptedLine(list(attempts))))


def test_model_outage_goes_to_a_human(pg, mongo):
    result = call(pg, mongo, BrokenBrain(), "V01", ["1", "It is not draining"])
    assert (result["issue"], result["decision"].action) == ("model_error", "hold")


def test_safety_and_do_not_call_work_during_a_model_outage(pg, mongo):
    assert call(pg, mongo, BrokenBrain(), "V01", ["1", "मशीन से धुआँ निकल रहा है"])["issue"] == "urgent"
    assert call(pg, mongo, BrokenBrain(), "V02", ["Do not call me again, please."])["issue"] == "do_not_call"


def test_blocked_number_is_never_dialled(pg, mongo, brain):
    pg.block_calls("C-V01")

    class NoDial(ScriptedLine):
        def dial(self):
            raise AssertionError("dialled a blocked number")

    result = run_call("V01", CallContext(pg, mongo, brain, NoDial([])))
    assert result["issue"] == "do_not_call"
    assert mongo.open_human_cases()[0]["human"]["contact_rule"] == "do not phone"


def test_other_day_frees_the_slot_and_asks_a_human(pg, mongo, brain):
    result = call(pg, mongo, brain, "V01", ["3", "Come on Monday"])
    assert (result["issue"], result["decision"].action) == ("other_day", "release")
    assert "09-11" in pg.free_slots(pg.get_visit("V01")["visit_date"])


def test_silence_after_confirm_keeps_the_visit(pg, mongo, brain):
    result = call(pg, mongo, brain, "V01", ["1"])
    assert result["decision"].action == "confirm"
    assert "missing problem and landmark" in result["decision"].reason


def test_silence_after_reschedule_goes_to_a_human(pg, mongo, brain):
    result = call(pg, mongo, brain, "V01", ["3"])
    assert (result["issue"], result["decision"].action) == ("hung_up", "hold")
