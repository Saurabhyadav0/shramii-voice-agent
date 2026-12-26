"""Keyword rules used when LLM_MODEL=offline. A test stand-in, not a language model."""

import re

from .models import SLOTS, CustomerReply, FaqAnswer

INTENTS = [
    ("not_home", r"not be (at )?home|won'?t be (at )?home|ghar (par|pe) nahi|घर (पर|पे) नहीं"),
    ("reschedule", r"reschedul|another (day|time)|change the time"),
    ("cancel", r"\bcancel|रद्द|कैंसिल"),
    ("confirm", r"^(yes|yeah|ok|okay|haan|हाँ|हां|ठीक)\b"),
]
PROBLEMS = [
    (r"not drain", "not draining water"), (r"leak", "leaking water"), (r"nois", "making noise"),
    (r"not cool|ठंडा नहीं|thanda nahi", "not cooling"), (r"not heat|garam nahi|गर्म नहीं", "not heating"),
    (r"burning|जलने", "burning smell"),
]
LANDMARKS = [
    r"\b(?:near|opposite|behind|next to)\s+([A-Z][\w ]+)", r"ghar\s+([\w ]+?)\s+ke paas",
    r"(?:घर|,)\s*(?:घर\s+)?([^,।]+?)\s+के पास",
]
SLOT_WORDS = [
    (r"\b9\b.*\b11\b", ["09-11"]), (r"\b11\b.*\b1\b", ["11-13"]), (r"\b2\b.*\b4\b", ["14-16"]),
    (r"\b4\b.*\b6\b", ["16-18"]), (r"after lunch|afternoon|lunch ke baad|दोपहर के बाद", ["14-16", "16-18"]),
    (r"\bmorning|subah|सुबह", ["09-11", "11-13"]),
]
OTHER_DAY = r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|next week|day after)\b"


def _first(pairs, text, default=None):
    return next((value for value, pattern in pairs if re.search(pattern, text, re.IGNORECASE)), default)


def understand_by_rules(data: dict) -> CustomerReply:
    text = data["text"]
    slots = _first([(v, p) for p, v in SLOT_WORDS], text, [])
    if not slots and data["booked_slot"] and re.search(r"time is fine|same time", text, re.IGNORECASE):
        slots = [data["booked_slot"]]
    intent = _first(INTENTS, text)
    if not slots and intent == "confirm" and len(data["offered"]) == 1:
        slots = data["offered"]
    landmark = next((m.group(1).strip() for p in LANDMARKS if (m := re.search(p, text))), None)
    problem = _first([(v, p) for p, v in PROBLEMS], text)
    question = re.search(r"[^.?!।]*\?", text)
    day = re.search(OTHER_DAY, text, re.IGNORECASE)
    has_details = any([slots, landmark, problem, question, day])
    hindi = re.search(r"[\u0900-\u097F]", text)
    hinglish = re.search(r"\b(nahi|ghar|paas|haan|hai)\b", text, re.IGNORECASE)
    return CustomerReply(
        language="hi" if hindi else "hinglish" if hinglish else "en",
        intent=intent or ("give_details" if has_details else "unclear"),
        problem=problem, landmark=landmark, slot_options=[s for s in SLOTS if s in slots],
        other_day=day.group(0) if day else None, question=question.group(0).strip() if question else None,
        urgent=False)


def answer_by_rules(data: dict) -> FaqAnswer:
    question, best = data["question"].lower(), data["passages"][0]
    title_words = {w for w in best.metadata["title"].lower().split() if len(w) > 2}
    if title_words & set(re.findall(r"\w+", question)) and "repair cost" not in question:
        return FaqAnswer(answerable=True, answer=best.page_content.split(": ", 1)[1], source=best.metadata["title"])
    return FaqAnswer(answerable=False, answer=None, source=None)
