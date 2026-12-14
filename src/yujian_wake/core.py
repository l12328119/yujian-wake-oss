"""Portable, non-delivering heartbeat state machine.

A local timer emits a due event; the caller's ChatGPT event subscriber decides
whether to stay silent or write in its own chat. Nothing here sends messages.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

EVENT = "wake.due"
GRACE_SECONDS = 300
MAX_FUTURE_SECONDS = 7 * 86400
RETRY_INTERVALS = (15, 45, 90)
ALLOWED_TAGS = ("follow_up", "share", "create", "rest", "check_in", "trial")


class WakeError(ValueError):
    """Invalid, stale, or conflicting wake operation."""


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_at(value: str, now: float) -> float:
    if not isinstance(value, str):
        raise WakeError("time must be an ISO-8601 string with a time zone")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WakeError("invalid ISO-8601 time") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise WakeError("time zone is required")
    timestamp = dt.timestamp()
    if not now < timestamp <= now + MAX_FUTURE_SECONDS:
        raise WakeError("time must be within the next seven days")
    return timestamp


class WakeEngine:
    """A durable one-plan Heartbeat + Planner engine.

    One engine belongs to one local owner and one designated destination chat.
    This library does not register subscriptions or send chat messages.
    """

    def __init__(self, state_file: str | Path, *, clock: Callable[[], float] = time.time,
                 min_contact_gap: int = 3 * 3600, daily_contact_cap: int = 3):
        self.path = Path(state_file)
        self.clock = clock
        self.min_contact_gap = min_contact_gap
        self.daily_contact_cap = daily_contact_cap
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if loaded.get("schema") != 1:
                raise WakeError("unsupported state file version")
            return loaded
        return {"schema": 1, "revision": 0, "paused": True, "plan": None,
                "contacts": [], "history": []}

    def _save(self, kind: str) -> None:
        self.state["revision"] += 1
        self.state["history"] = (self.state["history"] +
                                 [{"at": iso(self.clock()), "event": kind}])[-20:]
        temp = self.path.with_name(self.path.name + ".tmp")
        data = json.dumps(self.state, ensure_ascii=False, separators=(",", ":"))
        fd = os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)
        if os.name != "nt":
            os.chmod(self.path, 0o600)

    def status(self) -> dict:
        with self.lock:
            p = self.state["plan"]
            return {"now": iso(self.clock()), "revision": self.state["revision"],
                    "paused": self.state["paused"],
                    "plan": ({"at": iso(p["at"]), "tag": p["tag"],
                              "state": p["status"]} if p else None)}

    def resume(self) -> None:
        with self.lock:
            self.state["paused"] = False
            self._save("resume")

    def pause(self) -> None:
        """Pause deliberately clears a plan; resuming never replays it."""
        with self.lock:
            self.state["paused"] = True
            self.state["plan"] = None
            self._save("pause")

    def schedule(self, at: str, tag: str = "check_in") -> dict:
        with self.lock:
            if self.state["paused"]:
                raise WakeError("resume before scheduling")
            if tag not in ALLOWED_TAGS:
                raise WakeError("invalid tag")
            due = parse_at(at, self.clock())
            self.state["plan"] = {"id": "wake_" + secrets.token_hex(16),
                                  "at": due, "tag": tag, "status": "queued",
                                  "attempts": 0, "retry_at": due}
            self._save("schedule")
            return self.status()

    def cancel(self) -> None:
        with self.lock:
            self.state["plan"] = None
            self._save("cancel")

    def tick(self) -> dict | None:
        """Return at most one event when due; caller must deliver and acknowledge it.

        Retrying reuses the same wake_id; the event contains no chat content.
        """
        with self.lock:
            p = self.state["plan"]
            now = self.clock()
            if self.state["paused"] or not p:
                return None
            if now >= p["at"] + GRACE_SECONDS:
                self.state["plan"] = None
                self._save("expired_no_replay")
                return None
            if p["status"] in ("delivered", "failed"):
                return None
            if now < p["retry_at"] or p["attempts"] >= len(RETRY_INTERVALS):
                return None
            p["attempts"] += 1
            p["status"] = "sending"
            p["retry_at"] = now + RETRY_INTERVALS[p["attempts"] - 1]
            self._save("dispatch_attempt")
            return {"event": EVENT, "data": {"wake_id": p["id"]},
                    "timestamp": iso(p["at"])}

    def delivery_result(self, wake_id: str, status_code: int) -> None:
        with self.lock:
            p = self.state["plan"]
            if not p or p["id"] != wake_id or p["status"] != "sending":
                raise WakeError("stale delivery result")
            if 200 <= status_code < 300:
                p["status"] = "delivered"
            elif status_code in (0, 408, 425, 429) or 500 <= status_code < 600:
                p["status"] = "retry" if p["attempts"] < len(RETRY_INTERVALS) else "failed"
            else:
                p["status"] = "failed"
            self._save("delivery_result")

    def decide(self, wake_id: str, decision: str, *, next_at: str = "",
               tag: str = "check_in") -> dict:
        """Exactly one decision per delivered event.

        may_contact is permission, NOT proof of an actual message or notification.
        The subscribed chat is responsible for any message itself.
        """
        with self.lock:
            p = self.state["plan"]
            now = self.clock()
            if self.state["paused"] or not p or p["id"] != wake_id or \
                    p["status"] != "delivered" or not p["at"] <= now < p["at"] + GRACE_SECONDS:
                raise WakeError("stale or duplicate event")
            if decision not in ("silent", "contact") or tag not in ALLOWED_TAGS:
                raise WakeError("invalid decision or tag")
            future = parse_at(next_at, now) if next_at else None
            contacts = [x for x in self.state["contacts"] if now - x < 86400]
            permitted = decision == "contact" and len(contacts) < self.daily_contact_cap and \
                (not contacts or now - contacts[-1] >= self.min_contact_gap)
            if permitted:
                contacts.append(now)
            self.state["contacts"] = contacts
            self.state["plan"] = ({"id": "wake_" + secrets.token_hex(16), "at": future,
                                   "tag": tag, "status": "queued", "attempts": 0,
                                   "retry_at": future} if future is not None else None)
            self._save("contact_permitted" if permitted else "silent")
            return {"accepted": True, "may_contact": permitted,
                    "next_at": iso(future) if future else None}
