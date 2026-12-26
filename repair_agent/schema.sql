-- PostgreSQL: facts that must stay correct and linked to each other.
DROP TABLE IF EXISTS schedule, call_responses, visits, waiting_list, customers,
                     technician_slots, time_slots, technicians CASCADE;

CREATE TABLE technicians (
    id    TEXT PRIMARY KEY,
    name  TEXT NOT NULL
);

CREATE TABLE time_slots (
    id         TEXT PRIMARY KEY,          -- '09-11'
    starts_at  TIME NOT NULL,
    ends_at    TIME NOT NULL
);

-- Which slots each technician works. The schedule can only use these pairs.
CREATE TABLE technician_slots (
    technician_id TEXT REFERENCES technicians(id),
    slot_id       TEXT REFERENCES time_slots(id),
    PRIMARY KEY (technician_id, slot_id)
);

CREATE TABLE customers (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    phone        TEXT NOT NULL UNIQUE,
    language     TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    do_not_call  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE waiting_list (
    id              TEXT PRIMARY KEY,
    customer_id     TEXT NOT NULL REFERENCES customers(id),
    appliance       TEXT NOT NULL,
    accepted_slots  TEXT[] NOT NULL,
    joined_at       TIMESTAMPTZ NOT NULL,
    status          TEXT NOT NULL DEFAULT 'waiting'
                    CHECK (status IN ('waiting', 'offered', 'booked', 'missed', 'closed'))
);

CREATE TABLE visits (
    id               TEXT PRIMARY KEY,
    customer_id      TEXT NOT NULL REFERENCES customers(id),
    waiting_list_id  TEXT REFERENCES waiting_list(id),   -- set when it came from the waiting list
    visit_date       DATE NOT NULL,
    appliance        TEXT NOT NULL,
    problem          TEXT,
    landmark         TEXT,
    status           TEXT NOT NULL DEFAULT 'booked'
                     CHECK (status IN ('booked', 'confirmed', 'cancelled', 'released', 'needs_human')),
    status_reason    TEXT
);

-- Every key press, spoken menu reply, silence and unanswered call.
CREATE TABLE call_responses (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_id    TEXT NOT NULL REFERENCES visits(id),
    raw_input   TEXT,                     -- NULL when nobody answered or nothing was pressed
    meaning     TEXT NOT NULL CHECK (meaning IN
                ('confirm', 'cancel', 'reschedule', 'wrong_key', 'no_input', 'no_answer',
                 'do_not_call', 'urgent')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row = one technician's time. A row exists only while a visit holds that time.
CREATE TABLE schedule (
    visit_id       TEXT PRIMARY KEY REFERENCES visits(id),       -- a visit holds one slot at most
    visit_date     DATE NOT NULL,
    technician_id  TEXT NOT NULL,
    slot_id        TEXT NOT NULL,
    state          TEXT NOT NULL DEFAULT 'held' CHECK (state IN ('held', 'confirmed')),
    FOREIGN KEY (technician_id, slot_id) REFERENCES technician_slots (technician_id, slot_id),
    CONSTRAINT one_visit_per_technician_slot UNIQUE (visit_date, technician_id, slot_id)
);
