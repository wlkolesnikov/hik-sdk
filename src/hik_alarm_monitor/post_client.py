from __future__ import annotations

import json
import logging
import queue
import time
from dataclasses import dataclass
from typing import Any

from .models import MQTTIncomingMessage
from .mqtt_bus import MQTTAlarmPublisher, build_post_status_publication, build_task_ack_publication

logger = logging.getLogger(__name__)


@dataclass
class _ActiveTask:
    task_id: str
    done_at_monotonic: float


def run_post_client(config: Any) -> None:
    bus = MQTTAlarmPublisher(config.mqtt)
    incoming_messages: queue.Queue[MQTTIncomingMessage] = queue.Queue()
    active_task: _ActiveTask | None = None

    def publish_status(status: str) -> None:
        message = build_post_status_publication(
            post_id=config.post_client.post_id,
            status=status,
            regions=config.post_client.regions,
        )
        bus.publish_post_status(message)
        print("", flush=True)
        print("=== POST STATUS ===", flush=True)
        print(f"topic: {message.topic}", flush=True)
        print(f"payload: {message.payload}", flush=True)

    def publish_ack(task_id: str, status: str) -> None:
        message = build_task_ack_publication(
            task_id=task_id,
            post_id=config.post_client.post_id,
            status=status,
        )
        bus.publish_task_ack(message)
        print("", flush=True)
        print("=== POST ACK ===", flush=True)
        print(f"topic: {message.topic}", flush=True)
        print(f"payload: {message.payload}", flush=True)

    try:
        bus.set_message_handler(incoming_messages.put)
        bus.connect()
        print(f"Connected to MQTT {config.mqtt.host}:{config.mqtt.port}", flush=True)
        task_topic = f"hikvision/post/{config.post_client.post_id}/task"
        bus.subscribe(task_topic)
        print(f"Subscribed: {task_topic}", flush=True)
        publish_status("free")
        print("Post client is waiting for tasks. Press Ctrl+C to stop.", flush=True)

        while True:
            timeout = 1.0
            if active_task is not None:
                timeout = max(0.1, active_task.done_at_monotonic - time.monotonic())

            try:
                incoming = incoming_messages.get(timeout=timeout)
                data = json.loads(incoming.payload.decode("utf-8"))
                print("", flush=True)
                print("=== TASK RECEIVED ===", flush=True)
                print(f"topic: {incoming.topic}", flush=True)
                print(f"payload: {data}", flush=True)

                task_id = str(data["task_id"])
                publish_ack(task_id, "accepted")
                publish_status("busy")
                active_task = _ActiveTask(
                    task_id=task_id,
                    done_at_monotonic=time.monotonic() + config.post_client.auto_done_sec,
                )
            except queue.Empty:
                pass

            if active_task is not None and time.monotonic() >= active_task.done_at_monotonic:
                publish_ack(active_task.task_id, "done")
                publish_status("free")
                active_task = None
    except KeyboardInterrupt:
        print("", flush=True)
        print("Stopped by user.", flush=True)
    finally:
        try:
            publish_status("offline")
        except Exception:
            logger.exception("Failed to publish offline post status")
        bus.disconnect()
        print("Connection closed.", flush=True)
