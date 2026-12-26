"""Settings, read once from the environment or .env."""

import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://repair:repair@localhost:5433/repair")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27018")
MONGO_DB = os.getenv("MONGO_DB", "repair_agent")
LLM_MODEL = os.getenv("LLM_MODEL", "offline")
LLM_MAX_PER_MINUTE = int(os.getenv("LLM_MAX_PER_MINUTE") or 0)   # 0 = no limit

MAX_CALL_ATTEMPTS = 2   # dial again once if nobody answers
MAX_MENU_TRIES = 3      # wrong key or silence at the menu
MAX_DETAIL_TURNS = 5    # questions in the detail conversation
MAX_SLOT_TRIES = 2      # vague or full slot replies before a human takes over


def tomorrow() -> date:
    return date.today() + timedelta(days=1)
