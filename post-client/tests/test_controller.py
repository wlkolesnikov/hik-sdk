from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import AppConfig, MQTTConfig, PostClientConfig
from models import MQTTIncomingMessage
from post_client import PostClientController


class _Clock:
    def __init__(self, current: float) -> None:
        self.current = current

    def __call__(self) -> float:
        return self.current


class _FakeBus:
    def __init__(self, _config) -> None:
        self.handler = None
        self.subscriptions: list[tuple[str, int]] = []
        self.published: list[tuple[str, dict, bool]] = []
        self.connected = False

    def set_message_handler(self, handler) -> None:
        self.handler = handler

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def subscribe(self, topic: str, qos: int = 1) -> None:
        self.subscriptions.append((topic, qos))

    def publish(self, topic: str, payload: dict, *, retain: bool = False) -> None:
        self.published.append((topic, payload, retain))

    def emit(self, topic: str, payload: dict) -> None:
        assert self.handler is not None
        self.handler(MQTTIncomingMessage(topic=topic, payload=json.dumps(payload).encode("utf-8")))


def make_config() -> AppConfig:
    return AppConfig(
        mqtt=MQTTConfig(host="localhost", port=1883),
        post_client=PostClientConfig(
            post_id="post-01",
            regions=["region-a"],
            auto_done_sec=5.0,
            max_cameras=36,
            poll_timeout_sec=1.0,
            ui_mode="console",
            ui_refresh_ms=100,
            window_width=1280,
            window_height=720,
        ),
        log_level="INFO",
    )


class PostClientControllerTests(unittest.TestCase):
    def test_start_and_stop_publish_statuses(self) -> None:
        clock = _Clock(10.0)
        controller = PostClientController(make_config(), bus_factory=_FakeBus, monotonic=clock)

        controller.start()
        controller.stop()

        published_statuses = [item[1]["status"] for item in controller._bus.published]
        self.assertEqual(published_statuses, ["free", "offline"])

    def test_processes_task_and_auto_completes_it(self) -> None:
        clock = _Clock(10.0)
        controller = PostClientController(make_config(), bus_factory=_FakeBus, monotonic=clock)
        controller.start()

        controller._bus.emit(
            "hikvision/post/post-01/task",
            {
                "task_id": "task-1",
                "event_id": "event-1",
                "camera_id": "cam-1",
                "ip": "192.168.1.87",
                "port": 8000,
                "channel": 1,
                "alarm_type": "intrusion",
                "received_at": "2026-04-07T19:00:00",
                "username": "admin",
                "password": "secret",
            },
        )

        changed = controller.step()
        self.assertTrue(changed)
        self.assertEqual(controller.snapshot()["active_cameras"], 1)

        clock.current = 15.1
        changed = controller.step()
        self.assertTrue(changed)
        self.assertEqual(controller.snapshot()["active_cameras"], 0)

        published_statuses = [item[1]["status"] for item in controller._bus.published if item[0].endswith("/status")]
        published_acks = [item[1]["status"] for item in controller._bus.published if item[0].endswith("/ack")]

        self.assertEqual(published_statuses, ["free", "busy", "free"])
        self.assertEqual(published_acks, ["accepted", "done"])


if __name__ == "__main__":
    unittest.main()
