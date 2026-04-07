from __future__ import annotations

import ctypes
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hikvision_player.config import DEFAULT_LIB_DIR


logger = logging.getLogger(__name__)


class RECT(ctypes.Structure):
    _fields_ = [
        # Note: some Linux PlayCtrl builds use `long` in the RECT ABI.
        # Use c_long to match the working reference script in this repo.
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class PLAYM4_SYSTEM_TIME(ctypes.Structure):
    _fields_ = [
        ("dwYear", ctypes.c_uint32),
        ("dwMon", ctypes.c_uint32),
        ("dwDay", ctypes.c_uint32),
        ("dwHour", ctypes.c_uint32),
        ("dwMin", ctypes.c_uint32),
        ("dwSec", ctypes.c_uint32),
        ("dwMs", ctypes.c_uint32),
    ]


@dataclass(frozen=True)
class PictureSize:
    width: int
    height: int


class PlayCtrl:
    """
    Minimal wrapper around libPlayCtrl.so for hWnd-mode playback control.

    Important: does NOT allocate ports via PlayM4_GetPort (SDK owns the port).
    """

    def __init__(self, lib_dir: Path | None = None) -> None:
        base = Path(lib_dir or DEFAULT_LIB_DIR)
        lib_path = base / "libPlayCtrl.so"
        mode = getattr(ctypes, "RTLD_GLOBAL", 0) | getattr(ctypes, "RTLD_LAZY", 0)

        # Prefer using an already loaded PlayCtrl (SDK loads it in hWnd-mode).
        # This avoids relying on LD_LIBRARY_PATH being set at process start.
        self._lib = None
        try:
            global_lib = ctypes.CDLL(None)
            has_picture = hasattr(global_lib, "PlayM4_GetPictureSize")
            has_region = hasattr(global_lib, "PlayM4_SetDisplayRegion") or hasattr(global_lib, "PlayM4_SetDisplayRegionOnWnd")
            if has_picture and has_region:
                self._lib = global_lib
        except Exception:
            self._lib = None

        if self._lib is None:
            noload = int(getattr(os, "RTLD_NOLOAD", 0))
            for candidate in ("libPlayCtrl.so", str(lib_path)):
                try:
                    self._lib = ctypes.CDLL(candidate, mode=mode | noload)
                    break
                except OSError:
                    self._lib = None

        if self._lib is None:
            # Final fallback: try to load by absolute path. This requires LD_LIBRARY_PATH
            # to have been set before process start, or proper RUNPATH/RPATH in binaries.
            self._lib = ctypes.CDLL(str(lib_path), mode=mode)

        logger.info(
            "PlayCtrl loaded has_SetDisplayRegion=%s has_SetDisplayRegionOnWnd=%s has_RefreshPlay=%s has_GetSystemTime=%s",
            hasattr(self._lib, "PlayM4_SetDisplayRegion"),
            hasattr(self._lib, "PlayM4_SetDisplayRegionOnWnd"),
            hasattr(self._lib, "PlayM4_RefreshPlay"),
            hasattr(self._lib, "PlayM4_GetSystemTime"),
        )

        # int PlayM4_GetPictureSize(int nPort, int* pWidth, int* pHeight)
        self._lib.PlayM4_GetPictureSize.argtypes = [
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        ]
        self._lib.PlayM4_GetPictureSize.restype = ctypes.c_int

        # int PlayM4_SetDisplayRegionOnWnd(int nPort, RECT *pRect)
        if hasattr(self._lib, "PlayM4_SetDisplayRegionOnWnd"):
            self._lib.PlayM4_SetDisplayRegionOnWnd.argtypes = [ctypes.c_int, ctypes.POINTER(RECT)]
            self._lib.PlayM4_SetDisplayRegionOnWnd.restype = ctypes.c_int

        # int PlayM4_SetDisplayRegion(int nPort, unsigned int nRegionNum, RECT *pSrcRect,
        #                             void* hDestWnd, int bEnable)
        if hasattr(self._lib, "PlayM4_SetDisplayRegion"):
            self._lib.PlayM4_SetDisplayRegion.argtypes = [
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.POINTER(RECT),
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            self._lib.PlayM4_SetDisplayRegion.restype = ctypes.c_int

        # int PlayM4_RefreshPlay(int nPort)
        if hasattr(self._lib, "PlayM4_RefreshPlay"):
            self._lib.PlayM4_RefreshPlay.argtypes = [ctypes.c_int]
            self._lib.PlayM4_RefreshPlay.restype = ctypes.c_int

        # int PlayM4_GetSystemTime(int nPort, PLAYM4_SYSTEM_TIME *pstSystemTime)
        if hasattr(self._lib, "PlayM4_GetSystemTime"):
            self._lib.PlayM4_GetSystemTime.argtypes = [ctypes.c_int, ctypes.POINTER(PLAYM4_SYSTEM_TIME)]
            self._lib.PlayM4_GetSystemTime.restype = ctypes.c_int

        # unsigned int PlayM4_GetLastError(int nPort)
        if hasattr(self._lib, "PlayM4_GetLastError"):
            self._lib.PlayM4_GetLastError.argtypes = [ctypes.c_int]
            self._lib.PlayM4_GetLastError.restype = ctypes.c_uint32

    def get_picture_size(self, port: int) -> PictureSize | None:
        width = ctypes.c_int(0)
        height = ctypes.c_int(0)
        try:
            ret = int(self._lib.PlayM4_GetPictureSize(int(port), ctypes.byref(width), ctypes.byref(height)))
        except Exception:
            return None
        if ret != 1 or width.value <= 0 or height.value <= 0:
            return None
        return PictureSize(int(width.value), int(height.value))

    def find_active_port(self, *, first: int = 0, last: int = 4) -> int | None:
        for port in range(int(first), int(last) + 1):
            size = self.get_picture_size(port)
            if size is not None and size.width > 0:
                return port
            # Some builds start returning system time earlier than picture size.
            if self.get_system_time(port) is not None:
                return port
        return None

    def set_display_region(self, port: int, *, rect: RECT | None, hwnd: int, enable: bool) -> bool:
        """
        Apply (or reset) digital zoom.

        Prefers PlayM4_SetDisplayRegionOnWnd (works reliably in hWnd-mode on Linux).
        Falls back to PlayM4_SetDisplayRegion when OnWnd is unavailable.
        """
        if hasattr(self._lib, "PlayM4_SetDisplayRegionOnWnd"):
            rect_to_apply: RECT | None = rect
            if not enable or rect is None:
                # Best-effort reset for OnWnd: try NULL first, then full frame rect.
                try:
                    ret = int(self._lib.PlayM4_SetDisplayRegionOnWnd(int(port), None))
                except Exception:
                    ret = 0
                if ret == 1:
                    return True
                size = self.get_picture_size(port)
                if size is None:
                    return False
                rect_to_apply = RECT(left=0, top=0, right=int(size.width), bottom=int(size.height))

            try:
                ret = int(self._lib.PlayM4_SetDisplayRegionOnWnd(int(port), ctypes.byref(rect_to_apply)))
            except Exception as exc:
                logger.debug("PlayM4_SetDisplayRegionOnWnd failed: %s", exc)
                ret = 0
            if ret == 1:
                return True

        if not hasattr(self._lib, "PlayM4_SetDisplayRegion"):
            return False
        if hwnd <= 0:
            return False
        rect_ptr = ctypes.byref(rect) if rect is not None else None
        try:
            ret = int(
                self._lib.PlayM4_SetDisplayRegion(
                    int(port),
                    ctypes.c_uint(0),
                    rect_ptr,
                    ctypes.c_void_p(int(hwnd)),
                    ctypes.c_int(1 if enable else 0),
                )
            )
        except Exception as exc:
            logger.debug("PlayM4_SetDisplayRegion failed: %s", exc)
            return False
        return ret == 1

    def refresh_play(self, port: int) -> bool:
        if not hasattr(self._lib, "PlayM4_RefreshPlay"):
            return False
        try:
            ret = int(self._lib.PlayM4_RefreshPlay(int(port)))
        except Exception:
            return False
        return ret == 1

    def get_last_error(self, port: int) -> int | None:
        if not hasattr(self._lib, "PlayM4_GetLastError"):
            return None
        try:
            return int(self._lib.PlayM4_GetLastError(int(port)))
        except Exception:
            return None

    def get_system_time(self, port: int) -> datetime | None:
        if not hasattr(self._lib, "PlayM4_GetSystemTime"):
            return None
        st = PLAYM4_SYSTEM_TIME()
        try:
            ret = int(self._lib.PlayM4_GetSystemTime(int(port), ctypes.byref(st)))
        except Exception:
            return None
        if ret != 1:
            return None
        try:
            return datetime(
                int(st.dwYear),
                int(st.dwMon),
                int(st.dwDay),
                int(st.dwHour),
                int(st.dwMin),
                int(st.dwSec),
                int(st.dwMs) * 1000,
            )
        except Exception:
            return None
