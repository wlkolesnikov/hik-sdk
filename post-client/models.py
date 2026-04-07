from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class MQTTIncomingMessage:
    topic: str
    payload: bytes


@dataclass(frozen=True)
class TaskPayload:
    task_id: str
    event_id: str
    camera_id: str
    ip: str
    port: int
    channel: int | None
    alarm_type: str | None
    received_at: datetime
    username: str
    password: str


def parse_task_payload(data: dict[str, Any]) -> TaskPayload:
    return TaskPayload(
        task_id=str(data["task_id"]),
        event_id=str(data["event_id"]),
        camera_id=str(data["camera_id"]),
        ip=str(data["ip"]),
        port=int(data["port"]),
        channel=int(data["channel"]) if data.get("channel") is not None else None,
        alarm_type=str(data["alarm_type"]) if data.get("alarm_type") is not None else None,
        received_at=datetime.fromisoformat(str(data["received_at"])),
        username=str(data["username"]),
        password=str(data["password"]),
    )
