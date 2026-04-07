#!/usr/bin/env python3
"""
Python wrapper for Hikvision libPlayCtrl.so (PlayM4) API
Provides direct video streaming and playback using native Hikvision decoder
"""

import ctypes
import ctypes.util
from datetime import datetime
import os
import sys

# ⚠️ ВАЖНО: Установить LD_LIBRARY_PATH ДО всех импортов!
os.environ['LD_LIBRARY_PATH'] = '/home/klimm/.local/lib/hikvision:' + os.environ.get('LD_LIBRARY_PATH', '')

from ctypes import c_int, c_char_p, c_ubyte, POINTER, c_uint, c_void_p, Structure, c_int32, c_uint32

# RTLD flags for proper library loading
try:
    # Python 3.8+
    from ctypes import RTLD_GLOBAL, RTLD_LAZY
except ImportError:
    # Fallback: use numeric values
    RTLD_GLOBAL = 0x00100
    RTLD_LAZY = 0x00001


class PlayM4Error(Exception):
    """Exception for PlayM4 API errors"""
    pass


class RECT(Structure):
    """RECT structure for display region [left, top, right, bottom]

    Use `c_int32` on all platforms to match SDK (4 bytes each field).
    """
    _fields_ = [
        ("left", c_int32),
        ("top", c_int32),
        ("right", c_int32),
        ("bottom", c_int32),
    ]


class FRAME_INFO(Structure):
    """Frame info structure used by some PlayM4 decoded callbacks

    Fields chosen to match common PlayM4 DecCBFun layout (all c_int32).
    """
    _fields_ = [
        ("nWidth", c_int32),
        ("nHeight", c_int32),
        ("nStamp", c_int32),
        ("nType", c_int32),
        ("nFrameRate", c_int32),
        ("dwFrameNum", c_uint32),
    ]


class PLAYM4_SYSTEM_TIME(Structure):
    """Absolute frame time extracted by PlayM4 from the decoded stream."""
    _fields_ = [
        ("dwYear", c_uint32),
        ("dwMon", c_uint32),
        ("dwDay", c_uint32),
        ("dwHour", c_uint32),
        ("dwMin", c_uint32),
        ("dwSec", c_uint32),
        ("dwMs", c_uint32),
    ]


