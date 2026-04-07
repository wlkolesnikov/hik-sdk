from __future__ import annotations

import ctypes
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import os
import random
import threading
import time
from typing import Any

from hikvision_player.sdk.playctr import NET_DVR_TIME


NET_DVR_PLAYSTART = 1
NET_DVR_PLAYSTOP = 2
NET_DVR_PLAYPAUSE = 3
NET_DVR_PLAYRESTART = 4
NET_DVR_KEEPALIVE = 25
NET_DVR_PLAYSETTIME = 26
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChannelInfo:
    number: int
    name: str
    kind: str
    is_online: bool = True


@dataclass(frozen=True)
class ArchiveFile:
    filename: str
    start_time: datetime
    end_time: datetime
    size_bytes: int


@dataclass(frozen=True)
class ConnectionParams:
    host: str
    port: int
    username: str
    password: str


class HikvisionDeviceService:
    """Device access layer with real SDK first and demo fallback second."""

    def __init__(self) -> None:
        self._connected = False
        self._params: ConnectionParams | None = None
        self._sdk: Any | None = None
        self._device: Any | None = None
        self._mode = "disconnected"
        self._last_error = ""
        self._sdk_lock = threading.RLock()
        self._archive_days_fallback_scan = (
            os.environ.get("HIK_PLAYER_ARCHIVE_DAYS_FALLBACK_SCAN", "0").strip().lower()
            in {"1", "true", "yes", "on"}
        )
        self._demo_channels = [
            ChannelInfo(number=1, name="Camera 01", kind="analog"),
            ChannelInfo(number=2, name="Camera 02", kind="analog"),
            ChannelInfo(number=33, name="Camera 33", kind="ip"),
            ChannelInfo(number=34, name="Camera 34", kind="ip"),
        ]

    def _device_info_v30(self):
        if self._device is None:
            return None
        info_v40 = getattr(self._device, "_device_info", None)
        if info_v40 is None:
            return None
        return getattr(info_v40, "struDeviceV30", None)

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def device(self) -> Any | None:
        return self._device

    def login(self, params: ConnectionParams, *, allow_demo_fallback: bool = True) -> str:
        self.logout()
        self._params = params
        try:
            import hikvision_sdk

            sdk = hikvision_sdk.HCNetSDK()
            sdk.init()
            device = sdk.login(params.host, params.port, params.username, params.password)
            self._sdk = sdk
            self._device = device
            self._connected = True
            self._mode = "real"
            self._last_error = ""
            return self._mode
        except Exception as exc:
            self._last_error = str(exc)
            self._sdk = None
            self._device = None
            if not allow_demo_fallback:
                self._connected = False
                self._mode = "disconnected"
                raise

            self._connected = True
            self._mode = "demo"
            return self._mode

    def logout(self) -> None:
        if self._device is not None:
            try:
                self._device.logout()
            except Exception:
                pass
        if self._sdk is not None:
            try:
                self._sdk.cleanup()
            except Exception:
                pass
        self._sdk = None
        self._device = None
        self._params = None
        self._connected = False
        self._mode = "disconnected"

    def channels(self) -> list[ChannelInfo]:
        if self._mode != "real" or self._device is None:
            return list(self._demo_channels)

        channels: list[ChannelInfo] = []
        info_v30 = self._device_info_v30()
        start = int(getattr(self._device, "start_channel", 1))
        analog_count = int(getattr(self._device, "channel_count", 0))
        ip_count = int(getattr(self._device, "ip_channel_count", 0))
        ip_start = None

        if info_v30 is not None:
            low = int(getattr(info_v30, "byStartDChan", 0))
            high = int(getattr(info_v30, "byHighDChanNum", 0))
            combined = low + high * 256
            if combined > 0:
                ip_start = combined

        for index in range(analog_count):
            number = start + index
            channels.append(
                ChannelInfo(number=number, name=f"Analog {number:02d}", kind="analog")
            )

        if ip_start is None:
            ip_start = start + analog_count

        for index in range(ip_count):
            number = ip_start + index
            channels.append(
                ChannelInfo(number=number, name=f"IP {index + 1:02d}", kind="ip")
            )

        if not channels:
            return list(self._demo_channels)
        return channels

    def archive_days(self, channel: int, year: int, month: int) -> set[int]:
        if self._mode != "real" or self._device is None:
            random.seed(channel * 100 + month)
            return {day for day in range(1, 29) if random.random() > 0.35}

        month_days = self._archive_days_by_month_record(channel=channel, year=year, month=month)
        if month_days is not None:
            return month_days

        if not self._archive_days_fallback_scan:
            logger.info(
                "archive_days month_record unavailable; fallback loop disabled channel=%s month=%04d-%02d",
                channel,
                year,
                month,
            )
            return set()

        logger.info(
            "archive_days fallback find_files loop channel=%s month=%04d-%02d",
            channel,
            year,
            month,
        )
        result: set[int] = set()
        for day in range(1, 32):
            try:
                day_start = datetime(year, month, day, 0, 0, 0)
            except ValueError:
                break
            if self.find_files(channel, day_start):
                result.add(day)
        return result

    def _archive_days_by_month_record(self, *, channel: int, year: int, month: int) -> set[int] | None:
        if self._mode != "real" or self._device is None or self._sdk is None:
            return None
        if channel < 1 or channel > 255:
            # API field is BYTE; fall back for out-of-range channel identifiers.
            return None

        try:
            sdk = self._sdk._sdk
            if not hasattr(sdk, "NET_DVR_GetMonthRecord"):
                return None

            class NET_DVR_GETMONTHRECORD(ctypes.Structure):
                _fields_ = [
                    ("dwSize", ctypes.c_uint32),
                    ("dwYear", ctypes.c_uint32),
                    ("dwMonth", ctypes.c_uint32),
                    ("byChannel", ctypes.c_ubyte),
                    ("byRes", ctypes.c_ubyte * 3),
                ]

            class NET_DVR_MONTHRECORD(ctypes.Structure):
                _fields_ = [
                    ("dwSize", ctypes.c_uint32),
                    ("dwRecordDate", ctypes.c_uint32),
                ]

            sdk.NET_DVR_GetMonthRecord.argtypes = [
                ctypes.c_int,
                ctypes.POINTER(NET_DVR_GETMONTHRECORD),
                ctypes.POINTER(NET_DVR_MONTHRECORD),
            ]
            sdk.NET_DVR_GetMonthRecord.restype = ctypes.c_bool

            req = NET_DVR_GETMONTHRECORD()
            ctypes.memset(ctypes.byref(req), 0, ctypes.sizeof(req))
            req.dwSize = ctypes.sizeof(req)
            req.dwYear = year
            req.dwMonth = month
            req.byChannel = channel

            out = NET_DVR_MONTHRECORD()
            ctypes.memset(ctypes.byref(out), 0, ctypes.sizeof(out))
            out.dwSize = ctypes.sizeof(out)

            with self._sdk_lock:
                ok = sdk.NET_DVR_GetMonthRecord(
                    self._device.user_id,
                    ctypes.byref(req),
                    ctypes.byref(out),
                )
            if not ok:
                error_code = self._sdk.get_last_error()
                logger.warning(
                    "NET_DVR_GetMonthRecord failed: error=%s channel=%s month=%04d-%02d",
                    error_code,
                    channel,
                    year,
                    month,
                )
                return None

            mask = int(out.dwRecordDate)
            days: set[int] = set()
            for day in range(1, 32):
                if not (mask & (1 << (day - 1))):
                    continue
                try:
                    datetime(year, month, day)
                except ValueError:
                    continue
                days.add(day)

            self._last_error = ""
            logger.info(
                "archive_days month_record loaded count=%s channel=%s month=%04d-%02d",
                len(days),
                channel,
                year,
                month,
            )
            return days
        except Exception as exc:
            logger.warning("archive_days month_record unavailable: %s", exc)
            return None

    def find_files(self, channel: int, day: datetime) -> list[ArchiveFile]:
        if self._mode != "real" or self._device is None:
            return self._demo_find_files(channel, day)

        start_time = day.replace(hour=0, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(days=1) - timedelta(seconds=1)
        search_variants = (
            (0xFF, 0xFF),  # all streams / all file types
            (0, 0xFF),     # main stream / all file types
            (0xFF, 0),     # all streams / default file type
            (0, 0),        # main stream / default file type
        )
        max_attempts = 3
        last_error = ""

        for attempt in range(1, max_attempts + 1):
            for stream_type, file_type in search_variants:
                files: list[ArchiveFile] = []
                try:
                    with self._sdk_lock:
                        for item in self._device.find_files(
                            channel=channel,
                            start_time=start_time,
                            end_time=end_time,
                            file_type=file_type,
                            stream_type=stream_type,
                        ):
                            if item.start_time is None or item.end_time is None:
                                continue
                            files.append(
                                ArchiveFile(
                                    filename=item.filename,
                                    start_time=item.start_time,
                                    end_time=item.end_time,
                                    size_bytes=int(item.file_size),
                                )
                            )
                except Exception as exc:
                    last_error = str(exc)
                    continue

                if files:
                    self._last_error = ""
                    if attempt > 1 or (stream_type, file_type) != search_variants[0]:
                        logger.info(
                            "find_files recovered channel=%s day=%s attempt=%s stream=%s file_type=%s count=%s",
                            channel,
                            day.date(),
                            attempt,
                            stream_type,
                            file_type,
                            len(files),
                        )
                    return files

            if attempt < max_attempts:
                time.sleep(0.12 * attempt)

        self._last_error = last_error
        if last_error:
            logger.warning(
                "find_files failed channel=%s day=%s error=%s",
                channel,
                day.date(),
                last_error,
            )
        else:
            logger.info(
                "find_files empty channel=%s day=%s last_error=%s",
                channel,
                day.date(),
                self._last_error,
            )
        return []

    def _demo_find_files(self, channel: int, day: datetime) -> list[ArchiveFile]:
        random.seed(channel * 1000 + day.day)
        files: list[ArchiveFile] = []
        cursor = day.replace(hour=0, minute=25, second=0, microsecond=0)
        day_end = day.replace(hour=23, minute=59, second=59, microsecond=0)
        index = 1
        while cursor < day_end:
            duration = timedelta(minutes=20 + random.randint(0, 120))
            gap = timedelta(minutes=8 + random.randint(0, 40))
            end_time = min(cursor + duration, day_end)
            files.append(
                ArchiveFile(
                    filename=f"ch{channel:02d}_{index:03d}.mp4",
                    start_time=cursor,
                    end_time=end_time,
                    size_bytes=int((end_time - cursor).total_seconds() * 180_000),
                )
            )
            cursor = end_time + gap
            index += 1
        return files

    def playback_by_time(
        self,
        *,
        channel: int,
        start_time: datetime,
        end_time: datetime,
        resume_time: datetime,
        callback: Any,
    ) -> int:
        """
        Start archive playback by time window.

        For archive seek, this is the reliable primitive. The begin time can be
        the exact clicked timestamp on the timeline.
        """
        if self._mode != "real" or self._device is None or self._sdk is None:
            return -1

        try:
            from hikvision_sdk.types import BYTE, DWORD, HWND, NET_DVR_STREAM_INFO, REALDATACALLBACK

            class NET_DVR_VOD_PARA(ctypes.Structure):
                _fields_ = [
                    ("dwSize", DWORD),
                    ("struIDInfo", NET_DVR_STREAM_INFO),
                    ("struBeginTime", NET_DVR_TIME),
                    ("struEndTime", NET_DVR_TIME),
                    ("hWnd", HWND),
                    ("byDrawFrame", BYTE),
                    ("byVolumeType", BYTE),
                    ("byVolumeNum", BYTE),
                    ("byStreamType", BYTE),
                    ("dwFileIndex", DWORD),
                    ("byAudioFile", BYTE),
                    ("byCourseFile", BYTE),
                    ("byDownload", BYTE),
                    ("byOptimalStreamType", BYTE),
                    ("byUseAsyn", BYTE),
                    ("byRes2", BYTE * 19),
                ]

            sdk = self._sdk._sdk
            sdk.NET_DVR_PlayBackByTime_V40.argtypes = [ctypes.c_int, ctypes.POINTER(NET_DVR_VOD_PARA)]
            sdk.NET_DVR_PlayBackByTime_V40.restype = ctypes.c_int

            vod = NET_DVR_VOD_PARA()
            ctypes.memset(ctypes.byref(vod), 0, ctypes.sizeof(vod))
            vod.dwSize = ctypes.sizeof(NET_DVR_VOD_PARA)
            vod.struIDInfo.dwSize = ctypes.sizeof(NET_DVR_STREAM_INFO)
            vod.struIDInfo.dwChannel = channel
            vod.struBeginTime.dwYear = start_time.year
            vod.struBeginTime.dwMonth = start_time.month
            vod.struBeginTime.dwDay = start_time.day
            vod.struBeginTime.dwHour = start_time.hour
            vod.struBeginTime.dwMinute = start_time.minute
            vod.struBeginTime.dwSecond = start_time.second
            vod.struEndTime.dwYear = end_time.year
            vod.struEndTime.dwMonth = end_time.month
            vod.struEndTime.dwDay = end_time.day
            vod.struEndTime.dwHour = end_time.hour
            vod.struEndTime.dwMinute = end_time.minute
            vod.struEndTime.dwSecond = end_time.second
            vod.hWnd = 0
            vod.byStreamType = 0
            vod.byOptimalStreamType = 1
            vod.byUseAsyn = 1

            play_begin = resume_time
            if play_begin < start_time:
                play_begin = start_time
            if play_begin > end_time:
                play_begin = end_time
            vod.struBeginTime.dwYear = play_begin.year
            vod.struBeginTime.dwMonth = play_begin.month
            vod.struBeginTime.dwDay = play_begin.day
            vod.struBeginTime.dwHour = play_begin.hour
            vod.struBeginTime.dwMinute = play_begin.minute
            vod.struBeginTime.dwSecond = play_begin.second

            logger.info(
                "playback_by_time start channel=%s range=%s..%s resume=%s",
                channel,
                start_time,
                end_time,
                play_begin,
            )
            with self._sdk_lock:
                handle = sdk.NET_DVR_PlayBackByTime_V40(self._device.user_id, ctypes.byref(vod))
            if handle < 0:
                error_code = self._sdk.get_last_error()
                self._last_error = f"NET_DVR_PlayBackByTime_V40 failed: error={error_code}"
                logger.warning("%s", self._last_error)
                return -1

            def _callback_wrapper(h, data_type, buffer, buf_size, user):
                try:
                    data = ctypes.string_at(buffer, buf_size)
                    callback(h, data_type, data)
                except Exception:
                    pass

            c_callback = REALDATACALLBACK(_callback_wrapper)
            self._device._callbacks.append(c_callback)
            with self._sdk_lock:
                callback_ok = sdk.NET_DVR_SetPlayDataCallBack_V40(handle, c_callback, None)
            if not callback_ok:
                error_code = self._sdk.get_last_error()
                self._last_error = f"NET_DVR_SetPlayDataCallBack_V40 failed: error={error_code}"
                logger.warning("%s", self._last_error)
                with self._sdk_lock:
                    sdk.NET_DVR_StopPlayBack(handle)
                return -1

            self._last_error = ""
            logger.info("playback_by_time handle=%s channel=%s", handle, channel)
            return int(handle)
        except Exception as exc:
            self._last_error = f"playback_by_time failed: {exc}"
            logger.exception("playback_by_time failed")
            raise

    def playback_by_time_hwnd(
        self,
        *,
        channel: int,
        start_time: datetime,
        end_time: datetime,
        resume_time: datetime,
        hwnd: int,
    ) -> int:
        """
        Start archive playback in hWnd-mode (Device → SDK → PlayCtrl → screen).

        In this mode:
        - NET_DVR_PlayBackByTime_V40 is called with vod.hWnd = X11 window id.
        - NET_DVR_SetPlayDataCallBack_V40 is NOT registered.
        - SDK internally routes stream to PlayCtrl.
        """
        if self._mode != "real" or self._device is None or self._sdk is None:
            return -1
        if int(hwnd) <= 0:
            self._last_error = "playback_by_time_hwnd requires a valid window id"
            return -1

        try:
            from hikvision_sdk.types import BYTE, DWORD, HWND, NET_DVR_STREAM_INFO

            class NET_DVR_VOD_PARA(ctypes.Structure):
                _fields_ = [
                    ("dwSize", DWORD),
                    ("struIDInfo", NET_DVR_STREAM_INFO),
                    ("struBeginTime", NET_DVR_TIME),
                    ("struEndTime", NET_DVR_TIME),
                    ("hWnd", HWND),
                    ("byDrawFrame", BYTE),
                    ("byVolumeType", BYTE),
                    ("byVolumeNum", BYTE),
                    ("byStreamType", BYTE),
                    ("dwFileIndex", DWORD),
                    ("byAudioFile", BYTE),
                    ("byCourseFile", BYTE),
                    ("byDownload", BYTE),
                    ("byOptimalStreamType", BYTE),
                    ("byUseAsyn", BYTE),
                    ("byRes2", BYTE * 19),
                ]

            sdk = self._sdk._sdk
            sdk.NET_DVR_PlayBackByTime_V40.argtypes = [ctypes.c_int, ctypes.POINTER(NET_DVR_VOD_PARA)]
            sdk.NET_DVR_PlayBackByTime_V40.restype = ctypes.c_int

            vod = NET_DVR_VOD_PARA()
            ctypes.memset(ctypes.byref(vod), 0, ctypes.sizeof(vod))
            vod.dwSize = ctypes.sizeof(NET_DVR_VOD_PARA)
            vod.struIDInfo.dwSize = ctypes.sizeof(NET_DVR_STREAM_INFO)
            vod.struIDInfo.dwChannel = channel
            vod.struBeginTime.dwYear = start_time.year
            vod.struBeginTime.dwMonth = start_time.month
            vod.struBeginTime.dwDay = start_time.day
            vod.struBeginTime.dwHour = start_time.hour
            vod.struBeginTime.dwMinute = start_time.minute
            vod.struBeginTime.dwSecond = start_time.second
            vod.struEndTime.dwYear = end_time.year
            vod.struEndTime.dwMonth = end_time.month
            vod.struEndTime.dwDay = end_time.day
            vod.struEndTime.dwHour = end_time.hour
            vod.struEndTime.dwMinute = end_time.minute
            vod.struEndTime.dwSecond = end_time.second
            vod.hWnd = HWND(int(hwnd))
            vod.byStreamType = 0
            vod.byOptimalStreamType = 1
            vod.byUseAsyn = 1

            play_begin = resume_time
            if play_begin < start_time:
                play_begin = start_time
            if play_begin > end_time:
                play_begin = end_time
            vod.struBeginTime.dwYear = play_begin.year
            vod.struBeginTime.dwMonth = play_begin.month
            vod.struBeginTime.dwDay = play_begin.day
            vod.struBeginTime.dwHour = play_begin.hour
            vod.struBeginTime.dwMinute = play_begin.minute
            vod.struBeginTime.dwSecond = play_begin.second

            logger.info(
                "playback_by_time_hwnd start channel=%s range=%s..%s resume=%s hwnd=%s",
                channel,
                start_time,
                end_time,
                play_begin,
                int(hwnd),
            )
            with self._sdk_lock:
                handle = sdk.NET_DVR_PlayBackByTime_V40(self._device.user_id, ctypes.byref(vod))
            if handle < 0:
                error_code = self._sdk.get_last_error()
                self._last_error = f"NET_DVR_PlayBackByTime_V40 failed: error={error_code}"
                logger.warning("%s", self._last_error)
                return -1

            self._last_error = ""
            logger.info("playback_by_time_hwnd handle=%s channel=%s", handle, channel)
            return int(handle)
        except Exception as exc:
            self._last_error = f"playback_by_time_hwnd failed: {exc}"
            logger.exception("playback_by_time_hwnd failed")
            raise

    def playback_control_v40(
        self,
        handle: int,
        command: int,
        *,
        in_buffer: ctypes.Structure | None = None,
        out_buffer: ctypes.Structure | None = None,
    ) -> tuple[bool, int]:
        """Call NET_DVR_PlayBackControl_V40 with optional input/output buffers."""
        if self._mode != "real" or self._device is None or self._sdk is None:
            return False, 0

        try:
            sdk = self._sdk._sdk
            in_ptr = ctypes.byref(in_buffer) if in_buffer is not None else None
            in_len = ctypes.sizeof(in_buffer) if in_buffer is not None else 0
            out_ptr = ctypes.byref(out_buffer) if out_buffer is not None else None
            out_len = ctypes.c_ulong(0)
            out_len_ptr = ctypes.byref(out_len) if out_buffer is not None else None
            with self._sdk_lock:
                ok = sdk.NET_DVR_PlayBackControl_V40(
                    handle,
                    command,
                    in_ptr,
                    in_len,
                    out_ptr,
                    out_len_ptr,
                )
            if not ok:
                error_code = self._sdk.get_last_error()
                self._last_error = (
                    f"NET_DVR_PlayBackControl_V40 failed: command={command}, error={error_code}"
                )
            else:
                self._last_error = ""
            return bool(ok), int(out_len.value)
        except Exception as exc:
            self._last_error = f"playback_control_v40 failed: {exc}"
            return False, 0

    def playback_set_time(self, handle: int, target_time: datetime) -> bool:
        """Seek within the active playback handle to an absolute archive timestamp."""
        pause_ok, _ = self.playback_control_v40(
            handle,
            NET_DVR_PLAYPAUSE,
            in_buffer=None,
            out_buffer=None,
        )
        sdk_time = NET_DVR_TIME()
        sdk_time.dwYear = target_time.year
        sdk_time.dwMonth = target_time.month
        sdk_time.dwDay = target_time.day
        sdk_time.dwHour = target_time.hour
        sdk_time.dwMinute = target_time.minute
        sdk_time.dwSecond = target_time.second
        ok, _ = self.playback_control_v40(
            handle,
            NET_DVR_PLAYSETTIME,
            in_buffer=sdk_time,
        )
        restart_ok = False
        if ok:
            restart_ok, _ = self.playback_control_v40(
                handle,
                NET_DVR_PLAYRESTART,
                in_buffer=None,
                out_buffer=None,
            )
            if not restart_ok:
                start_ok, _ = self.playback_control_v40(
                    handle,
                    NET_DVR_PLAYSTART,
                    in_buffer=None,
                    out_buffer=None,
                )
                restart_ok = start_ok
        final_ok = bool(ok and restart_ok)
        logger.info(
            "PLAYSETTIME handle=%s target=%s ok=%s pause_ok=%s restart_ok=%s last_error=%s",
            handle,
            target_time,
            final_ok,
            pause_ok,
            restart_ok,
            self._last_error,
        )
        return final_ok

    def playback_keepalive(self, handle: int) -> bool:
        if self._mode != "real" or self._device is None:
            return False
        ok, _ = self.playback_control_v40(
            handle,
            NET_DVR_KEEPALIVE,
            in_buffer=None,
            out_buffer=None,
        )
        return ok

    def playback_get_time(self, handle: int) -> datetime | None:
        del handle
        return None

    def stop_playback(self, handle: int) -> bool:
        """
        Stop playback.
        
        Args:
            handle: Playback handle
        
        Returns:
            bool: True if successful
        """
        if self._mode != "real" or self._device is None:
            return True

        try:
            control_ok, _ = self.playback_control_v40(
                handle,
                NET_DVR_PLAYSTOP,
                in_buffer=None,
                out_buffer=None,
            )
            sdk = self._sdk._sdk if self._sdk is not None else None
            if sdk is not None and hasattr(sdk, "NET_DVR_StopPlayBack"):
                with self._sdk_lock:
                    sdk.NET_DVR_StopPlayBack(handle)
            return control_ok
        except Exception as exc:
            self._last_error = f"stop_playback failed: {exc}"
            return False
