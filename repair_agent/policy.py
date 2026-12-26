"""The decision rules. Plain code, no model: the same call always gives the same decision."""

from .models import Decision, Issue

# issue: (action, priority for the human, one-line reason)
RULES = {
    Issue.URGENT: ("hold", "urgent", "Possible safety hazard reported, so a person must call before any visit."),
    Issue.DO_NOT_CALL: ("hold", "normal", "Customer asked for no more calls, so a person settles the visit without phoning."),
    Issue.NO_ANSWER: ("hold", "normal", "No answer after 2 calls, so the slot is held and no technician is sent yet."),
    Issue.WRONG_KEY: ("hold", "normal", "No valid choice after 3 tries, so the customer's wish is unknown."),
    Issue.VAGUE_TIME: ("hold", "normal", "Customer gave only a vague time twice, so we did not guess a slot."),
    Issue.SLOT_FULL: ("hold", "normal", "The slot the customer wants is full and no other slot was agreed."),
    Issue.NO_SLOT: ("hold", "normal", "Customer wants a change but did not name a slot."),
    Issue.HUNG_UP: ("hold", "normal", "Call ended before a new slot was agreed."),
    Issue.MODEL_ERROR: ("hold", "normal", "The reply could not be processed, so a person must follow up."),
    Issue.NOT_HOME: ("release", "normal", "Customer will not be home at the booked time, so the slot is freed for others."),
    Issue.OTHER_DAY: ("release", "normal", "Customer wants another day, so tomorrow's slot is freed and a person rebooks."),
}

# A waiting list customer had no booking to protect, so their slot goes to the next person.
FREE_IF_WAITING_LIST = {Issue.NO_ANSWER, Issue.WRONG_KEY, Issue.NOT_HOME, Issue.HUNG_UP}


def decide(*, issue: Issue | None, cancelled: bool, slot: str | None, original_slot: str | None,
           from_waiting_list: bool, notes: list[str]) -> Decision:
    # Safety and "do not call" win over everything else the customer said.
    if issue in (Issue.URGENT, Issue.DO_NOT_CALL):
        action, priority, reason = RULES[issue]
        return Decision(action=action, reason=reason, needs_human=True, priority=priority)

    if cancelled:
        return Decision(action="cancel", reason="Customer cancelled, so the slot is freed.")

    if issue:
        if from_waiting_list and issue in FREE_IF_WAITING_LIST:
            return Decision(action="release", reason=f"Waiting list offer not taken ({issue}), so the slot goes to the next person.")
        action, priority, reason = RULES[issue]
        return Decision(action=action, reason=reason, needs_human=True, priority=priority)

    reason = f"Customer confirmed {slot}." if slot == original_slot else f"Customer moved from {original_slot} to {slot}, which was free."
    if notes:
        return Decision(action="confirm", reason=f"{reason} A person must follow up: {'; '.join(notes)}.",
                        needs_human=True, priority="low")
    return Decision(action="confirm", reason=reason)
