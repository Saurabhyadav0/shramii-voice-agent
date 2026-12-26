"""Tests use their own PostgreSQL schema and MongoDB database, so they never touch demo data."""

import json
import os

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

os.environ["LLM_MODEL"] = "offline"
os.environ["LANGSMITH_TRACING"] = "false"

from repair_agent import config
from repair_agent.brain import OfflineBrain
from repair_agent.mongo import Mongo
from repair_agent.postgres import Postgres

TEST_URL = make_conninfo(config.POSTGRES_URL, options="-c search_path=agent_test")


def load(name):
    return json.loads((config.ROOT / "data" / name).read_text(encoding="utf-8"))


@pytest.fixture
def day():
    return config.tomorrow()


@pytest.fixture
def pg(day):
    with psycopg.connect(config.POSTGRES_URL, autocommit=True) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS agent_test")
    db = Postgres(TEST_URL)
    db.reset(load("mock_data.json"), day)
    yield db
    db.close()


@pytest.fixture
def mongo():
    db = Mongo(config.MONGO_URL, "repair_agent_test")
    db.reset()
    yield db
    db.client.drop_database("repair_agent_test")
    db.close()


@pytest.fixture
def brain():
    return OfflineBrain()
