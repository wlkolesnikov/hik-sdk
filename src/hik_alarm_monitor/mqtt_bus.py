from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime
from typing import Any

from .models import (
    AlarmEvent,
    AlarmPublishConfig,
    CameraStatus,
    MQTTIncomingMessage,
    MQTTConfig,
    PublishedAlarm,
    PublishedCameraStatus,
    PublishedPostStatus,
    PublishedTask,
    PublishedTaskAck,
)

logger = logging.getLogger(__name__)


def _json_ready(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    return value


def _pick_channel(event: AlarmEvent) -> int | None:
    details = event.details

    if "device_channel" in details and details["device_channel"]:
        return int(details["device_channel"])

    for key in ("alarm_channels", "active_channels", "triggered_record_channels", "record_channels"):
        value = details.get(key)
        if isinstance(value, list) and value:
            return int(value[0])

    return None


def build_alarm_publication(
    event: AlarmEvent,
    publish_config: AlarmPublishConfig,
    *,
    received_at: datetime | None = None,
) -> PublishedAlarm:
    current_time = received_at or datetime.now()
    device = publish_config.device
    source_ip = event.source.device_ip if event.source and event.source.device_ip else device.host
    topic = (
        f"hikvision/{publish_config.macro}/{publish_config.region}/"
        f"{publish_config.object_name}/{publish_config.camera_id}/alarm"
    )
    payload = {
        "event_id": str(uuid.uuid4()),
        "camera_id": publish_config.camera_id,
        "ip": source_ip,
        "port": device.port,
        "channel": _pick_channel(event),
        "command": event.command_name,
        "alarm_type": event.alarm_type_name or event.alarm_type,
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "received_at": current_time.isoformat(),
        "details": _json_ready(event.details),
    }
    return PublishedAlarm(topic=topic, payload=payload)


def build_camera_status_publication(
    status: CameraStatus,
    publish_config: AlarmPublishConfig,
) -> PublishedCameraStatus:
    topic = (
        f"hikvision/{publish_config.macro}/{publish_config.region}/"
        f"{publish_config.object_name}/{publish_config.camera_id}/status"
    )
    payload = {
        "camera_id": status.camera_id,
        "ip": status.ip,
        "status": status.status,
        "timestamp": status.timestamp.isoformat(),
        "reason": status.reason,
    }
    return PublishedCameraStatus(topic=topic, payload=payload)


def build_post_status_publication(
    *,
    post_id: str,
    status: str,
    regions: list[str],
    timestamp: datetime | None = None,
) -> PublishedPostStatus:
    current_time = timestamp or datetime.now()
    return PublishedPostStatus(
        topic=f"hikvision/post/{post_id}/status",
        payload={
            "post_id": post_id,
            "status": status,
            "regions": regions,
            "timestamp": current_time.isoformat(),
        },
    )


def build_task_ack_publication(
    *,
    task_id: str,
    post_id: str,
    status: str,
    timestamp: datetime | None = None,
) -> PublishedTaskAck:
    current_time = timestamp or datetime.now()
    return PublishedTaskAck(
        topic=f"hikvision/post/{post_id}/ack",
        payload={
            "task_id": task_id,
            "post_id": post_id,
            "status": status,
            "timestamp": current_time.isoformat(),
        },
    )


class MQTTAlarmPublisher:
    def __init__(self, config: MQTTConfig) -> None:
        self._config = config
        self._connected = threading.Event()
        self._subscriptions: list[tuple[str, int]] = []
        self._client = self._create_client()
        self._loop_started = False

    def _create_client(self):
        try:
            import paho.mqtt.client as mqtt
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "paho-mqtt is not installed. Install project dependencies before MQTT publishing."
            ) from exc

        client = mqtt.Client(client_id=self._config.client_id)
        if self._config.username:
            client.username_pw_set(self._config.username, self._config.password)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        return client

    def connect(self) -> None:
        self._client.connect(self._config.host, self._config.port, self._config.keepalive)
        self._client.loop_start()
        self._loop_started = True
        self._connected.wait(timeout=3.0)

    def disconnect(self) -> None:
        try:
            self._client.disconnect()
        except Exception:
            pass
        finally:
            self._connected.clear()
            if self._loop_started:
                try:
                    self._client.loop_stop()
                except Exception:
                    pass
                self._loop_started = False

    def is_connected(self) -> bool:
        return self._connected.is_set()

    def reconnect(self, timeout_sec: float = 3.0) -> bool:
        try:
            self._connected.clear()
            self._client.reconnect()
        except Exception:
            logger.exception("MQTT reconnect failed")
            return False
        return self._connected.wait(timeout=timeout_sec)

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties=None) -> None:
        if int(reason_code) == 0:
            self._connected.set()
            for topic, qos in self._subscriptions:
                client.subscribe(topic, qos=qos)
        else:
            logger.warning("MQTT connect failed with rc=%s", reason_code)

    def _on_disconnect(self, _client, _userdata, reason_code, _properties=None) -> None:
        self._connected.clear()
        if int(reason_code) != 0:
            logger.warning("MQTT disconnected with rc=%s", reason_code)

    def _publish_json(self, topic: str, payload: dict[str, Any], *, retain: bool = False) -> None:
        payload_text = json.dumps(payload, ensure_ascii=False)
        last_error: Exception | None = None

        for _attempt in range(2):
            if not self.is_connected() and not self.reconnect():
                last_error = RuntimeError("MQTT client is not connected")
                time.sleep(0.2)
                continue
            try:
                result = self._client.publish(topic, payload_text, qos=1, retain=retain)
                result.wait_for_publish()
                if result.rc == 0:
                    return
                last_error = RuntimeError(f"MQTT publish failed with rc={result.rc}")
            except Exception as exc:
                last_error = exc
            self._connected.clear()
            time.sleep(0.2)

        if last_error is None:
            last_error = RuntimeError("MQTT publish failed")
        raise last_error

    def publish_alarm(self, message: PublishedAlarm) -> None:
        self._publish_json(message.topic, message.payload)

    def publish_status(self, message: PublishedCameraStatus) -> None:
        self._publish_json(message.topic, message.payload, retain=True)

    def publish_task(self, message: PublishedTask) -> None:
        self._publish_json(message.topic, message.payload)

    def publish_post_status(self, message: PublishedPostStatus) -> None:
        self._publish_json(message.topic, message.payload, retain=True)

    def publish_task_ack(self, message: PublishedTaskAck) -> None:
        self._publish_json(message.topic, message.payload)

    def set_message_handler(self, handler) -> None:
        def _on_message(_client, _userdata, message) -> None:
            handler(MQTTIncomingMessage(topic=message.topic, payload=bytes(message.payload)))

        self._client.on_message = _on_message

    def subscribe(self, topic: str, qos: int = 1) -> None:
        subscription = (topic, qos)
        if subscription not in self._subscriptions:
            self._subscriptions.append(subscription)
        result, _mid = self._client.subscribe(topic, qos=qos)
        if result != 0:
            raise RuntimeError(f"MQTT subscribe failed for {topic} with rc={result}")
