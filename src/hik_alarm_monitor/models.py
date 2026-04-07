from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ConnectionParams:
    host: str
    port: int
    username: str
    password: str


@dataclass(frozen=True)
class AlarmSetupOptions:
    level: int = 1
    alarm_info_type: int = 1
    return_alarm_type_v40: bool = True
    return_device_info_v40: bool = True
    return_vqd_alarm_type: bool = True
    face_alarm_detection: int = 1
    support_flags: int = 0
    broken_net_http_flags: int = 0
    task_number: int = 0
    deploy_type: int = 1
    subscription_flags: int = 0
    alarm_type_url_flags: int = 0
    custom_ctrl_flags: int = 0


@dataclass(frozen=True)
class AlarmSource:
    user_id: int | None
    serial_number: str
    device_name: str
    device_ip: str
    socket_ip: str
    mac_address: str
    socket_port: int | None
    ip_protocol: int | None


@dataclass(frozen=True)
class AlarmEvent:
    command: int
    command_name: str
    alarm_type: int | None
    alarm_type_name: str | None
    source: AlarmSource | None
    event_time: datetime | None
    details: dict[str, Any] = field(default_factory=dict)
    payload: bytes = b""


@dataclass(frozen=True)
class MQTTConfig:
    host: str
    port: int = 1883
    username: str | None = None
    password: str | None = None
    client_id: str = "hikvision-alarm-pusher"
    keepalive: int = 60


@dataclass(frozen=True)
class AlarmPublishConfig:
    macro: str
    region: str
    object_name: str
    camera_id: str
    device: ConnectionParams


@dataclass(frozen=True)
class PublishedAlarm:
    topic: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class CameraStatus:
    camera_id: str
    ip: str
    status: str
    timestamp: datetime
    reason: str | None = None


@dataclass(frozen=True)
class PublishedCameraStatus:
    topic: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class DispatcherTask:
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
    region: str


@dataclass(frozen=True)
class PostStatus:
    post_id: str
    status: str
    regions: list[str]
    timestamp: datetime


@dataclass(frozen=True)
class TaskAck:
    task_id: str
    post_id: str
    status: str
    timestamp: datetime


@dataclass(frozen=True)
class PublishedTask:
    topic: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class PublishedPostStatus:
    topic: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class PublishedTaskAck:
    topic: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class MQTTIncomingMessage:
    topic: str
    payload: bytes
