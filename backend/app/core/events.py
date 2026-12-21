"""Event log & notification module.

Every decision taken by the system is recorded as a LogEntry with a message
*code* and parameters, so the web UI can render it in Traditional Chinese or
English.  Entries with level WARNING / CRITICAL are shown as alerts.
"""
from __future__ import annotations

from typing import Callable, Optional

from .models import Device, Level, LogEntry

MAX_ENTRIES = 2000


class EventLog:
    def __init__(self, clock: Callable[[], int]):
        self._clock = clock
        self.entries: list[LogEntry] = []
        self._seq = 0
        self.listener: Optional[Callable[[LogEntry], None]] = None

    def clear(self) -> None:
        self.entries.clear()

    def add(self, level: Level, code: str, device: Optional[Device] = None, **params) -> LogEntry:
        if device is not None:
            params.setdefault("device_id", device.id)
            params.setdefault("device", device.name)
            params.setdefault("device_en", device.name_en or device.name)
        self._seq += 1
        entry = LogEntry(self._seq, self._clock(), level, code, params)
        self.entries.append(entry)
        if len(self.entries) > MAX_ENTRIES:
            del self.entries[: len(self.entries) - MAX_ENTRIES]
        if self.listener:
            self.listener(entry)
        return entry

    def info(self, code, device=None, **p):
        return self.add(Level.INFO, code, device, **p)

    def decision(self, code, device=None, **p):
        return self.add(Level.DECISION, code, device, **p)

    def warning(self, code, device=None, **p):
        return self.add(Level.WARNING, code, device, **p)

    def critical(self, code, device=None, **p):
        return self.add(Level.CRITICAL, code, device, **p)

    def recent(self, limit: int = 200) -> list[dict]:
        return [e.to_dict() for e in self.entries[-limit:]][::-1]

    def latest(self, level: Level) -> Optional[dict]:
        """Newest entry of `level` (for the dashboard banner), however old it is."""
        for e in reversed(self.entries):
            if e.level == level:
                return e.to_dict()
        return None

    def codes(self) -> list[str]:
        """Helper for tests: all codes in chronological order."""
        return [e.code for e in self.entries]
