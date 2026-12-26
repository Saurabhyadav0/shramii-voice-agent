"""Keyword checks that run beside the model, so a model mistake cannot miss them.

They may raise a false alarm (a human then looks at the case). That is the safer error.
"""

import re

HAZARD = re.compile(
    r"burning|burnt|smoke|\bfire\b|\bspark(s|ing|ed)?\b|electric(al)? shock|gas leak|gas smell"
    r"|jal(ne|i|a)\b.*(smell|badbu|boo)|dhua+n?|\bcurrent (lag|maar|aa)"
    r"|जलने|जल रह|धुआ|धुँआ|आग |चिंगारी|करंट|गैस लीक", re.IGNORECASE)

DO_NOT_CALL = re.compile(
    r"(do not|don'?t|never|stop) (ever )?call(ing)?( me)?( again| any ?more| ever)?(,? please)?\s*[.!]*$"
    r"|(call|phone) mat (kar|kij)|(कॉल|फोन|फ़ोन) (मत|ना|न) (कर|कीजि)", re.IGNORECASE)


def is_hazard(text: str) -> bool:
    return bool(HAZARD.search(text))


def is_do_not_call(text: str) -> bool:
    return bool(DO_NOT_CALL.search(text.strip()))
