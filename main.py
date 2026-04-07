from __future__ import annotations

import logging
import queue
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from hik_alarm_monitor import (
    AlarmDispatcher,
    CameraStatus,
    HikvisionAlarmClient,
    MQTTIncomingMessage,
    SDKCallError,
    load_app_config,
    run_post_client,
    run_preview,
)
from hik_alarm_monitor.mqtt_bus import (
    MQTTAlarmPublisher,
    build_alarm_publication,
    build_camera_status_publication,
)

logger = logging.getLogger(__name__)


def print_event(event) -> None:
    source_ip = event.source.device_ip if event.source else "unknown"
    print("", flush=True)
    print("=== ALARM ===", flush=True)
    print(f"command: {event.command_name}", flush=True)
    print(f"alarm_type: {event.alarm_type_name or event.alarm_type}", flush=True)
    print(f"device_ip: {source_ip}", flush=True)
    print(f"time: {event.event_time}", flush=True)
    print(f"details: {event.details}", flush=True)


def publish_camera_status(
    publisher: MQTTAlarmPublisher | None,
    config: Any,
    *,
    status: str,
    reason: str | None = None,
) -> None:
    if publisher is None:
        return
    try:
        message = build_camera_status_publication(
            CameraStatus(
                camera_id=config.camera.camera_id,
                ip=config.camera.device.host,
                status=status,
                timestamp=datetime.now(),
                reason=reason,
            ),
            config.camera,
        )
        publisher.publish_status(message)
        print("", flush=True)
        print("=== STATUS PUBLISHED ===", flush=True)
        print(f"topic: {message.topic}", flush=True)
        print(f"payload: {message.payload}", flush=True)
    except Exception:
        logger.exception("Failed to publish camera status to MQTT")


def run_pusher(config: Any) -> None:
    client = HikvisionAlarmClient()
    publisher: MQTTAlarmPublisher | None = None
    camera_connected = False
    alarm_armed = False
    last_status_signature: tuple[str, str | None] | None = None
    watchdog_failures = 0
    next_watchdog_at = 0.0
    next_reconnect_at = 0.0

    if config.mode == "mqtt":
        publisher = MQTTAlarmPublisher(config.mqtt)
    elif config.mode != "console":
        raise RuntimeError("APP_MODE must be 'console', 'mqtt', 'dispatcher', 'post-client' or 'preview'")

    def set_camera_status(status: str, reason: str | None = None) -> None:
        nonlocal last_status_signature
        signature = (status, reason)
        if signature == last_status_signature:
            return
        publish_camera_status(publisher, config, status=status, reason=reason)
        last_status_signature = signature

    def drop_camera(reason: str) -> None:
        nonlocal camera_connected, alarm_armed, watchdog_failures, next_reconnect_at
        if camera_connected or last_status_signature != ("offline", reason):
            set_camera_status("offline", reason)
        client.close()
        camera_connected = False
        alarm_armed = False
        watchdog_failures = 0
        next_reconnect_at = time.monotonic() + config.watchdog.reconnect_interval_sec
        print(
            f"Camera disconnected. Reconnect in {config.watchdog.reconnect_interval_sec:.1f}s.",
            flush=True,
        )

    try:
        if publisher is not None:
            publisher.connect()
            print(f"Connected to MQTT {config.mqtt.host}:{config.mqtt.port}", flush=True)

        while True:
            if not camera_connected:
                remaining = next_reconnect_at - time.monotonic()
                if remaining > 0:
                    time.sleep(min(1.0, remaining))
                    continue
                try:
                    user_id = client.connect(config.camera.device)
                    camera_connected = True
                    print(f"Connected. user_id={user_id}", flush=True)
                    set_camera_status("online")

                    alarm_handle = client.arm()
                    alarm_armed = True
                    print(f"Alarm channel opened. handle={alarm_handle}", flush=True)
                    print("Waiting for alarms. Press Ctrl+C to stop.", flush=True)

                    watchdog_failures = 0
                    next_watchdog_at = time.monotonic() + config.watchdog.interval_sec
                except SDKCallError as exc:
                    reason = "login_failed" if not camera_connected else f"sdk_error_{exc.error_code}"
                    drop_camera(reason)
                continue

            timeout = max(0.1, next_watchdog_at - time.monotonic())

            try:
                event = client.next_event(timeout=timeout)
                print_event(event)
                if publisher is not None:
                    message = build_alarm_publication(event, config.camera)
                    try:
                        publisher.publish_alarm(message)
                        print("", flush=True)
                        print("=== PUBLISHED ===", flush=True)
                        print(f"topic: {message.topic}", flush=True)
                        print(f"payload: {message.payload}", flush=True)
                    except Exception:
                        logger.exception("Failed to publish alarm to MQTT")
            except queue.Empty:
                pass
            except SDKCallError as exc:
                drop_camera(f"sdk_error_{exc.error_code}")
                logger.warning("Camera SDK call failed with error %d", exc.error_code)
                continue
            except Exception:
                drop_camera("connection_lost")
                logger.exception("Camera loop failed")
                continue

            if time.monotonic() < next_watchdog_at:
                continue

            try:
                device_status = client.get_work_state()
                if device_status != 0:
                    logger.warning("Camera work state is not normal: %d", device_status)
                watchdog_failures = 0
                next_watchdog_at = time.monotonic() + config.watchdog.interval_sec
            except SDKCallError as exc:
                watchdog_failures += 1
                next_watchdog_at = time.monotonic() + config.watchdog.interval_sec
                logger.warning(
                    "Camera watchdog failed %d/%d with HCNetSDK error %d",
                    watchdog_failures,
                    config.watchdog.failure_threshold,
                    exc.error_code,
                )
                if watchdog_failures >= config.watchdog.failure_threshold:
                    drop_camera(f"sdk_error_{exc.error_code}")
    except KeyboardInterrupt:
        if publisher is not None:
            set_camera_status("offline", "shutdown")
        print("", flush=True)
        print("Stopped by user.", flush=True)
    finally:
        if camera_connected or alarm_armed:
            client.close()
        if publisher is not None:
            publisher.disconnect()
        print("Connection closed.", flush=True)


