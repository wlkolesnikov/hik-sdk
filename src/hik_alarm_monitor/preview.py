from __future__ import annotations

import logging
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import GLib, GdkX11, Gtk

from .bindings import HikvisionPreviewClient

logger = logging.getLogger(__name__)


class PreviewWindow(Gtk.Window):
    def __init__(self, config: Any) -> None:
        super().__init__(title=f"Hikvision Preview: {config.camera.camera_id}")
        self._config = config
        self._client = HikvisionPreviewClient()
        self._preview_started = False
        self._startup_error: Exception | None = None
        self._resize_refresh_source_id: int | None = None
        self._last_allocation: tuple[int, int] | None = None

        self.set_default_size(config.preview.window_width, config.preview.window_height)
        self.connect("destroy", self._on_destroy)

        self._drawing_area = Gtk.DrawingArea()
        self._drawing_area.connect("realize", self._on_realize)
        self._drawing_area.connect("size-allocate", self._on_size_allocate)
        self.add(self._drawing_area)

    def start(self) -> None:
        user_id = self._client.connect(self._config.camera.device)
        logger.info("Preview connected. user_id=%s", user_id)
        self.show_all()

    def _on_realize(self, widget: Gtk.DrawingArea) -> None:
        try:
            if self._preview_started:
                return
            gdk_window = widget.get_window()
            if gdk_window is None:
                raise RuntimeError("GTK drawing area is not realized")
            hwnd = int(gdk_window.get_xid())
            handle = self._client.start_preview(
                channel=self._config.preview.channel,
                hwnd=hwnd,
                stream_type=self._config.preview.stream_type,
                link_mode=self._config.preview.link_mode,
                blocked=True,
            )
            self._preview_started = True
            logger.info("Preview started. handle=%s hwnd=%s", handle, hwnd)
            print(f"Preview started. handle={handle}, hwnd={hwnd}", flush=True)
        except Exception as exc:
            logger.exception("Failed to start SDK preview")
            self._startup_error = exc
            self.destroy()

    def _on_size_allocate(self, _widget: Gtk.DrawingArea, allocation) -> None:
        size = (int(allocation.width), int(allocation.height))
        if size[0] <= 0 or size[1] <= 0:
            return
        if size == self._last_allocation:
            return
        self._last_allocation = size
        if not self._preview_started:
            return
        if self._resize_refresh_source_id is not None:
            GLib.source_remove(self._resize_refresh_source_id)
        # Give GTK/X11 a moment to apply the new geometry before asking SDK to redraw.
        self._resize_refresh_source_id = GLib.timeout_add(30, self._refresh_preview_after_resize)

    def _refresh_preview_after_resize(self) -> bool:
        self._resize_refresh_source_id = None
        if not self._preview_started:
            return False
        gdk_window = self._drawing_area.get_window()
        if gdk_window is None:
            return False
        hwnd = int(gdk_window.get_xid())
        try:
            self._client.refresh_preview(hwnd=hwnd)
            logger.debug("Preview resized. hwnd=%s size=%s", hwnd, self._last_allocation)
        except Exception:
            logger.exception("Failed to refresh SDK preview after resize")
        return False

    def _on_destroy(self, *_args) -> None:
        try:
            if self._resize_refresh_source_id is not None:
                GLib.source_remove(self._resize_refresh_source_id)
                self._resize_refresh_source_id = None
            self._client.close()
        finally:
            if Gtk.main_level() > 0:
                Gtk.main_quit()


def run_preview(config: Any) -> None:
    window = PreviewWindow(config)
    try:
        window.start()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if window._startup_error is not None:
            raise window._startup_error
        print("GTK preview window is running. Close the window to stop.", flush=True)
        Gtk.main()
    finally:
        if window.get_visible():
            window.destroy()
