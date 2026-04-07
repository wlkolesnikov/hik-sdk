from __future__ import annotations

import json
import logging
import queue
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from models import MQTTIncomingMessage, TaskPayload, parse_task_payload
from mqtt_bus import MQTTClient, build_post_status_message, build_task_ack_message

logger = logging.getLogger(__name__)


@dataclass
class _ActiveTask:
    task: TaskPayload
    done_at_monotonic: float
    order: int


@dataclass
class _CameraSlot:
    camera_id: str
    tasks: dict[str, _ActiveTask] = field(default_factory=dict)
    display_task_id: str | None = None


class PostClientState:
    def __init__(self, *, auto_done_sec: float, max_cameras: int = 36) -> None:
        self._auto_done_sec = auto_done_sec
        self._max_cameras = max_cameras
        self._order = 0
        self._active_cameras: dict[str, _CameraSlot] = {}
        self._active_task_to_camera: dict[str, str] = {}
        self._queued_tasks: deque[TaskPayload] = deque()
        self._queued_task_ids: set[str] = set()

    def receive_task(self, task: TaskPayload, *, now_monotonic: float) -> bool:
        if task.task_id in self._active_task_to_camera or task.task_id in self._queued_task_ids:
            return False
        if task.camera_id in self._active_cameras or len(self._active_cameras) < self._max_cameras:
            self._activate_task(task, now_monotonic=now_monotonic)
            self._promote_waiting_tasks(now_monotonic=now_monotonic)
            return True
        self._queued_tasks.append(task)
        self._queued_task_ids.add(task.task_id)
        return True

    def finish_due_tasks(self, *, now_monotonic: float) -> list[TaskPayload]:
        completed: list[TaskPayload] = []
        emptied_cameras: list[str] = []

        for camera_id, slot in list(self._active_cameras.items()):
            due_task_ids = [
                task_id
                for task_id, active_task in slot.tasks.items()
                if active_task.done_at_monotonic <= now_monotonic
            ]
            for task_id in due_task_ids:
                active_task = slot.tasks.pop(task_id)
                self._active_task_to_camera.pop(task_id, None)
                completed.append(active_task.task)
            if not slot.tasks:
                emptied_cameras.append(camera_id)
                continue
            slot.display_task_id = self._latest_task_id(slot)

        for camera_id in emptied_cameras:
            self._active_cameras.pop(camera_id, None)

        if emptied_cameras:
            self._promote_waiting_tasks(now_monotonic=now_monotonic)

        return completed

    def status(self) -> str:
        return "busy" if self.has_work() else "free"

    def has_work(self) -> bool:
        return bool(self._active_cameras or self._queued_tasks)

    def active_camera_count(self) -> int:
        return len(self._active_cameras)

    def queued_task_count(self) -> int:
        return len(self._queued_tasks)

    def grid_side(self) -> int:
        count = self.active_camera_count()
        if count <= 0:
            return 0
        side = 1
        while side * side < count:
            side += 1
        return side

    def seconds_until_next_done(self, *, now_monotonic: float) -> float | None:
        deadlines = [
            active_task.done_at_monotonic
            for slot in self._active_cameras.values()
            for active_task in slot.tasks.values()
        ]
        if not deadlines:
            return None
        return max(0.0, min(deadlines) - now_monotonic)

    def snapshot(self) -> dict[str, Any]:
        cameras = []
        for slot in sorted(self._active_cameras.values(), key=lambda item: item.camera_id):
            task = slot.tasks.get(slot.display_task_id or "")
            if task is None:
                continue
            cameras.append(
                {
                    "camera_id": slot.camera_id,
                    "task_count": len(slot.tasks),
                    "task_id": task.task.task_id,
                    "alarm_type": task.task.alarm_type,
                    "received_at": task.task.received_at.isoformat(),
                }
            )
        return {
            "status": self.status(),
            "active_cameras": self.active_camera_count(),
            "queued_tasks": self.queued_task_count(),
            "grid_side": self.grid_side(),
            "cameras": cameras,
        }

    def _activate_task(self, task: TaskPayload, *, now_monotonic: float) -> None:
        self._order += 1
        slot = self._active_cameras.setdefault(task.camera_id, _CameraSlot(camera_id=task.camera_id))
        slot.tasks[task.task_id] = _ActiveTask(
            task=task,
            done_at_monotonic=now_monotonic + self._auto_done_sec,
            order=self._order,
        )
        slot.display_task_id = self._latest_task_id(slot)
        self._active_task_to_camera[task.task_id] = task.camera_id

    def _latest_task_id(self, slot: _CameraSlot) -> str | None:
        if not slot.tasks:
            return None
        return max(slot.tasks.items(), key=lambda item: item[1].order)[0]

    def _promote_waiting_tasks(self, *, now_monotonic: float) -> None:
        if not self._queued_tasks:
            return

        kept: deque[TaskPayload] = deque()
        while self._queued_tasks:
            task = self._queued_tasks.popleft()
            self._queued_task_ids.discard(task.task_id)
            if task.task_id in self._active_task_to_camera:
                continue
            if task.camera_id in self._active_cameras or len(self._active_cameras) < self._max_cameras:
                self._activate_task(task, now_monotonic=now_monotonic)
                continue
            kept.append(task)

        self._queued_tasks = kept
        self._queued_task_ids = {task.task_id for task in kept}


