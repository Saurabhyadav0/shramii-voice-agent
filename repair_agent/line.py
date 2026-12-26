"""The phone line. Agents only use dial / say / listen, so Twilio or Exotel can replace the simulation."""

import subprocess
import sys
from typing import Protocol

VOICES = {"hi": "Lekha", "en": "Rishi"}  # built into macOS


class PhoneLine(Protocol):
    def dial(self) -> bool: ...
    def say(self, text: str, language: str) -> None: ...
    def listen(self) -> str | None: ...


class ScriptedLine:
    """Plays a mock customer: one list of replies per attempt, or None for no answer."""

    def __init__(self, attempts: list[list[str] | None], show: bool = False):
        self.attempts = iter(attempts)
        self.replies = iter(())
        self.show = show

    def dial(self) -> bool:
        replies = next(self.attempts, None)
        self.replies = iter(replies or ())
        if self.show and replies is None:
            print("   (rings, no answer)")
        return replies is not None

    def say(self, text: str, language: str) -> None:
        if self.show:
            print(f"   Agent:    {text}")

    def listen(self) -> str | None:
        reply = next(self.replies, None)
        if self.show:
            print(f"   Customer: {reply if reply is not None else '(silence)'}")
        return reply


class ConsoleLine:
    """You play the customer in the terminal. Empty input = silence, 'x' at pickup = no answer."""

    def __init__(self, speak: bool = False):
        self.speak = speak and sys.platform == "darwin"

    def dial(self) -> bool:
        return input("   Phone rings. Enter = pick up, x = do not answer: ").strip().lower() != "x"

    def say(self, text: str, language: str) -> None:
        print(f"   Agent: {text}")
        if self.speak:
            subprocess.run(["say", "-v", VOICES[language], text], check=False)

    def listen(self) -> str | None:
        return input("   You:   ").strip() or None
