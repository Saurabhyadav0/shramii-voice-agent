# Repair visit voice agent

Calls each customer who has a repair visit tomorrow, confirms it, collects the details, and builds the technician schedule. Calls are simulated in the terminal with mock data.

- [Flow diagram](docs/flow.md)
- [Integration design](docs/integration-design.md) ([one-page PDF](docs/integration-design.pdf))
- [Results for the 8 test cases](docs/test-results.md)
- [Fine-tuning samples](data/finetune_samples.jsonl)

## Setup

Needs [uv](https://docs.astral.sh/uv/) and Docker.

```bash
uv sync
cp .env.example .env          # runs offline as is
docker compose up -d
uv run repair-agent setup     # create tables, load mock data
uv run repair-agent run-day   # call everyone
```

The first FAQ question downloads a 220 MB search model.

By default `LLM_MODEL=offline`, which uses keyword rules and needs no key. It only understands phrases like the ones in the mock scripts. For a real model set `LLM_MODEL=openai:<model>` and `OPENAI_API_KEY`. Other OpenAI-compatible services work through `OPENAI_BASE_URL` if the model supports JSON schema output.

The saved test results used Gemini's free tier:

```bash
LLM_MODEL=openai:gemini-3.5-flash-lite
OPENAI_API_KEY=<Gemini API key>
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MAX_PER_MINUTE=12   # the free tier refuses more than 15 a minute
```

## Commands

| Command | What it does |
|---|---|
| `run-day` | Calls all 10 customers, offers freed slots to the waiting list, then pauses for a person |
| `review` | Answer the open human cases; the paused graph resumes |
| `cases` | Runs the 8 test cases and writes `docs/test-results.md` |
| `call V01 --speak` | You play the customer. `--speak` reads the agent aloud on macOS |
| `schedule` | Tomorrow's schedule by technician |
| `human-cases` | Cases sent to a person |
| `show-call V02` | One saved call document |
| `ask "question"` | Tries the FAQ search |
| `traces --share` | Records one good and one failed LangSmith trace and prints public links |

Put `uv run repair-agent` before each. `setup`, `run-day`, `cases`, `call` and `traces` reload the mock data first.

Tests: `uv run pytest` (needs both databases; uses its own schema and database).

## How it works

| Part | File | Job |
|---|---|---|
| Calling agent | `agents.py` | Dials, plays the menu, saves every response. Two calls, three menu tries |
| Detail agent | `agents.py` | Asks for problem, landmark and slot. The model turns the reply into JSON (`models.py`) |
| FAQ agent | `agents.py`, `knowledge.py` | RAG over `knowledge/*.md`. If the passages do not hold the answer, says so and tells a person |
| Decision agent | `policy.py` | Fixed rules: confirm, hold, release or cancel, each with a one-line reason |
| Graphs | `graph.py` | Call graph, and a day graph with the waiting list and human review |

The model only turns speech into JSON and answers from the FAQ. Fixed rules in `policy.py` pick the outcome, so the same call always ends the same way. If the model fails, the call goes to a person.

Burning smell, smoke, shock and "do not call me" are also checked by keyword (`guards.py`), so they still work when the model is down.

"After lunch, maybe" fits two slots. The agent asks once more, then hands over instead of guessing.

Waiting list customers are phoned before they get a freed slot. If one does not take it, the next is asked.

## Databases

**PostgreSQL**: customers, visits, technicians, waiting list, call responses, schedule. These have a fixed shape, refer to each other, and need transactions and constraints. Schema: [`schema.sql`](repair_agent/schema.sql). Query: [`schedule_query.sql`](repair_agent/schedule_query.sql).

**MongoDB**: transcripts, extracted JSON and decision logs. Each is one self-contained document whose length and fields vary by call, is written once, and is read as a whole. New fields need no migration.

Cases sent to a human (`human-cases` runs this):

```js
db.decisions.find({ sent_to_human: true, "human.status": "open" })
```

A saved document, shortened:

```json
{
  "visit_id": "V02",
  "customer": "Suresh Gupta",
  "transcript": [
    {
      "speaker": "customer",
      "text": "फ्रिज ठंडा नहीं कर रहा है, घर शिव मंदिर के पास है"
    }
  ],
  "extracted": [
    {
      "language": "hi",
      "intent": "give_details",
      "problem": "not cooling",
      "landmark": "शिव मंदिर",
      "slot_options": [],
      "other_day": null,
      "question": null,
      "urgent": false
    }
  ],
  "details": {
    "appliance": "refrigerator",
    "problem": "not cooling",
    "landmark": "शिव मंदिर",
    "slot": "09-11"
  },
  "saved_at": "2026-12-26 16:30:34.307000"
}
```

**No double booking.** `schedule` has `UNIQUE (visit_date, technician_id, slot_id)`, so PostgreSQL refuses a second visit in the same technician slot, even from two calls at once. `hold_slot` then tries the next free technician. A foreign key also blocks slots a technician does not work. A test has 8 callers race for the last slot; one gets it and the others keep their own.

## LangSmith

Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env` (and `LANGSMITH_ENDPOINT` if the account is outside the default US region), then run `uv run repair-agent traces --share`.

- [Successful trace](https://aws.smith.langchain.com/public/bb62808f-9241-4ef0-b3c6-a23782a5ffc9/r)
- [Failed trace](https://aws.smith.langchain.com/public/c0ab8ae5-8988-40d3-92d3-e3335c10248e/r)

The failed trace simulates a model outage. The `understand_reply` step shows the error, and the run then goes to `human_handoff`.

## Limits and assumptions

- Calls are simulated text. Real telephony would replace the three methods in `line.py`.
- Every technician can repair every appliance. Only tomorrow can be booked; other days go to a person.
- Keyword checks can raise a false alarm. A person then looks at the case, which is the safer mistake.
