# Integration with an existing booking platform

The booking platform stays the owner of bookings. The voice agent is a separate service that reads visits, makes calls and reports results.

```mermaid
flowchart LR
    B[Booking platform] -- "1 webhook: visit.created / changed / cancelled" --> G[Agent API]
    G --> PG[(PostgreSQL<br/>visits, schedule, outbox)]
    PG -- "2 due calls" --> K[Call queue] --> A[LangGraph worker]
    A -- "3 start call" --> T[Twilio / Exotel]
    T -- "4 webhooks: key press, speech, call status" --> G
    A --> M[(MongoDB<br/>transcripts, decisions)]
    A --> PG
    PG -- "5 outbox: visit updated" --> B
    A -- "6 case opened" --> H[Support desk]
    H -- "7 decision, resumes graph" --> G
```

| APIs | Purpose |
|---|---|
| `GET /visits?date=` (platform) | Nightly full sync, which repairs any missed webhook |
| `PATCH /visits/{id}` (platform) | Send back status, slot and reason. Includes the visit version, so an old update is refused |
| `POST /calls/{visit_id}` (agent) | Start or repeat one call |
| `GET /schedule?date=` (agent) | Schedule by technician |
| `POST /cases/{id}/decision` (agent) | A person confirms or releases; the paused graph resumes |

| Webhooks into the agent | Used for |
|---|---|
| `visit.created`, `visit.changed`, `visit.cancelled` | Keep our copy of visits current; stop a call that is no longer needed |
| `call.input`, `call.status` (telephony) | Key press or speech text; answered, busy, no answer, failed |

**Tables.** PostgreSQL as built: `customers`, `visits`, `technicians`, `time_slots`, `technician_slots`, `waiting_list`, `call_responses`, `schedule`. To add: `external_id` and `version` on `visits`, `webhook_events` (event id, unique) and `outbox` (updates still to send). MongoDB: `calls`, `decisions`.

| Failure | Handling |
|---|---|
| Same webhook arrives twice | Event id is unique in `webhook_events`, so the second one is ignored. Every webhook signature is checked |
| Platform is down when we report | The update is saved in `outbox` in the same transaction as the decision, then retried with growing delays |
| Two bookings want one technician slot | `UNIQUE (visit_date, technician_id, slot_id)` lets one in; the other gets the next free technician or another offer |
| Telephony fails or call drops | Retry once, then a human case. The graph state is saved, so a restart does not repeat finished calls |
| Model is slow or down | 30 second limit and 2 retries, then a human case. Hazard and "do not call" checks are keywords and still work |
| MongoDB is down | PostgreSQL is written first, so the booking is safe; the transcript is retried from the outbox |
| Customer said "do not call" | Flag on the customer is checked before every dial, including waiting list offers |