def run_dispatcher(config: Any) -> None:
    bus = MQTTAlarmPublisher(config.mqtt)
    incoming_messages: queue.Queue[MQTTIncomingMessage] = queue.Queue()

    def publish_task(message) -> None:
        bus.publish_task(message)
        print("", flush=True)
        print("=== TASK PUBLISHED ===", flush=True)
        print(f"topic: {message.topic}", flush=True)
        print(f"payload: {message.payload}", flush=True)

    dispatcher = AlarmDispatcher(
        camera_username=config.camera.device.username,
        camera_password=config.camera.device.password,
        ack_timeout_sec=config.dispatcher.ack_timeout_sec,
        task_publisher=publish_task,
    )

    try:
        bus.set_message_handler(incoming_messages.put)
        bus.connect()
        print(f"Connected to MQTT {config.mqtt.host}:{config.mqtt.port}", flush=True)
        for topic in (
            "hikvision/+/+/+/+/alarm",
            "hikvision/+/+/+/+/status",
            "hikvision/post/+/status",
            "hikvision/post/+/ack",
        ):
            bus.subscribe(topic)
            print(f"Subscribed: {topic}", flush=True)
        print("Dispatcher is waiting for MQTT messages. Press Ctrl+C to stop.", flush=True)

        while True:
            try:
                incoming = incoming_messages.get(timeout=1.0)
                dispatcher.handle_message(incoming.topic, incoming.payload)
            except queue.Empty:
                pass
            dispatcher.tick()
    except KeyboardInterrupt:
        print("", flush=True)
        print("Stopped by user.", flush=True)
    finally:
        bus.disconnect()
        print("Connection closed.", flush=True)


def main() -> None:
    config = load_app_config()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if config.mode == "dispatcher":
        run_dispatcher(config)
        return
    if config.mode == "post-client":
        run_post_client(config)
        return
    if config.mode == "preview":
        run_preview(config)
        return

    run_pusher(config)


if __name__ == "__main__":
    main()
