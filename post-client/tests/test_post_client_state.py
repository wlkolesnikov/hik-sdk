from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from post_client import PostClientState
from models import TaskPayload


def make_task(task_id: str, camera_id: str) -> TaskPayload:
    return TaskPayload(
        task_id=task_id,
        event_id=f"event-{task_id}",
        camera_id=camera_id,
        ip="192.168.1.10",
        port=8000,
        channel=1,
        alarm_type="intrusion",
        received_at=datetime.fromisoformat("2026-04-07T12:00:00"),
        username="admin",
        password="secret",
    )


class PostClientStateTests(unittest.TestCase):
    def test_groups_multiple_tasks_for_same_camera_into_one_slot(self) -> None:
        state = PostClientState(auto_done_sec=5.0, max_cameras=36)

        state.receive_task(make_task("task-1", "cam-1"), now_monotonic=10.0)
        state.receive_task(make_task("task-2", "cam-1"), now_monotonic=11.0)

        self.assertEqual(state.active_camera_count(), 1)
        self.assertEqual(state.queued_task_count(), 0)
        self.assertEqual(state.snapshot()["cameras"][0]["task_count"], 2)

    def test_queues_new_camera_when_limit_is_reached(self) -> None:
        state = PostClientState(auto_done_sec=5.0, max_cameras=1)

        state.receive_task(make_task("task-1", "cam-1"), now_monotonic=10.0)
        state.receive_task(make_task("task-2", "cam-2"), now_monotonic=11.0)

        self.assertEqual(state.active_camera_count(), 1)
        self.assertEqual(state.queued_task_count(), 1)
        self.assertEqual(state.status(), "busy")

    def test_promotes_waiting_camera_after_active_task_finishes(self) -> None:
        state = PostClientState(auto_done_sec=5.0, max_cameras=1)

        state.receive_task(make_task("task-1", "cam-1"), now_monotonic=10.0)
        state.receive_task(make_task("task-2", "cam-2"), now_monotonic=11.0)

        completed = state.finish_due_tasks(now_monotonic=15.1)

        self.assertEqual([task.task_id for task in completed], ["task-1"])
        self.assertEqual(state.active_camera_count(), 1)
        self.assertEqual(state.queued_task_count(), 0)
        self.assertEqual(state.snapshot()["cameras"][0]["camera_id"], "cam-2")

    def test_duplicate_task_id_is_ignored(self) -> None:
        state = PostClientState(auto_done_sec=5.0, max_cameras=36)

        state.receive_task(make_task("task-1", "cam-1"), now_monotonic=10.0)
        changed = state.receive_task(make_task("task-1", "cam-1"), now_monotonic=10.5)

        self.assertFalse(changed)
        self.assertEqual(state.active_camera_count(), 1)
        self.assertEqual(state.snapshot()["cameras"][0]["task_count"], 1)

    def test_grid_side_grows_as_square(self) -> None:
        state = PostClientState(auto_done_sec=5.0, max_cameras=36)

        for index in range(5):
            state.receive_task(make_task(f"task-{index}", f"cam-{index}"), now_monotonic=10.0 + index)

        self.assertEqual(state.grid_side(), 3)


if __name__ == "__main__":
    unittest.main()
