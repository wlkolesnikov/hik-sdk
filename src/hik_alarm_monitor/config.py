from __future__ import annotations

import os
from dataclasses import dataclass

from .models import AlarmPublishConfig, ConnectionParams, MQTTConfig


PREVIEW_STREAM_ALIASES = {
    "main": 0,
    "sub": 1,
    "third": 2,
    "fourth": 3,
    "fifth": 4,
    "sixth": 5,
}


@dataclass(frozen=True)
class WatchdogConfig:
    interval_sec: float = 10.0
    failure_threshold: int = 3
    reconnect_interval_sec: float = 10.0


@dataclass(frozen=True)
class DispatcherConfig:
    ack_timeout_sec: float = 10.0


@dataclass(frozen=True)
class PostClientConfig:
    post_id: str
    regions: list[str]
    auto_done_sec: float = 5.0


@dataclass(frozen=True)
class PreviewConfig:
    channel: int = 1
    stream_type: int = 0
    link_mode: int = 0
    window_width: int = 1280
    window_height: int = 720


@dataclass(frozen=True)
class AppConfig:
    mode: str
    camera: AlarmPublishConfig
    mqtt: MQTTConfig
    watchdog: WatchdogConfig
    dispatcher: DispatcherConfig
    post_client: PostClientConfig
    preview: PreviewConfig
    log_level: str = "INFO"


def _load_preview_stream_type() -> int:
    stream_name = os.environ.get("PREVIEW_STREAM")
    if stream_name:
        key = stream_name.strip().lower()
        if key not in PREVIEW_STREAM_ALIASES:
            allowed = ", ".join(PREVIEW_STREAM_ALIASES)
            raise RuntimeError(f"PREVIEW_STREAM must be one of: {allowed}")
        return PREVIEW_STREAM_ALIASES[key]
    return max(0, int(os.environ.get("PREVIEW_STREAM_TYPE", "0")))


def load_app_config() -> AppConfig:
    device = ConnectionParams(
        host=os.environ.get("CAMERA_HOST", "192.168.1.87"),
        port=int(os.environ.get("CAMERA_PORT", "8000")),
        username=os.environ.get("CAMERA_USERNAME", "admin"),
        password=os.environ.get("CAMERA_PASSWORD", "Aa123456!"),
    )
    camera = AlarmPublishConfig(
        macro=os.environ.get("CAMERA_MACRO", "demo"),
        region=os.environ.get("CAMERA_REGION", "region-a"),
        object_name=os.environ.get("CAMERA_OBJECT", "camera"),
        camera_id=os.environ.get("CAMERA_ID", "cam-192-168-1-87"),
        device=device,
    )
    mqtt = MQTTConfig(
        host=os.environ.get("MQTT_HOST", "localhost"),
        port=int(os.environ.get("MQTT_PORT", "1883")),
        username=os.environ.get("MQTT_USERNAME") or None,
        password=os.environ.get("MQTT_PASSWORD") or None,
        client_id=os.environ.get("MQTT_CLIENT_ID", "hikvision-alarm-pusher"),
    )
    watchdog = WatchdogConfig(
        interval_sec=max(0.1, float(os.environ.get("CAMERA_WATCHDOG_INTERVAL_SEC", "10"))),
        failure_threshold=max(1, int(os.environ.get("CAMERA_WATCHDOG_FAILURE_THRESHOLD", "3"))),
        reconnect_interval_sec=max(0.1, float(os.environ.get("CAMERA_RECONNECT_INTERVAL_SEC", "10"))),
    )
    dispatcher = DispatcherConfig(
        ack_timeout_sec=max(0.1, float(os.environ.get("DISPATCHER_ACK_TIMEOUT_SEC", "10"))),
    )
    post_client = PostClientConfig(
        post_id=os.environ.get("POST_ID", "post-01"),
        regions=[
            item.strip()
            for item in os.environ.get("POST_REGIONS", camera.region).split(",")
            if item.strip()
        ],
        auto_done_sec=max(0.1, float(os.environ.get("POST_AUTO_DONE_SEC", "5"))),
    )
    preview = PreviewConfig(
        channel=max(1, int(os.environ.get("PREVIEW_CHANNEL", "1"))),
        stream_type=_load_preview_stream_type(),
        link_mode=max(0, int(os.environ.get("PREVIEW_LINK_MODE", "0"))),
        window_width=max(320, int(os.environ.get("PREVIEW_WINDOW_WIDTH", "1280"))),
        window_height=max(240, int(os.environ.get("PREVIEW_WINDOW_HEIGHT", "720"))),
    )
    return AppConfig(
        mode=os.environ.get("APP_MODE", "console").strip().lower(),
        camera=camera,
        mqtt=mqtt,
        watchdog=watchdog,
        dispatcher=dispatcher,
        post_client=post_client,
        preview=preview,
        log_level=os.environ.get("LOG_LEVEL", "INFO").strip().upper(),
    )
