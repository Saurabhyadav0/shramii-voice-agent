"""MongoDB access: call transcripts with extracted JSON, and the agent decision log."""

from datetime import UTC, datetime

from pymongo import MongoClient

# Cases sent to a human that nobody has closed yet.
OPEN_HUMAN_CASES = {"sent_to_human": True, "human.status": "open"}


class Mongo:
    def __init__(self, url: str, db_name: str):
        self.client = MongoClient(url, serverSelectionTimeoutMS=3000)
        self.db = self.client[db_name]
        self.calls = self.db["calls"]
        self.decisions = self.db["decisions"]

    def close(self) -> None:
        self.client.close()

    def reset(self) -> None:
        self.calls.drop()
        self.decisions.drop()
        self.decisions.create_index([("sent_to_human", 1), ("human.status", 1)])

    def save_call(self, visit: dict, transcript: list[dict], extracted: list[dict], details: dict) -> None:
        self.calls.insert_one({
            "visit_id": visit["id"], "customer": visit["name"], "language": visit["language"],
            "transcript": transcript, "extracted": extracted, "details": details, "saved_at": datetime.now(UTC),
        })

    def log_decision(self, visit_id: str, action: str, reason: str, issue: str | None, notes: list[str]) -> None:
        self.decisions.insert_one({
            "visit_id": visit_id, "action": action, "reason": reason, "issue": issue, "notes": notes,
            "sent_to_human": False, "decided_at": datetime.now(UTC),
        })

    def send_to_human(self, visit_id: str, priority: str, contact_rule: str) -> None:
        self.decisions.update_one(
            {"visit_id": visit_id},
            {"$set": {"sent_to_human": True,
                      "human": {"status": "open", "priority": priority, "contact_rule": contact_rule}}},
            sort={"decided_at": -1})

    def open_human_cases(self) -> list[dict]:
        return list(self.decisions.find(OPEN_HUMAN_CASES, {"_id": 0}).sort("decided_at", 1))

    def close_human_case(self, visit_id: str, resolution: str) -> None:
        self.decisions.update_many(
            {"visit_id": visit_id, **OPEN_HUMAN_CASES},
            {"$set": {"human.status": "closed", "human.resolution": resolution,
                      "human.closed_at": datetime.now(UTC)}})
