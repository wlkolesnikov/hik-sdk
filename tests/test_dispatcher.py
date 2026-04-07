from __future__ import annotations

import json
import time
import unittest

from hik_alarm_monitor import AlarmDispatcher


class DispatcherTests(unittest.TestCase):
    def test_assigns_alarm_to_free_post(self) -> None:
        published = []
        dispatcher = AlarmDispatcher(
            camera_username="admin",
            camera_password="secret",
            ack_timeout_sec=10.0,
            task_publisher=published.append,
        )

        dispatcher.handle_message(
            "hikvision/post/post-01/status",
            json.dumps(
                {
                    "post_id": "post-01",
                    "status": "free",
                    "regions": ["region-a"],
                    "timestamp": "2026-04-06T12:00:00",
                }
            ).encode("utf-8"),
        )
        dispatcher.handle_message(
            "hikvision/demo/region-a/camera/cam-1/alarm",
            json.dumps(
                {
                    "event_id": "event-1",
                    "camera_id": "cam-1",
                    "ip": "192.168.1.87",
                    "port": 8000,
                    "channel": 1,
                    "alarm_type": "intrusion",
                    "received_at": "2026-04-06T12:00:01",
                }
            ).encode("utf-8"),
        )

        self.assertEqual(len(published), 1)
        self.assertEqual(published[0].topic, "hikvision/post/post-01/task")
        self.assertEqual(published[0].payload["event_id"], "event-1")
        self.assertEqual(published[0].payload["username"], "admin")
        self.assertEqual(published[0].payload["password"], "secret")

    def test_queues_alarm_until_post_becomes_free(self) -> None:
        published = []
        dispatcher = AlarmDispatcher(
            camera_username="admin",
            camera_password="secret",
            ack_timeout_sec=10.0,
            task_publisher=published.append,
        )

        dispatcher.handle_message(
            "hikvision/demo/region-a/camera/cam-1/alarm",
            json.dumps(
                {
                    "event_id": "event-1",
                    "camera_id": "cam-1",
                    "ip": "192.168.1.87",
                    "port": 8000,
                    "channel": 1,
                    "alarm_type": "motion_detection",
                    "received_at": "2026-04-06T12:00:01",
                }
            ).encode("utf-8"),
        )
        self.assertEqual(published, [])

        dispatcher.handle_message(
            "hikvision/post/post-01/status",
            json.dumps(
                {
                    "post_id": "post-01",
                    "status": "free",
                    "regions": ["region-a"],
                    "timestamp": "2026-04-06T12:00:02",
                }
            ).encode("utf-8"),
        )

        self.assertEqual(len(published), 1)
        self.assertEqual(published[0].topic, "hikvision/post/post-01/task")

    def test_reassigns_task_after_ack_timeout(self) -> None:
        published = []
        dispatcher = AlarmDispatcher(
            camera_username="admin",
            camera_password="secret",
            ack_timeout_sec=0.01,
            task_publisher=published.append,
        )

        for post_id in ("post-01", "post-02"):
            dispatcher.handle_message(
                f"hikvision/post/{post_id}/status",
                json.dumps(
                    {
                        "post_id": post_id,
                        "status": "free",
                        "regions": ["region-a"],
                        "timestamp": "2026-04-06T12:00:00",
                    }
                ).encode("utf-8"),
            )

        dispatcher.handle_message(
            "hikvision/demo/region-a/camera/cam-1/alarm",
            json.dumps(
                {
                    "event_id": "event-1",
                    "camera_id": "cam-1",
                    "ip": "192.168.1.87",
                    "port": 8000,
                    "channel": 1,
                    "alarm_type": "intrusion",
                    "received_at": "2026-04-06T12:00:01",
                }
            ).encode("utf-8"),
        )

        first_post = published[-1].topic
        time.sleep(0.02)
        dispatcher.tick()

        self.assertEqual(len(published), 2)
        self.assertNotEqual(published[-1].topic, first_post)
        self.assertEqual(published[-1].topic, "hikvision/post/post-02/task")


if __name__ == "__main__":
    unittest.main()
