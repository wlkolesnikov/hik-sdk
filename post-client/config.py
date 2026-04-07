from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class MQTTConfig:
    host: str
    port: int = 1883
    username: str | None = None
    password: str | None = None
    client_id: str = "post-client"
    keepalive: int = 60


@dataclass(frozen=True)
class PostClientConfig:
    post_id: str
    regions: list[str]
    auto_done_sec: float = 5.0
    max_cameras: int = 36
    poll_timeout_sec: float = 1.0
    ui_mode: str = "console"
    ui_refresh_ms: int = 100
    window_width: int = 1280
    window_height: int = 720


@dataclass(frozen=True)
class AppConfig:
    mqtt: MQTTConfig
    post_client: PostClientConfig
    log_level: str = "INFO"


def _load_ui_mode() -> str:
    ui_mode = os.environ.get("POST_UI_MODE", "console").strip().lower()
    if ui_mode not in {"console", "gtk"}:
        raise RuntimeError("POST_UI_MODE must be 'console' or 'gtk'")
    return ui_mode


def load_app_config() -> AppConfig:
    post_id = os.environ.get("POST_ID", "post-01").strip() or "post-01"
    regions = [
        item.strip()
        for item in os.environ.get("POST_REGIONS", "region-a").split(",")
        if item.strip()
    ]
    mqtt = MQTTConfig(
        host=os.environ.get("MQTT_HOST", "localhost"),
        port=max(1, int(os.environ.get("MQTT_PORT", "1883"))),
        username=os.environ.get("MQTT_USERNAME") or None,
        password=os.environ.get("MQTT_PASSWORD") or None,
        client_id=os.environ.get("MQTT_CLIENT_ID", f"post-client-{post_id}"),
        keepalive=max(5, int(os.environ.get("MQTT_KEEPALIVE", "60"))),
    )
    post_client = PostClientConfig(
        post_id=post_id,
        regions=regions,
        auto_done_sec=max(0.1, float(os.environ.get("POST_AUTO_DONE_SEC", "5"))),
        max_cameras=max(1, int(os.environ.get("POST_MAX_CAMERAS", "36"))),
        poll_timeout_sec=max(0.1, float(os.environ.get("POST_POLL_TIMEOUT_SEC", "1"))),
        ui_mode=_load_ui_mode(),
        ui_refresh_ms=max(16, int(os.environ.get("POST_UI_REFRESH_MS", "100"))),
        window_width=max(640, int(os.environ.get("POST_WINDOW_WIDTH", "1280"))),
        window_height=max(480, int(os.environ.get("POST_WINDOW_HEIGHT", "720"))),
    )
    return AppConfig(
        mqtt=mqtt,
        post_client=post_client,
        log_level=os.environ.get("LOG_LEVEL", "INFO").strip().upper(),
    )