class PostClientController:
    def __init__(
        self,
        config: Any,
        *,
        bus_factory: Callable[[Any], Any] = MQTTClient,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._bus = bus_factory(config.mqtt)
        self._monotonic = monotonic
        self._incoming_messages: queue.Queue[MQTTIncomingMessage] = queue.Queue()
        self._state = PostClientState(
            auto_done_sec=config.post_client.auto_done_sec,
            max_cameras=config.post_client.max_cameras,
        )
        self._started = False
        self._last_status = "free"

    @property
    def subscribe_topic(self) -> str:
        return f"hikvision/post/{self._config.post_client.post_id}/task"

    def start(self) -> None:
        self._bus.set_message_handler(self._incoming_messages.put)
        self._bus.connect()
        self._bus.subscribe(self.subscribe_topic)
        self._publish_status(self._last_status)
        self._started = True

    def stop(self) -> None:
        try:
            if self._started:
                try:
                    self._publish_status("offline")
                except Exception:
                    logger.exception("Failed to publish offline post status")
        finally:
            self._bus.disconnect()
            self._started = False

    def snapshot(self) -> dict[str, Any]:
        return self._state.snapshot()

    def next_timeout_sec(self) -> float:
        timeout = self._config.post_client.poll_timeout_sec
        next_done_in = self._state.seconds_until_next_done(now_monotonic=self._monotonic())
        if next_done_in is not None:
            timeout = min(timeout, max(0.1, next_done_in))
        return timeout

    def step(self, *, wait_timeout: float = 0.0, max_messages: int = 100) -> bool:
        changed = False
        processed = 0
        first_message: MQTTIncomingMessage | None = None

        if wait_timeout > 0:
            try:
                first_message = self._incoming_messages.get(timeout=wait_timeout)
            except queue.Empty:
                first_message = None

        if first_message is not None:
            changed = self._handle_incoming(first_message) or changed
            processed += 1

        while processed < max_messages:
            try:
                incoming = self._incoming_messages.get_nowait()
            except queue.Empty:
                break
            changed = self._handle_incoming(incoming) or changed
            processed += 1

        completed = self._state.finish_due_tasks(now_monotonic=self._monotonic())
        if completed:
            changed = True
        for task in completed:
            self._publish_ack(task.task_id, "done")

        if self._sync_status():
            changed = True

        return changed

    def _handle_incoming(self, incoming: MQTTIncomingMessage) -> bool:
        try:
            data = json.loads(incoming.payload.decode("utf-8"))
            task = parse_task_payload(data)
        except Exception:
            logger.exception("Failed to parse task on topic %s", incoming.topic)
            return False

        changed = self._state.receive_task(task, now_monotonic=self._monotonic())
        self._publish_ack(task.task_id, "accepted")
        logger.info("Task received: task_id=%s camera_id=%s", task.task_id, task.camera_id)
        return changed

    def _publish_status(self, status: str) -> None:
        topic, payload, retain = build_post_status_message(
            post_id=self._config.post_client.post_id,
            status=status,
            regions=self._config.post_client.regions,
        )
        self._bus.publish(topic, payload, retain=retain)
        logger.info("Post status published: %s", payload)

    def _publish_ack(self, task_id: str, status: str) -> None:
        topic, payload, retain = build_task_ack_message(
            task_id=task_id,
            post_id=self._config.post_client.post_id,
            status=status,
        )
        self._bus.publish(topic, payload, retain=retain)
        logger.info("Task ack published: %s", payload)

    def _sync_status(self) -> bool:
        current_status = self._state.status()
        if current_status == self._last_status:
            return False
        self._publish_status(current_status)
        self._last_status = current_status
        return True


def run_post_client(config: Any) -> None:
    controller = PostClientController(config)

    try:
        controller.start()
        print(f"Connected to MQTT {config.mqtt.host}:{config.mqtt.port}", flush=True)
        print(f"Subscribed: {controller.subscribe_topic}", flush=True)
        print("Post client is waiting for tasks. Press Ctrl+C to stop.", flush=True)
        print("", flush=True)
        print("=== POST STATE ===", flush=True)
        print(json.dumps(controller.snapshot(), ensure_ascii=False, indent=2), flush=True)

        while True:
            if controller.step(wait_timeout=controller.next_timeout_sec()):
                print("", flush=True)
                print("=== POST STATE ===", flush=True)
                print(json.dumps(controller.snapshot(), ensure_ascii=False, indent=2), flush=True)
    except KeyboardInterrupt:
        print("", flush=True)
        print("Stopped by user.", flush=True)
    finally:
        controller.stop()
        print("Connection closed.", flush=True)
