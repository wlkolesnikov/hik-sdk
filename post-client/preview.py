from __future__ import annotations

from datetime import datetime
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from post_client import PostClientController


class CameraCard(Gtk.Frame):
    def __init__(self) -> None:
        super().__init__()
        self.set_shadow_type(Gtk.ShadowType.IN)

        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        container.set_border_width(10)
        self.add(container)

        self._preview_placeholder = Gtk.Label(label="Live preview: pending")
        self._preview_placeholder.set_size_request(220, 140)
        self._preview_placeholder.set_hexpand(True)
        self._preview_placeholder.set_vexpand(True)
        self._preview_placeholder.set_xalign(0.0)
        container.pack_start(self._preview_placeholder, True, True, 0)

        self._camera_label = Gtk.Label(xalign=0.0)
        self._alarm_label = Gtk.Label(xalign=0.0)
        self._task_label = Gtk.Label(xalign=0.0)
        self._received_label = Gtk.Label(xalign=0.0)

        for label in (
            self._camera_label,
            self._alarm_label,
            self._task_label,
            self._received_label,
        ):
            label.set_selectable(True)
            container.pack_start(label, False, False, 0)

    def update(self, camera: dict[str, Any]) -> None:
        received_at = datetime.fromisoformat(camera["received_at"]).strftime("%Y-%m-%d %H:%M:%S")
        self._camera_label.set_text(f"Camera: {camera['camera_id']}")
        self._alarm_label.set_text(f"Alarm: {camera['alarm_type'] or 'unknown'}")
        self._task_label.set_text(f"Task: {camera['task_id']} | active alarms: {camera['task_count']}")
        self._received_label.set_text(f"Received: {received_at}")


class PostClientWindow(Gtk.Window):
    def __init__(self, config: Any) -> None:
        super().__init__(title=f"post-client: {config.post_client.post_id}")
        self._config = config
        self._controller = PostClientController(config)
        self._refresh_source_id: int | None = None
        self._camera_cards: list[CameraCard] = []
        self._empty_label: Gtk.Label | None = None

        self.set_default_size(config.post_client.window_width, config.post_client.window_height)
        self.connect("destroy", self._on_destroy)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_border_width(12)
        self.add(root)

        self._title_label = Gtk.Label(xalign=0.0)
        self._summary_label = Gtk.Label(xalign=0.0)
        self._summary_label.set_selectable(True)
        root.pack_start(self._title_label, False, False, 0)
        root.pack_start(self._summary_label, False, False, 0)

        self._grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        self._grid.set_hexpand(True)
        self._grid.set_vexpand(True)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self._grid)
        root.pack_start(scroller, True, True, 0)

    def start(self) -> None:
        self._controller.start()
        self._refresh_view()
        self.show_all()
        self._refresh_source_id = GLib.timeout_add(
            self._config.post_client.ui_refresh_ms,
            self._on_refresh_tick,
        )

    def _on_refresh_tick(self) -> bool:
        if self._controller.step():
            self._refresh_view()
        return True

    def _refresh_view(self) -> None:
        snapshot = self._controller.snapshot()
        self._title_label.set_text(
            f"Post: {self._config.post_client.post_id} | regions: {', '.join(self._config.post_client.regions)}"
        )
        self._summary_label.set_text(
            "Status: {status} | active cameras: {active} | queued tasks: {queued} | grid: {grid}x{grid}".format(
                status=snapshot["status"],
                active=snapshot["active_cameras"],
                queued=snapshot["queued_tasks"],
                grid=max(1, snapshot["grid_side"]),
            )
        )
        self._rebuild_grid(snapshot["cameras"], max(1, snapshot["grid_side"]))

    def _rebuild_grid(self, cameras: list[dict[str, Any]], columns: int) -> None:
        for child in list(self._grid.get_children()):
            self._grid.remove(child)
        self._camera_cards = []
        self._empty_label = None

        if not cameras:
            self._empty_label = Gtk.Label(label="Нет активных камер. Ожидание задач тревоги.")
            self._empty_label.set_xalign(0.0)
            self._grid.attach(self._empty_label, 0, 0, 1, 1)
            self._grid.show_all()
            return

        for index, camera in enumerate(cameras):
            row = index // columns
            column = index % columns
            card = CameraCard()
            card.update(camera)
            self._camera_cards.append(card)
            self._grid.attach(card, column, row, 1, 1)

        self._grid.show_all()

    def _on_destroy(self, *_args) -> None:
        try:
            if self._refresh_source_id is not None:
                GLib.source_remove(self._refresh_source_id)
                self._refresh_source_id = None
            self._controller.stop()
        finally:
            if Gtk.main_level() > 0:
                Gtk.main_quit()


def run_post_client_gtk(config: Any) -> None:
    window = PostClientWindow(config)
    try:
        window.start()
        Gtk.main()
    finally:
        if window.get_visible():
            window.destroy()