class PlayM4:
    """
    Wrapper for Hikvision PlayM4 playback control library
    Enables direct video decoding and rendering to window
    """
    
    # PlayM4 constants
    STREAM_OPEN_MODE = 0x00000001  # Open stream mode
    
    # Display modes for SetDisplayMode
    DISPLAY_MODE_NORMAL = 0        # Normal display (keep aspect ratio)
    DISPLAY_MODE_STRETCH = 1       # Stretch to fill window
    DISPLAY_MODE_ZOOM = 2          # Zoom (may crop image)
    
    def __init__(self, lib_path=None):
        """
        Initialize PlayM4 library
        
        Args:
            lib_path: Path to libPlayCtrl.so (auto-detect if None)
        """
        # Убедиться что LD_LIBRARY_PATH установлена
        lib_dir = '/home/klimm/.local/lib/hikvision'
        os.environ['LD_LIBRARY_PATH'] = lib_dir + ':' + os.environ.get('LD_LIBRARY_PATH', '')
        
        if lib_path is None:
            lib_path = os.path.join(lib_dir, 'libPlayCtrl.so')
        
        # Load dependencies first with RTLD_GLOBAL so symbols are available
        dep_libs = ['libAudioRender.so', 'libHCCore.so', 'libhcnetsdk.so']
        for dep in dep_libs:
            dep_path = os.path.join(lib_dir, dep)
            if os.path.exists(dep_path):
                try:
                    ctypes.CDLL(dep_path, mode=RTLD_GLOBAL | RTLD_LAZY)
                    print(f"Loaded dependency: {dep_path}")
                except Exception as e:
                    print(f"Warning: Could not load {dep}: {e}")
        
        if not os.path.exists(lib_path):
            raise PlayM4Error(f"Library not found: {lib_path}")
        
        self.lib = ctypes.CDLL(lib_path, mode=RTLD_GLOBAL | RTLD_LAZY)
        print(f"Loaded PlayM4 library from: {lib_path}")
        
        # Define function signatures
        self._define_functions()
    
    def _define_functions(self):
        """Define ctypes function signatures for PlayM4 API"""
        
        # int PlayM4_GetPort(int* nPort)
        self.lib.PlayM4_GetPort.argtypes = [POINTER(c_int)]
        self.lib.PlayM4_GetPort.restype = c_int
        
        # int PlayM4_FreePort(int nPort)
        self.lib.PlayM4_FreePort.argtypes = [c_int]
        self.lib.PlayM4_FreePort.restype = c_int
        
        # int PlayM4_SetStreamOpenMode(int nPort, unsigned int nMode)
        self.lib.PlayM4_SetStreamOpenMode.argtypes = [c_int, c_uint]
        self.lib.PlayM4_SetStreamOpenMode.restype = c_int
        
        # int PlayM4_OpenStream(int nPort, unsigned char* pFileHeadBuf, 
        #                       unsigned int nSize, unsigned int nBufPoolSize)
        self.lib.PlayM4_OpenStream.argtypes = [c_int, POINTER(c_ubyte), c_uint, c_uint]
        self.lib.PlayM4_OpenStream.restype = c_int
        
        # int PlayM4_CloseStream(int nPort)
        self.lib.PlayM4_CloseStream.argtypes = [c_int]
        self.lib.PlayM4_CloseStream.restype = c_int
        
        # int PlayM4_InputData(int nPort, unsigned char* pBuf, unsigned int nSize)
        self.lib.PlayM4_InputData.argtypes = [c_int, POINTER(c_ubyte), c_uint]
        self.lib.PlayM4_InputData.restype = c_int
        
        # int PlayM4_Play(int nPort, void* hWnd)  # hWnd is window handle (use c_void_p for 64-bit)
        self.lib.PlayM4_Play.argtypes = [c_int, c_void_p]
        self.lib.PlayM4_Play.restype = c_int
        
        # int PlayM4_Stop(int nPort)
        self.lib.PlayM4_Stop.argtypes = [c_int]
        self.lib.PlayM4_Stop.restype = c_int
        
        # int PlayM4_Pause(int nPort, unsigned int nPause)
        self.lib.PlayM4_Pause.argtypes = [c_int, c_uint]
        self.lib.PlayM4_Pause.restype = c_int
        
        # int PlayM4_Fast(int nPort)
        self.lib.PlayM4_Fast.argtypes = [c_int]
        self.lib.PlayM4_Fast.restype = c_int
        
        # int PlayM4_Slow(int nPort)
        self.lib.PlayM4_Slow.argtypes = [c_int]
        self.lib.PlayM4_Slow.restype = c_int

        # int PlayM4_SpeedNormal(int nPort)
        # Reset playback speed to normal (1x). Present in many Linux builds.
        if hasattr(self.lib, "PlayM4_SpeedNormal"):
            try:
                self.lib.PlayM4_SpeedNormal.argtypes = [c_int]
                self.lib.PlayM4_SpeedNormal.restype = c_int
                print("[PlayM4] PlayM4_SpeedNormal bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SpeedNormal: {e}")

        # int PlayM4_SetPlayMode(int nPort, int bNormal)
        # Some builds use this to switch between normal timer-driven mode and
        # non-normal mode (useful for trick-play / catch-up).
        if hasattr(self.lib, "PlayM4_SetPlayMode"):
            try:
                self.lib.PlayM4_SetPlayMode.argtypes = [c_int, c_int]
                self.lib.PlayM4_SetPlayMode.restype = c_int
                print("[PlayM4] PlayM4_SetPlayMode bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetPlayMode: {e}")

        # int PlayM4_ThrowBFrameNum(int nPort, unsigned int nNum)
        if hasattr(self.lib, "PlayM4_ThrowBFrameNum"):
            try:
                self.lib.PlayM4_ThrowBFrameNum.argtypes = [c_int, c_uint]
                self.lib.PlayM4_ThrowBFrameNum.restype = c_int
                print("[PlayM4] PlayM4_ThrowBFrameNum bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_ThrowBFrameNum: {e}")
        
        # int PlayM4_RefreshPlay(int nPort)
        self.lib.PlayM4_RefreshPlay.argtypes = [c_int]
        self.lib.PlayM4_RefreshPlay.restype = c_int
        
        # int PlayM4_SetDisplayMode(int nPort, unsigned int nDisplayMode)
        self.lib.PlayM4_SetDisplayMode.argtypes = [c_int, c_uint]
        self.lib.PlayM4_SetDisplayMode.restype = c_int

        # unsigned int PlayM4_GetBufferValue(int nPort, unsigned int nBufType)
        if hasattr(self.lib, 'PlayM4_GetBufferValue'):
            try:
                self.lib.PlayM4_GetBufferValue.argtypes = [c_int, c_uint]
                self.lib.PlayM4_GetBufferValue.restype = c_uint
                print("[PlayM4] PlayM4_GetBufferValue bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetBufferValue: {e}")

        # unsigned int PlayM4_GetSourceBufferRemain(int nPort)
        if hasattr(self.lib, "PlayM4_GetSourceBufferRemain"):
            try:
                self.lib.PlayM4_GetSourceBufferRemain.argtypes = [c_int]
                self.lib.PlayM4_GetSourceBufferRemain.restype = c_uint32
                print("[PlayM4] PlayM4_GetSourceBufferRemain bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetSourceBufferRemain: {e}")

        # unsigned int PlayM4_GetLastError(int nPort)
        if hasattr(self.lib, "PlayM4_GetLastError"):
            try:
                self.lib.PlayM4_GetLastError.argtypes = [c_int]
                self.lib.PlayM4_GetLastError.restype = c_uint32
                print("[PlayM4] PlayM4_GetLastError bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetLastError: {e}")

        # int PlayM4_SetOverlayMode(int nPort, int bOverlay, unsigned int colorKey)
        if hasattr(self.lib, 'PlayM4_SetOverlayMode'):
            try:
                self.lib.PlayM4_SetOverlayMode.argtypes = [c_int, c_int, c_uint]
                self.lib.PlayM4_SetOverlayMode.restype = c_int
                print("[PlayM4] PlayM4_SetOverlayMode bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetOverlayMode: {e}")
        
        # int PlayM4_SetDisplayRegionOnWnd(int nPort, struct tagRECT *pRect)
        # RECT structure: left, top, right, bottom — use POINTER(RECT)
        self.lib.PlayM4_SetDisplayRegionOnWnd.argtypes = [c_int, POINTER(RECT)]
        self.lib.PlayM4_SetDisplayRegionOnWnd.restype = c_int

        # int PlayM4_GetSourceBufferFrameNum(int nPort)
        # Returns number of frames in source buffer (backpressure control)
        if hasattr(self.lib, 'PlayM4_GetSourceBufferFrameNum'):
            try:
                self.lib.PlayM4_GetSourceBufferFrameNum.argtypes = [c_int]
                self.lib.PlayM4_GetSourceBufferFrameNum.restype = c_int
                print("[PlayM4] PlayM4_GetSourceBufferFrameNum bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetSourceBufferFrameNum: {e}")

        # int PlayM4_GetPictureSize(int nPort, unsigned int* pWidth, unsigned int* pHeight)
        # Get actual frame size for zoom/crop calculations
        if hasattr(self.lib, 'PlayM4_GetPictureSize'):
            try:
                self.lib.PlayM4_GetPictureSize.argtypes = [c_int, POINTER(c_uint), POINTER(c_uint)]
                self.lib.PlayM4_GetPictureSize.restype = c_int
                print("[PlayM4] PlayM4_GetPictureSize bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetPictureSize: {e}")

        # unsigned int PlayM4_GetFileTime(int nPort)
        if hasattr(self.lib, 'PlayM4_GetFileTime'):
            try:
                self.lib.PlayM4_GetFileTime.argtypes = [c_int]
                self.lib.PlayM4_GetFileTime.restype = c_uint32
                print("[PlayM4] PlayM4_GetFileTime bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetFileTime: {e}")

        # unsigned int PlayM4_GetPlayedTime(int nPort)
        if hasattr(self.lib, 'PlayM4_GetPlayedTime'):
            try:
                self.lib.PlayM4_GetPlayedTime.argtypes = [c_int]
                self.lib.PlayM4_GetPlayedTime.restype = c_uint32
                print("[PlayM4] PlayM4_GetPlayedTime bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetPlayedTime: {e}")

        # unsigned int PlayM4_GetPlayedFrames(int nPort)
        if hasattr(self.lib, 'PlayM4_GetPlayedFrames'):
            try:
                self.lib.PlayM4_GetPlayedFrames.argtypes = [c_int]
                self.lib.PlayM4_GetPlayedFrames.restype = c_uint32
                print("[PlayM4] PlayM4_GetPlayedFrames bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetPlayedFrames: {e}")

        # unsigned int PlayM4_GetFileTotalFrames(int nPort)
        if hasattr(self.lib, 'PlayM4_GetFileTotalFrames'):
            try:
                self.lib.PlayM4_GetFileTotalFrames.argtypes = [c_int]
                self.lib.PlayM4_GetFileTotalFrames.restype = c_uint32
                print("[PlayM4] PlayM4_GetFileTotalFrames bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetFileTotalFrames: {e}")

        # unsigned int PlayM4_GetPlayedTimeEx(int nPort)
        if hasattr(self.lib, 'PlayM4_GetPlayedTimeEx'):
            try:
                self.lib.PlayM4_GetPlayedTimeEx.argtypes = [c_int]
                self.lib.PlayM4_GetPlayedTimeEx.restype = c_uint32
                print("[PlayM4] PlayM4_GetPlayedTimeEx bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetPlayedTimeEx: {e}")

        # int PlayM4_GetSystemTime(int nPort, PLAYM4_SYSTEM_TIME *pstSystemTime)
        if hasattr(self.lib, 'PlayM4_GetSystemTime'):
            try:
                self.lib.PlayM4_GetSystemTime.argtypes = [c_int, POINTER(PLAYM4_SYSTEM_TIME)]
                self.lib.PlayM4_GetSystemTime.restype = c_int
                print("[PlayM4] PlayM4_GetSystemTime bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_GetSystemTime: {e}")

        # int PlayM4_SetVideoWindow(int nPort, void* hWnd) — Bind video window for rendering
        if hasattr(self.lib, 'PlayM4_SetVideoWindow'):
            try:
                self.lib.PlayM4_SetVideoWindow.argtypes = [c_int, c_void_p]
                self.lib.PlayM4_SetVideoWindow.restype = c_int
                print("[PlayM4] PlayM4_SetVideoWindow bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetVideoWindow: {e}")

        # Many PlayM4 builds also expose PlayM4_SetDisplayRegion with signature like:
        # int PlayM4_SetDisplayRegion(int nPort, unsigned int nRegionNum, RECT *pSrcRect, unsigned int hDestWnd, int bOpen)
        # Bind it if present (guarded to avoid AttributeError on some versions).
        if hasattr(self.lib, 'PlayM4_SetDisplayRegion'):
            try:
                # Use c_void_p for hDestWnd (window handle) on 64-bit systems
                self.lib.PlayM4_SetDisplayRegion.argtypes = [c_int, c_uint, POINTER(RECT), c_void_p, c_int]
                self.lib.PlayM4_SetDisplayRegion.restype = c_int
                print("[PlayM4] PlayM4_SetDisplayRegion bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetDisplayRegion: {e}")
        
        # Decoded frame callback function (match native DecCBFun signature)
        # Common PlayM4 DecCBFun layout used by some SDK builds:
        # void DecCBFun(int nPort, unsigned char* pBuf, int nSize, FRAME_INFO* pFrameInfo, int nRes1, int nRes2)
        self.DECODED_CALLBACK_TYPE = ctypes.CFUNCTYPE(
            None,                   # void
            c_int32,                # nPort
            POINTER(c_ubyte),       # pBuf
            c_int32,                # nSize
            POINTER(FRAME_INFO),    # pFrameInfo
            c_int32,                # nReserved1
            c_int32                 # nReserved2
        )

        # Bind PlayM4_SetDecCallBack / PlayM4_SetDecCallBackEx with corrected argtypes
        if hasattr(self.lib, 'PlayM4_SetDecCallBack'):
            try:
                self.lib.PlayM4_SetDecCallBack.argtypes = [c_int, self.DECODED_CALLBACK_TYPE]
                self.lib.PlayM4_SetDecCallBack.restype = c_int
                print("[PlayM4] PlayM4_SetDecCallBack bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetDecCallBack: {e}")

        if hasattr(self.lib, 'PlayM4_SetDecCallBackEx'):
            try:
                self.lib.PlayM4_SetDecCallBackEx.argtypes = [c_int, self.DECODED_CALLBACK_TYPE]
                self.lib.PlayM4_SetDecCallBackEx.restype = c_int
                print("[PlayM4] PlayM4_SetDecCallBackEx bound")
            except Exception as e:
                print(f"[PlayM4] Failed to bind PlayM4_SetDecCallBackEx: {e}")
    
    def get_port(self):
        """
        Allocate and return a new playback port
        Returns:
            int: port number
        Raises:
            PlayM4Error on failure
        """
        port = c_int(-1)
        ret = self.lib.PlayM4_GetPort(ctypes.byref(port))
        print(f"[PlayM4] GetPort returned: ret={ret}, port={port.value}")
        if port.value < 0:
            raise PlayM4Error(f"PlayM4_GetPort failed: port={port.value}, ret={ret}")
        return port.value
    
    def free_port(self, port):
        """
        Free a playback port
        
        Args:
            port: Port number to free
        """
        ret = self.lib.PlayM4_FreePort(port)
        # Don't raise error on non-zero, just log
        print(f"[PlayM4] FreePort ret={ret}")
    
    def set_stream_open_mode(self, port, mode):
        """
        Set stream open mode
        
        Args:
            port: Port number
            mode: Open mode (default: STREAM_OPEN_MODE)
        """
        ret = self.lib.PlayM4_SetStreamOpenMode(port, mode)
        print(f"[PlayM4] SetStreamOpenMode ret={ret}")
        # Don't treat as error unless explicitly negative
    
    def open_stream(self, port, buffer_size=10*1024*1024, head_buffer=None):
        """
        Open a stream for playback
        
        Args:
            port: Port number
            buffer_size: Ring buffer size (default: 10 MB)
            head_buffer: Stream header data (e.g. SYSHEAD from DVR)
        """
        # If header provided, pass it; otherwise NULL for stream mode
        if head_buffer:
            head_buf = ctypes.create_string_buffer(head_buffer)
            head_ptr = ctypes.cast(head_buf, POINTER(c_ubyte))
            head_size = len(head_buffer)
        else:
            head_ptr = None
            head_size = 0
        
        ret = self.lib.PlayM4_OpenStream(port, head_ptr, head_size, buffer_size)
        print(f"[PlayM4] OpenStream ret={ret} (head_size={head_size})")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_OpenStream failed: code {ret}")
    
    def close_stream(self, port):
        """
        Close a stream
        
        Args:
            port: Port number
        """
        ret = self.lib.PlayM4_CloseStream(port)
        print(f"[PlayM4] CloseStream ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_CloseStream failed: code {ret}")
    
    def input_data(self, port, data):
        """
        Input video data to playback stream
        
        Args:
            port: Port number
            data: Video data (bytes)
        
        Returns:
            int: Return code from PlayM4_InputData
        """
        if isinstance(data, bytes):
            data_buf = ctypes.create_string_buffer(data)
            data_ptr = ctypes.cast(data_buf, POINTER(c_ubyte))
            size = len(data)
        else:
            raise TypeError("Data must be bytes")
        
        ret = self.lib.PlayM4_InputData(port, data_ptr, size)
        # Most Linux PlayM4 builds return 1 on success, 0 on failure.
        if int(ret) <= 0:
            last_err = self.get_last_error(port)
            raise PlayM4Error(f"PlayM4_InputData failed: ret={int(ret)} last_error={last_err}")
        return ret
    
    def play(self, port, hwnd):
        """
        Start playback to window
        
        Args:
            port: Port number
            hwnd: Window handle (from Qt widget.winId())
        """
        ret = self.lib.PlayM4_Play(port, hwnd)
        print(f"[PlayM4] Play ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_Play failed: code {ret}")
    
    def stop(self, port):
        """
        Stop playback
        
        Args:
            port: Port number
        """
        ret = self.lib.PlayM4_Stop(port)
        print(f"[PlayM4] Stop ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_Stop failed: code {ret}")
    
    def pause(self, port, pause=1):
        """
        Pause/resume playback
        
        Args:
            port: Port number
            pause: 1 = pause, 0 = resume
        """
        ret = self.lib.PlayM4_Pause(port, pause)
        print(f"[PlayM4] Pause({pause}) ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_Pause failed: code {ret}")
    
    def fast(self, port):
        """Fast forward"""
        ret = self.lib.PlayM4_Fast(port)
        print(f"[PlayM4] Fast ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_Fast failed: code {ret}")
    
    def slow(self, port):
        """Slow motion"""
        ret = self.lib.PlayM4_Slow(port)
        print(f"[PlayM4] Slow ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_Slow failed: code {ret}")

    def speed_normal(self, port) -> bool:
        """
        Reset playback speed to normal (1x) if supported by this PlayM4 build.

        Returns:
            bool: True if supported and call succeeded, False otherwise.
        """
        if not hasattr(self.lib, "PlayM4_SpeedNormal"):
            return False
        try:
            ret = int(self.lib.PlayM4_SpeedNormal(port))
            print(f"[PlayM4] SpeedNormal ret={ret}")
            if ret <= 0:
                # Surface the underlying PlayM4 error for debugging.
                last_err = self.get_last_error(port)
                print(f"[PlayM4] SpeedNormal failed last_error={last_err}")
            return ret > 0
        except Exception as e:
            print(f"[PlayM4] SpeedNormal failed: {e}")
            return False

    def set_play_mode(self, port, *, normal: bool) -> bool:
        """
        Toggle PlayM4 play mode (timer-driven "normal" vs non-normal mode).

        Note: Exact semantics may vary by PlayM4 build; use as best-effort.
        """
        if not hasattr(self.lib, "PlayM4_SetPlayMode"):
            return False
        try:
            ret = int(self.lib.PlayM4_SetPlayMode(port, 1 if normal else 0))
            print(f"[PlayM4] SetPlayMode(normal={normal}) ret={ret}")
            return ret > 0
        except Exception as e:
            print(f"[PlayM4] SetPlayMode failed: {e}")
            return False

    def throw_b_frames(self, port, num: int = 1) -> bool:
        """
        Ask PlayM4 to discard B-frames (can help CPU/buffer pressure during fast playback).
        """
        if not hasattr(self.lib, "PlayM4_ThrowBFrameNum"):
            return False
        try:
            ret = int(self.lib.PlayM4_ThrowBFrameNum(port, c_uint(max(int(num), 0))))
            print(f"[PlayM4] ThrowBFrameNum(num={num}) ret={ret}")
            return ret > 0
        except Exception as e:
            print(f"[PlayM4] ThrowBFrameNum failed: {e}")
            return False
        try:
            ret = int(self.lib.PlayM4_SpeedNormal(port))
            print(f"[PlayM4] SpeedNormal ret={ret}")
            # PlayM4 APIs commonly return 1 on success, 0 on failure.
            return ret > 0
        except Exception as e:
            print(f"[PlayM4] SpeedNormal failed: {e}")
            return False
    
    def refresh_play(self, port):
        """Refresh/redraw playback window"""
        ret = self.lib.PlayM4_RefreshPlay(port)
        print(f"[PlayM4] RefreshPlay ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_RefreshPlay failed: code {ret}")
    
    def set_display_mode(self, port, mode):
        """
        Set display mode for zooming/scaling
        
        Args:
            port: Port number
            mode: Display mode (DISPLAY_MODE_NORMAL=0, DISPLAY_MODE_STRETCH=1, DISPLAY_MODE_ZOOM=2)
        """
        ret = self.lib.PlayM4_SetDisplayMode(port, mode)
        print(f"[PlayM4] SetDisplayMode(mode={mode}) ret={ret}")
        if ret < 0:
            raise PlayM4Error(f"PlayM4_SetDisplayMode failed: code {ret}")

    def set_overlay_mode(self, port, enabled=True, color_key=0) -> bool:
        """
        Enable/disable PlayM4 overlay mode (XVideo path on X11 builds).

        Returns:
            bool: True if function exists and call succeeded, False otherwise.
        """
        if not hasattr(self.lib, 'PlayM4_SetOverlayMode'):
            return False
        try:
            ret = self.lib.PlayM4_SetOverlayMode(port, 1 if enabled else 0, c_uint(color_key))
            print(f"[PlayM4] SetOverlayMode(enabled={enabled}) ret={ret}")
            return bool(ret)
        except Exception as e:
            print(f"[PlayM4] SetOverlayMode failed: {e}")
            return False
    
    def get_source_buffer_frame_num(self, port) -> int:
        """
        Get number of frames in source buffer for backpressure control.
        
        Args:
            port: Port number
        
        Returns:
            int: Number of frames in buffer (0 if unavailable)
        """
        # Prefer explicit frame-count API when available.
        if hasattr(self.lib, 'PlayM4_GetSourceBufferFrameNum'):
            try:
                ret = int(self.lib.PlayM4_GetSourceBufferFrameNum(port))
                return max(ret, 0)
            except Exception as e:
                print(f"[PlayM4] GetSourceBufferFrameNum failed: {e}")
                return 0

        # Fallback: some builds expose a useful frame-like metric via GetBufferValue(1),
        # but others return bytes/capacity. Treat only small values as "frames".
        if hasattr(self.lib, 'PlayM4_GetBufferValue'):
            try:
                ret = int(self.lib.PlayM4_GetBufferValue(port, c_uint(1)))
                if 0 <= ret <= 20000:
                    return ret
                return 0
            except Exception as e:
                print(f"[PlayM4] GetBufferValue(buf=1) failed: {e}")
                return 0
        if not hasattr(self.lib, 'PlayM4_GetSourceBufferFrameNum'):
            return 0
        return 0

    def get_source_buffer_remain(self, port) -> int | None:
        """
        Get the current source buffer remaining size (SDK-defined units; commonly bytes buffered).

        Returns:
            int | None: Non-negative value if supported, otherwise None.
        """
        if not hasattr(self.lib, "PlayM4_GetSourceBufferRemain"):
            return None
        try:
            return int(self.lib.PlayM4_GetSourceBufferRemain(port))
        except Exception as e:
            print(f"[PlayM4] GetSourceBufferRemain failed: {e}")
            return None

    def get_last_error(self, port) -> int | None:
        """
        Get last PlayM4 error code for a port.

        Returns:
            int | None: Error code, or None if unsupported/failed.
        """
        if not hasattr(self.lib, "PlayM4_GetLastError"):
            return None
        try:
            return int(self.lib.PlayM4_GetLastError(port))
        except Exception as e:
            print(f"[PlayM4] GetLastError failed: {e}")
            return None
    
    def get_picture_size(self, port) -> tuple[int, int] | None:
        """
        Get actual decoded frame size.
        
        Args:
            port: Port number
        
        Returns:
            tuple: (width, height) or None if unavailable
        """
        if not hasattr(self.lib, 'PlayM4_GetPictureSize'):
            return None
        try:
            width = c_uint()
            height = c_uint()
            ret = self.lib.PlayM4_GetPictureSize(port, ctypes.byref(width), ctypes.byref(height))
            if ret >= 0 and width.value > 0 and height.value > 0:
                return (width.value, height.value)
            return None
        except Exception as e:
            print(f"[PlayM4] GetPictureSize failed: {e}")
            return None

    def get_file_time(self, port) -> int | None:
        """
        Get total file time in milliseconds if supported by PlayM4.

        Returns:
            int | None: Duration in milliseconds, or None if unsupported/failed.
        """
        if not hasattr(self.lib, 'PlayM4_GetFileTime'):
            return None
        try:
            return int(self.lib.PlayM4_GetFileTime(port))
        except Exception as e:
            print(f"[PlayM4] GetFileTime failed: {e}")
            return None

    def get_played_time(self, port) -> int | None:
        """
        Get played time in milliseconds from the current PlayM4 port.

        Returns:
            int | None: Played milliseconds, or None if unsupported/failed.
        """
        if not hasattr(self.lib, 'PlayM4_GetPlayedTime'):
            return None
        try:
            return int(self.lib.PlayM4_GetPlayedTime(port))
        except Exception as e:
            print(f"[PlayM4] GetPlayedTime failed: {e}")
            return None

    def get_played_time_ex(self, port) -> int | None:
        """
        Get extended played time in milliseconds if supported by this build.

        Returns:
            int | None: Played milliseconds, or None if unsupported/failed.
        """
        if not hasattr(self.lib, 'PlayM4_GetPlayedTimeEx'):
            return None
        try:
            return int(self.lib.PlayM4_GetPlayedTimeEx(port))
        except Exception as e:
            print(f"[PlayM4] GetPlayedTimeEx failed: {e}")
            return None

    def get_played_frames(self, port) -> int | None:
        """
        Get number of frames already played by PlayM4.

        Returns:
            int | None: Frame count, or None if unsupported/failed.
        """
        if not hasattr(self.lib, 'PlayM4_GetPlayedFrames'):
            return None
        try:
            return int(self.lib.PlayM4_GetPlayedFrames(port))
        except Exception as e:
            print(f"[PlayM4] GetPlayedFrames failed: {e}")
            return None

    def get_system_time_raw(self, port) -> PLAYM4_SYSTEM_TIME | None:
        """
        Get absolute frame time from PlayM4 as the raw SDK structure.

        Returns:
            PLAYM4_SYSTEM_TIME | None: Raw timestamp structure, or None if unavailable.
        """
        if not hasattr(self.lib, 'PlayM4_GetSystemTime'):
            return None
        try:
            system_time = PLAYM4_SYSTEM_TIME()
            ret = self.lib.PlayM4_GetSystemTime(port, ctypes.byref(system_time))
            if ret != 1:
                return None
            if system_time.dwYear <= 0 or system_time.dwMon <= 0 or system_time.dwDay <= 0:
                return None
            return system_time
        except Exception as e:
            print(f"[PlayM4] GetSystemTime failed: {e}")
            return None

    def get_system_time(self, port) -> datetime | None:
        """
        Get absolute frame time from PlayM4 as Python datetime.

        Returns:
            datetime | None: Decoded absolute frame timestamp, or None if unavailable.
        """
        system_time = self.get_system_time_raw(port)
        if system_time is None:
            return None
        try:
            return datetime(
                system_time.dwYear,
                system_time.dwMon,
                system_time.dwDay,
                system_time.dwHour,
                system_time.dwMin,
                system_time.dwSec,
                system_time.dwMs * 1000,
            )
        except ValueError as e:
            print(f"[PlayM4] GetSystemTime invalid value: {e}")
            return None

    def get_file_total_frames(self, port) -> int | None:
        """
        Get total frame count if supported by the current stream/file mode.

        Returns:
            int | None: Total frame count, or None if unsupported/failed.
        """
        if not hasattr(self.lib, 'PlayM4_GetFileTotalFrames'):
            return None
        try:
            return int(self.lib.PlayM4_GetFileTotalFrames(port))
        except Exception as e:
            print(f"[PlayM4] GetFileTotalFrames failed: {e}")
            return None
    
    def set_video_window(self, port, hwnd):
        """
        Explicitly set video window for rendering (alternative to Play window parameter)
        
        Args:
            port: Port number
            hwnd: Window handle (X11 window ID)
        """
        if not hasattr(self.lib, 'PlayM4_SetVideoWindow'):
            print("[PlayM4] PlayM4_SetVideoWindow not available in this build")
            return
        
        try:
            ret = self.lib.PlayM4_SetVideoWindow(port, c_void_p(hwnd))
            print(f"[PlayM4] SetVideoWindow(port={port}, hwnd={hwnd}) ret={ret}")
            if ret < 0:
                print(f"[PlayM4] SetVideoWindow returned error: {ret}")
        except Exception as e:
            print(f"[PlayM4] SetVideoWindow call failed: {e}")
    
    def set_display_region(self, port, left, top, right, bottom, hwnd=0, use_on_wnd=False):
        """
        Set display region/rect for video output scaling
        
        Args:
            port: Port number
            left: Left coordinate
            top: Top coordinate
            right: Right coordinate (width boundary)
            bottom: Bottom coordinate (height boundary)
            hwnd: Window handle (X11 window ID on Linux, 0 uses SetDisplayRegionOnWnd)
            use_on_wnd: Force use of SetDisplayRegionOnWnd instead of SetDisplayRegion
        """
        # Create RECT structure: [left, top, right, bottom]
        rect = RECT(left=left, top=top, right=right, bottom=bottom)
        ret = -1

        # Try SetDisplayRegionOnWnd first (more direct for X11)
        if use_on_wnd or not (hasattr(self.lib, 'PlayM4_SetDisplayRegion') and hwnd > 0):
            try:
                ret = self.lib.PlayM4_SetDisplayRegionOnWnd(port, ctypes.byref(rect))
                print(f"[PlayM4] SetDisplayRegionOnWnd({left},{top},{right},{bottom}) ret={ret}")
                if ret == 1:
                    # КРИТИЧНО: вызвать RefreshPlay чтобы PlayM4 пересчитал масштаб!
                    try:
                        self.lib.PlayM4_RefreshPlay(port)
                        print(f"[PlayM4] RefreshPlay called after SetDisplayRegionOnWnd")
                    except:
                        pass
                    return
                else:
                    raise PlayM4Error(f"SetDisplayRegionOnWnd failed: code {ret}")
            except Exception as e:
                print(f"[PlayM4] SetDisplayRegionOnWnd failed: {e}")
                # Fall through to try SetDisplayRegion

        # Fall back to SetDisplayRegion if hwnd provided
        if hasattr(self.lib, 'PlayM4_SetDisplayRegion') and hwnd > 0:
            try:
                # common parameters: (nPort, nRegionNum, RECT*, hDestWnd, bOpen)
                ret = self.lib.PlayM4_SetDisplayRegion(port, c_uint(0), ctypes.byref(rect), c_void_p(hwnd), 1)
                print(f"[PlayM4] PlayM4_SetDisplayRegion(port={port},0,RECT,hwnd={hwnd},1) ret={ret}")
                if ret == 1:
                    # Также вызовем RefreshPlay после SetDisplayRegion
                    try:
                        self.lib.PlayM4_RefreshPlay(ctypes.c_int(port))
                        print(f"[PlayM4] RefreshPlay called after SetDisplayRegion")
                    except:
                        pass
                    return
                raise PlayM4Error(f"PlayM4_SetDisplayRegion failed: code {ret}")
            except Exception as e:
                raise PlayM4Error(f"PlayM4_SetDisplayRegion call failed: {e}")
        else:
            raise PlayM4Error(f"SetDisplayRegion: no suitable function available (SetDisplayRegion={hasattr(self.lib, 'PlayM4_SetDisplayRegion')}, hwnd={hwnd})")
        raise PlayM4Error(f"SetDisplayRegion failed: code {ret}")
    
    def set_decoded_callback(self, port, callback_func):
        """
        Set decoded frame callback for raw video data (YUV420P/YV12)

        Args:
            port: Port number
            callback_func: Callback function matching the native DecCBFun signature:
                           callback(nPort, pBuf, nSize, pFrameInfo, nRes1, nRes2)
        """
        try:
            if hasattr(self.lib, 'PlayM4_SetDecCallBack'):
                ret = self.lib.PlayM4_SetDecCallBack(port, callback_func)
                print(f"[PlayM4] SetDecCallBack ret={ret}")
                if ret < 0:
                    raise PlayM4Error(f"SetDecCallBack failed: {ret}")
            elif hasattr(self.lib, 'PlayM4_SetDecCallBackEx'):
                ret = self.lib.PlayM4_SetDecCallBackEx(port, callback_func)
                print(f"[PlayM4] SetDecCallBackEx ret={ret}")
                if ret < 0:
                    raise PlayM4Error(f"SetDecCallBackEx failed: {ret}")
            else:
                print("[PlayM4] Warning: No decoded callback function available in this build")
        except Exception as e:
            raise PlayM4Error(f"Set decoded callback failed: {e}")


def get_playm4():
    # Simple test
    try:
        pm4 = PlayM4()
        port = pm4.get_port()
        print(f"Got port: {port}")
        pm4.free_port(port)
        print("PlayM4 library loaded and working!")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
