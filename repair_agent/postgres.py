"""PostgreSQL access. All slot changes go through hold_slot / release_slot."""

from datetime import date
from pathlib import Path

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row

HERE = Path(__file__).parent

VISIT_SQL = """
SELECT v.id, v.visit_date, v.appliance, v.waiting_list_id, v.status,
       c.id AS customer_id, c.name, c.phone, c.language, c.do_not_call,
       s.slot_id AS booked_slot
FROM visits v JOIN customers c ON c.id = v.customer_id
LEFT JOIN schedule s ON s.visit_id = v.id
WHERE v.id = %s
"""

# Technicians who work this slot and are not booked in it.
FREE_TECHNICIANS_SQL = """
SELECT ts.technician_id FROM technician_slots ts
WHERE ts.slot_id = %(slot)s AND NOT EXISTS (
    SELECT 1 FROM schedule s
    WHERE s.visit_date = %(day)s AND s.slot_id = ts.slot_id AND s.technician_id = ts.technician_id)
ORDER BY ts.technician_id
"""


class Postgres:
    def __init__(self, url: str):
        self.url = url
        self.conn = psycopg.connect(url, autocommit=True, row_factory=dict_row)

    def close(self) -> None:
        self.conn.close()

    def _all(self, sql: str, params=None) -> list[dict]:
        return self.conn.execute(sql, params).fetchall()

    def reset(self, data: dict, visit_date: date) -> None:
        """Recreate the tables and load the mock data."""
        with self.conn.transaction():
            run = self.conn.execute
            run((HERE / "schema.sql").read_text(encoding="utf-8"))
            for slot in data["time_slots"]:
                run("INSERT INTO time_slots VALUES (%s, %s, %s)", slot)
            for t in data["technicians"]:
                run("INSERT INTO technicians VALUES (%s, %s)", (t["id"], t["name"]))
                for slot in t["slots"]:
                    run("INSERT INTO technician_slots VALUES (%s, %s)", (t["id"], slot))
            for person in data["visits"] + data["waiting_list"]:
                run("INSERT INTO customers (id, name, phone, language) VALUES (%s, %s, %s, %s)",
                    (f"C-{person['id']}", person["name"], person["phone"], person["language"]))
            for v in data["visits"]:
                run("INSERT INTO visits (id, customer_id, visit_date, appliance) VALUES (%s, %s, %s, %s)",
                    (v["id"], f"C-{v['id']}", visit_date, v["appliance"]))
                run("INSERT INTO schedule (visit_id, visit_date, technician_id, slot_id) VALUES (%s, %s, %s, %s)",
                    (v["id"], visit_date, v["technician"], v["slot"]))
            for days_waiting, w in enumerate(reversed(data["waiting_list"]), start=1):
                run("INSERT INTO waiting_list (id, customer_id, appliance, accepted_slots, joined_at) "
                    "VALUES (%s, %s, %s, %s, now() - make_interval(days => %s))",
                    (w["id"], f"C-{w['id']}", w["appliance"], w["accepted_slots"], days_waiting))

    # --- visits and calls -------------------------------------------------------------

    def get_visit(self, visit_id: str) -> dict:
        return self._all(VISIT_SQL, (visit_id,))[0]

    def uncalled_visits(self, visit_date: date) -> list[str]:
        rows = self._all("SELECT id FROM visits WHERE visit_date = %s AND status = 'booked' ORDER BY id", (visit_date,))
        return [r["id"] for r in rows]

    def save_response(self, visit_id: str, raw_input: str | None, meaning: str) -> None:
        self.conn.execute("INSERT INTO call_responses (visit_id, raw_input, meaning) VALUES (%s, %s, %s)",
                          (visit_id, raw_input, meaning))

    def responses(self, visit_id: str) -> list[str]:
        rows = self._all("SELECT meaning FROM call_responses WHERE visit_id = %s ORDER BY id", (visit_id,))
        return [r["meaning"] for r in rows]

    def block_calls(self, customer_id: str) -> None:
        self.conn.execute("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (customer_id,))

    # --- slots ------------------------------------------------------------------------

    def free_slots(self, visit_date: date) -> list[str]:
        rows = self._all("""
            SELECT DISTINCT ts.slot_id FROM technician_slots ts
            LEFT JOIN schedule s ON s.technician_id = ts.technician_id AND s.slot_id = ts.slot_id
                                AND s.visit_date = %s
            WHERE s.visit_id IS NULL ORDER BY ts.slot_id""", (visit_date,))
        return [r["slot_id"] for r in rows]

    def hold_slot(self, visit_id: str, visit_date: date, slot: str) -> str | None:
        """Give the visit a free technician in this slot, moving it from any slot it holds.

        Returns the technician id, or None if the slot is full. Two callers can both see the
        same technician as free; the UNIQUE constraint lets only one of them in, and the other
        tries the next technician. On None the visit keeps the slot it already had.
        """
        for row in self._all(FREE_TECHNICIANS_SQL, {"slot": slot, "day": visit_date}):
            try:
                with self.conn.transaction():  # a savepoint when already inside a transaction
                    self.conn.execute(
                        "INSERT INTO schedule (visit_id, visit_date, technician_id, slot_id) "
                        "VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (visit_id) DO UPDATE SET technician_id = EXCLUDED.technician_id, "
                        "slot_id = EXCLUDED.slot_id, state = 'held'",
                        (visit_id, visit_date, row["technician_id"], slot))
                return row["technician_id"]
            except UniqueViolation:
                continue
        return None

    # --- decisions --------------------------------------------------------------------

    def apply_decision(self, visit: dict, action: str, reason: str,
                       problem: str | None = None, landmark: str | None = None) -> None:
        """Write a decision to visits, schedule and waiting_list in one transaction."""
        status = {"confirm": "confirmed", "hold": "needs_human", "release": "released", "cancel": "cancelled"}[action]
        with self.conn.transaction():
            self.conn.execute(
                "UPDATE visits SET status = %s, status_reason = %s, problem = COALESCE(%s, problem), "
                "landmark = COALESCE(%s, landmark) WHERE id = %s", (status, reason, problem, landmark, visit["id"]))
            if action in ("release", "cancel"):
                self.conn.execute("DELETE FROM schedule WHERE visit_id = %s", (visit["id"],))
            elif action == "confirm":
                self.conn.execute("UPDATE schedule SET state = 'confirmed' WHERE visit_id = %s", (visit["id"],))
            waiting_status = {"confirm": "booked", "release": "missed", "cancel": "closed"}.get(action)
            if visit["waiting_list_id"] and waiting_status:
                self.conn.execute("UPDATE waiting_list SET status = %s WHERE id = %s",
                                  (waiting_status, visit["waiting_list_id"]))

    def offer_to_waiting_list(self, visit_date: date, slot: str) -> dict | None:
        """Hold a free slot for the longest-waiting customer who accepts it, and create their visit."""
        with self.conn.transaction():
            rows = self._all("""
                SELECT w.id, w.customer_id, w.appliance, c.name
                FROM waiting_list w JOIN customers c ON c.id = w.customer_id
                WHERE w.status = 'waiting' AND NOT c.do_not_call AND %s = ANY (w.accepted_slots)
                ORDER BY w.joined_at LIMIT 1 FOR UPDATE OF w SKIP LOCKED""", (slot,))
            if not rows:
                return None
            w = rows[0]
            self.conn.execute(
                "INSERT INTO visits (id, customer_id, waiting_list_id, visit_date, appliance) "
                "VALUES (%s, %s, %s, %s, %s)", (w["id"], w["customer_id"], w["id"], visit_date, w["appliance"]))
            technician = self.hold_slot(w["id"], visit_date, slot)
            if technician is None:
                raise psycopg.Rollback()
            self.conn.execute("UPDATE waiting_list SET status = 'offered' WHERE id = %s", (w["id"],))
            return {**w, "technician_id": technician}
        return None

    # --- reports ----------------------------------------------------------------------

    def schedule(self, visit_date: date) -> list[dict]:
        return self._all((HERE / "schedule_query.sql").read_text(encoding="utf-8"), {"visit_date": visit_date})
