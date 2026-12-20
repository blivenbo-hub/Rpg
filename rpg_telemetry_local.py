from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from time import time
from typing import Deque, List
from rpg_config import TELEMETRY_MAX_EVENTS

@dataclass
class EventRecord:
    ts: float
    tag: str
    message: str

class LocalTelemetry:
    def __init__(self, maxlen: int = TELEMETRY_MAX_EVENTS) -> None:
        self._buf: Deque[EventRecord] = deque(maxlen=maxlen)

    def log(self, tag: str, message: str) -> None:
        self._buf.append(EventRecord(ts=time(), tag=tag, message=message))

    def recent(self, limit: int = 50) -> List[EventRecord]:
        return list(self._buf)[-limit:]
