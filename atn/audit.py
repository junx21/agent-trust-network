"""What happened and why, in an order that cannot be quietly rewritten.

Each entry includes the hash of the one before it. Changing or removing an old entry
breaks every hash after it, and `is_intact` notices.
"""

import hashlib
import json
from datetime import datetime, timezone


class AuditLog:
    def __init__(self):
        self.entries: list[dict] = []

    def add(self, actor: str, action: str, text: str, why: str = "", level: str = "info") -> dict:
        entry = {
            "number": len(self.entries) + 1,
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "actor": actor,
            "action": action,
            "text": text,
            "why": why,
            "level": level,  # info, good, warning or attack: only used for display
            "previous": self.entries[-1]["hash"] if self.entries else "",
        }
        entry["hash"] = _hash(entry)
        self.entries.append(entry)
        return entry

    def is_intact(self) -> bool:
        previous = ""
        for entry in self.entries:
            content = {key: value for key, value in entry.items() if key != "hash"}
            if entry["previous"] != previous or entry["hash"] != _hash(content):
                return False
            previous = entry["hash"]
        return True


def _hash(content: dict) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
