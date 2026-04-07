from __future__ import annotations

import json
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from .models import DispatcherTask, PostStatus, PublishedTask, TaskAck

logger = logging.getLogger(__name__)


def _parse_timestamp(value: str | None) -> datetime:
    if not value:
        return datetime.now()
    return datetime.fromisoformat(value)


@dataclass
class _QueuedTask:
    task: DispatcherTask
    excluded_post_ids: set[str] = field(default_factory=set)


@dataclass
class _PostState:
    post_id: str
    status: str
    regions: list[str]
    timestamp: datetime
    current_task_id: str | None = None


@dataclass
class _Assignment:
    queued_task: _QueuedTask
    post_id: str
    deadline_monotonic: float | None
    acked: bool = False


class AlarmDispatcher:
    def __init__(
        self,
        *,
        camera_username: str,
        camera_password: str,
        ack_timeout_sec: float,
        task_publisher: Callable[[PublishedTask], None],
    ) -> None:
        self._camera_username = camera_username
        self._camera_password = camera_password
        self._ack_timeout_sec = ack_timeout_sec
        self._task_publisher = task_publisher
        self._posts: dict[str, _PostState] = {}
        self._camera_status: dict[str, str] = {}
        self._queue: deque[_QueuedTask] = deque()
        self._assignments: dict[str, _Assignment] = {}

    def handle_message(self, topic: str, payload: bytes) -> None:
        data = json.loads(payload.decode("utf-8"))
        parts = topic.split("/")

        if len(parts) == 6 and parts[0] == "hikvision" and parts[-1] == "alarm":
            self._handle_alarm(parts, data)
            return

        if len(parts) == 6 and parts[0] == "hikvision" and parts[-1] == "status":
            self._camera_status[str(data["camera_id"])] = str(data["status"])
            return

        if len(parts) == 4 and parts[0] == "hikvision" and parts[1] == "post" and parts[-1] == "status":
            self._handle_post_status(
                PostStatus(
                    post_id=str(data["post_id"]),
                    status=str(data["status"]),
                    regions=[str(item) for item in data.get("regions", [])],
                    timestamp=_parse_timestamp(data.get("timestamp")),
                )
            )
            return

        if len(parts) == 4 and parts[0] == "hikvision" and parts[1] == "post" and parts[-1] == "ack":
            self._handle_ack(
                TaskAck(
                    task_id=str(data["task_id"]),
                    post_id=str(data["post_id"]),
                    status=str(data["status"]),
                    timestamp=_parse_timestamp(data.get("timestamp")),
                )
            )

    def tick(self) -> None:
        now = time.monotonic()
        expired_task_ids = [
            task_id
            for task_id, assignment in self._assignments.items()
            if not assignment.acked and assignment.deadline_monotonic is not None and assignment.deadline_monotonic <= now
        ]
        for task_id in expired_task_ids:
            assignment = self._assignments.pop(task_id)
            post = self._posts.get(assignment.post_id)
            if post is not None and post.current_task_id == task_id:
                post.current_task_id = None
                post.status = "free"
            assignment.queued_task.excluded_post_ids.add(assignment.post_id)
            logger.warning("Task %s ack timeout on post %s", task_id, assignment.post_id)
            self._queue.appendleft(assignment.queued_task)

        self._assign_from_queue()

    def _handle_alarm(self, topic_parts: list[str], data: dict) -> None:
        region = topic_parts[2]
        task = DispatcherTask(
            task_id=str(uuid.uuid4()),
            event_id=str(data["event_id"]),
            camera_id=str(data["camera_id"]),
            ip=str(data["ip"]),
            port=int(data["port"]),
            channel=int(data["channel"]) if data.get("channel") is not None else None,
            alarm_type=str(data["alarm_type"]) if data.get("alarm_type") is not None else None,
            received_at=_parse_timestamp(data.get("received_at")),
            username=self._camera_username,
            password=self._camera_password,
            region=region,
        )
        self._queue.append(_QueuedTask(task=task))
        self._assign_from_queue()

    def _handle_post_status(self, message: PostStatus) -> None:
        post = self._posts.get(message.post_id)
        if post is None:
            post = _PostState(
                post_id=message.post_id,
                status=message.status,
                regions=list(message.regions),
                timestamp=message.timestamp,
            )
            self._posts[message.post_id] = post
        else:
            post.status = message.status
            post.regions = list(message.regions)
            post.timestamp = message.timestamp

        if message.status == "offline" and post.current_task_id:
            self._requeue_assignment(post.current_task_id, post.post_id)
            post.current_task_id = None
        elif message.status == "free" and post.current_task_id is None:
            self._assign_from_queue()

    def _handle_ack(self, message: TaskAck) -> None:
        assignment = self._assignments.get(message.task_id)
        if assignment is None or assignment.post_id != message.post_id:
            return

        post = self._posts.get(message.post_id)

        if message.status == "accepted":
            assignment.acked = True
            assignment.deadline_monotonic = None
            if post is not None:
                post.status = "busy"
            return

        self._assignments.pop(message.task_id, None)
        if post is not None:
            post.current_task_id = None
            if message.status in {"done", "rejected"}:
                post.status = "free"
        if message.status == "rejected":
            assignment.queued_task.excluded_post_ids.add(message.post_id)
            self._queue.appendleft(assignment.queued_task)
        self._assign_from_queue()

    def _assign_from_queue(self) -> None:
        if not self._queue:
            return

        for _ in range(len(self._queue)):
            queued_task = self._queue.popleft()
            post = self._select_post_for_task(queued_task)
            if post is None:
                self._queue.append(queued_task)
                continue
            self._assign_task(post, queued_task)

    def _select_post_for_task(self, queued_task: _QueuedTask) -> _PostState | None:
        matching_posts = [
            post
            for post in self._posts.values()
            if post.status == "free" and post.current_task_id is None and queued_task.task.region in post.regions
        ]
        if not matching_posts:
            return None

        available_posts = [post for post in matching_posts if post.post_id not in queued_task.excluded_post_ids]
        candidates = available_posts or matching_posts
        return sorted(candidates, key=lambda item: item.post_id)[0]

    def _assign_task(self, post: _PostState, queued_task: _QueuedTask) -> None:
        task = queued_task.task
        post.current_task_id = task.task_id
        post.status = "busy"
        assignment = _Assignment(
            queued_task=queued_task,
            post_id=post.post_id,
            deadline_monotonic=time.monotonic() + self._ack_timeout_sec,
        )
        self._assignments[task.task_id] = assignment
        message = PublishedTask(
            topic=f"hikvision/post/{post.post_id}/task",
            payload={
                "task_id": task.task_id,
                "event_id": task.event_id,
                "camera_id": task.camera_id,
                "ip": task.ip,
                "port": task.port,
                "channel": task.channel,
                "alarm_type": task.alarm_type,
                "received_at": task.received_at.isoformat(),
                "username": task.username,
                "password": task.password,
            },
        )
        self._task_publisher(message)
        logger.info("Task %s assigned to post %s", task.task_id, post.post_id)

    def _requeue_assignment(self, task_id: str, post_id: str) -> None:
        assignment = self._assignments.pop(task_id, None)
        if assignment is None:
            return
        assignment.queued_task.excluded_post_ids.add(post_id)
        self._queue.appendleft(assignment.queued_task)
