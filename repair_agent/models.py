"""Data shapes shared by the agents. CustomerReply is the JSON we extract from free text."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

SlotId = Literal["09-11", "11-13", "14-16", "16-18"]
SLOTS: tuple[str, ...] = ("09-11", "11-13", "14-16", "16-18")


class CustomerReply(BaseModel):
    """One customer utterance as structured data. Unknown values are null, never guessed."""

    language: Literal["en", "hi", "hinglish"]
    intent: Literal["confirm", "cancel", "reschedule", "not_home", "do_not_call", "give_details", "unclear"] = Field(
        description="What the customer wants. not_home = will not be there at the booked time. "
        "do_not_call = wants no more calls at all. give_details = only answers or asks something."
    )
    problem: str | None = Field(description="Appliance fault, in short English. Null if not said.")
    landmark: str | None = Field(description="Address landmark, in English letters. Null if not said.")
    slot_options: list[SlotId] = Field(
        description="Every slot that fits the time the customer said. Exactly one only if they were specific. "
        "Empty if no time was said."
    )
    other_day: str | None = Field(description="The day, if they want a day other than tomorrow. Else null.")
    question: str | None = Field(description="A question the customer asks us, in English. Else null.")
    urgent: bool = Field(description="True for burning smell, smoke, sparks, fire, electric shock or gas leak.")


class FaqAnswer(BaseModel):
    answerable: bool = Field(description="True only if the passages state the answer.")
    answer: str | None = Field(description="Short answer in the customer's language. Null if not answerable.")
    source: str | None = Field(description="Title of the passage used. Null if not answerable.")


class Issue(StrEnum):
    """Why a call ended without a clean result. Drives the decision agent."""

    NO_ANSWER = "no_answer"
    WRONG_KEY = "wrong_key"
    NOT_HOME = "not_home"
    VAGUE_TIME = "vague_time"
    SLOT_FULL = "slot_full"
    NO_SLOT = "no_slot"
    OTHER_DAY = "other_day"
    URGENT = "urgent"
    DO_NOT_CALL = "do_not_call"
    HUNG_UP = "hung_up"
    MODEL_ERROR = "model_error"


class Decision(BaseModel):
    """confirm = send technician; hold = keep slot, human decides; release = free slot; cancel = free and close."""

    action: Literal["confirm", "hold", "release", "cancel"]
    reason: str
    needs_human: bool = False
    priority: Literal["urgent", "normal", "low"] | None = None
