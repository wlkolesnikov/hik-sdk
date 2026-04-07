from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from typing import Any

from config import MQTTConfig
from models import MQTTIncomingMessage

logger = logging.getLogger(__name__)


def build_post_status_message(
    *,
    post_id: str,
    status: str,
    regions: list[str],
    timestamp: datetime | None = None,
) -> tuple[str, dict[str, Any], bool]:
    current_time = timestamp or datetime.now()
    return (
        f"hikvision/post/{post_id}/status",
        {
            "post_id": post_id,
            "status": status,
            "regions": regions,
            "timestamp": current_time.isoformat(),
        },
        True,
    )


def build_task_ack_message(
    *,
    task_id: str,
    post_id: str,
    status: str,
    timestamp: datetime | None = None,
) -> tuple[str, dict[str, Any], bool]:
    current_time = timestamp or datetime.now()
    return (
        f"hikvision/post/{post_id}/ack",
        {
            "task_id": task_id,
            "post_id": post_id,
            "status": status,
            "timestamp": current_time.isoformat(),
        },
        False,
    )


class MQTTClient:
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
                "paho-mqtt is not installed. Install python3-paho-mqtt before running post-client."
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

    def publish(self, topic: str, payload: dict[str, Any], *, retain: bool = False) -> None:
        self._publish_json(topic, payload, retain=retain)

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
