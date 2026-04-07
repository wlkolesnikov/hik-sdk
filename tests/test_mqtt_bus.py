from __future__ import annotations

import unittest
from datetime import datetime

from hik_alarm_monitor import AlarmEvent, AlarmPublishConfig, CameraStatus, ConnectionParams
from hik_alarm_monitor.mqtt_bus import (
    build_alarm_publication,
    build_camera_status_publication,
    build_post_status_publication,
    build_task_ack_publication,
)


class MQTTBusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.publish_config = AlarmPublishConfig(
            macro="demo",
            region="region-a",
            object_name="camera",
            camera_id="cam-1",
            device=ConnectionParams(
                host="192.168.1.87",
                port=8000,
                username="admin",
                password="secret",
            ),
        )

    def test_build_alarm_publication(self) -> None:
        event = AlarmEvent(
            command=0x1102,
            command_name="COMM_ALARM_RULE",
            alarm_type=4,
            alarm_type_name="intrusion",
            source=None,
            event_time=datetime(2026, 4, 6, 12, 30, 0),
            details={
                "device_channel": 1,
                "relative_time_decoded": datetime(2026, 4, 6, 12, 29, 50),
            },
        )

        message = build_alarm_publication(
            event,
            self.publish_config,
            received_at=datetime(2026, 4, 6, 12, 30, 10),
        )

        self.assertEqual(message.topic, "hikvision/demo/region-a/camera/cam-1/alarm")
        self.assertEqual(message.payload["camera_id"], "cam-1")
        self.assertEqual(message.payload["ip"], "192.168.1.87")
        self.assertEqual(message.payload["channel"], 1)
        self.assertEqual(message.payload["command"], "COMM_ALARM_RULE")
        self.assertEqual(message.payload["alarm_type"], "intrusion")
        self.assertEqual(message.payload["event_time"], "2026-04-06T12:30:00")
        self.assertEqual(message.payload["received_at"], "2026-04-06T12:30:10")
        self.assertEqual(
            message.payload["details"]["relative_time_decoded"],
            "2026-04-06T12:29:50",
        )
        self.assertTrue(message.payload["event_id"])

    def test_build_camera_status_publication(self) -> None:
        status = CameraStatus(
            camera_id="cam-1",
            ip="192.168.1.87",
            status="offline",
            timestamp=datetime(2026, 4, 6, 12, 31, 0),
            reason="shutdown",
        )

        message = build_camera_status_publication(status, self.publish_config)

        self.assertEqual(message.topic, "hikvision/demo/region-a/camera/cam-1/status")
        self.assertEqual(message.payload["camera_id"], "cam-1")
        self.assertEqual(message.payload["ip"], "192.168.1.87")
        self.assertEqual(message.payload["status"], "offline")
        self.assertEqual(message.payload["timestamp"], "2026-04-06T12:31:00")
        self.assertEqual(message.payload["reason"], "shutdown")

    def test_build_post_status_publication(self) -> None:
        message = build_post_status_publication(
            post_id="post-01",
            status="free",
            regions=["region-a", "region-b"],
            timestamp=datetime(2026, 4, 6, 12, 32, 0),
        )

        self.assertEqual(message.topic, "hikvision/post/post-01/status")
        self.assertEqual(message.payload["post_id"], "post-01")
        self.assertEqual(message.payload["status"], "free")
        self.assertEqual(message.payload["regions"], ["region-a", "region-b"])
        self.assertEqual(message.payload["timestamp"], "2026-04-06T12:32:00")

    def test_build_task_ack_publication(self) -> None:
        message = build_task_ack_publication(
            task_id="task-1",
            post_id="post-01",
            status="accepted",
            timestamp=datetime(2026, 4, 6, 12, 33, 0),
        )

        self.assertEqual(message.topic, "hikvision/post/post-01/ack")
        self.assertEqual(message.payload["task_id"], "task-1")
        self.assertEqual(message.payload["post_id"], "post-01")
        self.assertEqual(message.payload["status"], "accepted")
        self.assertEqual(message.payload["timestamp"], "2026-04-06T12:33:00")


if __name__ == "__main__":
    unittest.main()
