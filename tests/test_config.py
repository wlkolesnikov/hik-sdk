from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from hik_alarm_monitor.config import load_app_config


class ConfigTests(unittest.TestCase):
    def test_load_watchdog_config_from_env(self) -> None:
        with patch.dict(
            os.environ,
            {
                "CAMERA_WATCHDOG_INTERVAL_SEC": "5",
                "CAMERA_WATCHDOG_FAILURE_THRESHOLD": "4",
                "CAMERA_RECONNECT_INTERVAL_SEC": "12",
                "DISPATCHER_ACK_TIMEOUT_SEC": "8",
                "POST_ID": "post-77",
                "POST_REGIONS": "region-a, region-b",
                "POST_AUTO_DONE_SEC": "6",
                "PREVIEW_CHANNEL": "2",
                "PREVIEW_STREAM": "sub",
                "PREVIEW_LINK_MODE": "4",
                "PREVIEW_WINDOW_WIDTH": "1024",
                "PREVIEW_WINDOW_HEIGHT": "576",
            },
            clear=False,
        ):
            config = load_app_config()

        self.assertEqual(config.watchdog.interval_sec, 5.0)
        self.assertEqual(config.watchdog.failure_threshold, 4)
        self.assertEqual(config.watchdog.reconnect_interval_sec, 12.0)
        self.assertEqual(config.dispatcher.ack_timeout_sec, 8.0)
        self.assertEqual(config.post_client.post_id, "post-77")
        self.assertEqual(config.post_client.regions, ["region-a", "region-b"])
        self.assertEqual(config.post_client.auto_done_sec, 6.0)
        self.assertEqual(config.preview.channel, 2)
        self.assertEqual(config.preview.stream_type, 1)
        self.assertEqual(config.preview.link_mode, 4)
        self.assertEqual(config.preview.window_width, 1024)
        self.assertEqual(config.preview.window_height, 576)


if __name__ == "__main__":
    unittest.main()
