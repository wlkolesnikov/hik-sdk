from __future__ import annotations

import ctypes
from ctypes import c_int, c_uint, c_char_p, POINTER, Structure
from dataclasses import dataclass
from datetime import datetime
from typing import Any

# SDK Constants
NET_DVR_PLAYSTART = 1
NET_DVR_PLAYSTOP = 2
NET_DVR_PLAYPAUSE = 3
NET_DVR_PLAYRESTART = 4
NET_DVR_PLAYFAST = 5
NET_DVR_PLAYSLOW = 6
NET_DVR_PLAYNORMAL = 7
NET_DVR_PLAYFRAME = 8
NET_DVR_PLAYGETTIME = 14
NET_DVR_CHANGEWNDRESOLUTION = 36

# Stream data types from SDK
NET_DVR_SYSHEAD = 1
NET_DVR_STREAMDATA = 2

# PlayM4 modes
STREAME_REALTIME = 0  # Real-time streaming
STREAME_FILE = 1      # File playback / Archive


@dataclass
class PlaybackContext:
    start_time: datetime
    end_time: datetime
    resume_time: datetime
    channel: int
    filename: str | None = None
    device: Any | None = None
    mode: str = "demo"


# SDK Structures for NET_DVR_PlayBackControl_V40
class NET_DVR_TIME(Structure):
    """Time structure from SDK"""
    _fields_ = [
        ("dwYear", c_uint),
        ("dwMonth", c_uint),
        ("dwDay", c_uint),
        ("dwHour", c_uint),
        ("dwMinute", c_uint),
        ("dwSecond", c_uint),
    ]

    def to_datetime(self) -> datetime:
        try:
            return datetime(
                self.dwYear, self.dwMonth, self.dwDay,
                self.dwHour, self.dwMinute, self.dwSecond
            )
        except (ValueError, TypeError):
            return datetime.now()


class PlaybackControlCmdData(Structure):
    """Control command data for NET_DVR_PlayBackControl_V40"""
    _fields_ = [
        ("dwCommand", c_uint),
        ("dwBuffer", c_uint * 256),  # Union-like buffer for various command data
    ]
