from __future__ import annotations

import ctypes
import logging
import os
import queue
import threading
from ctypes import POINTER, Structure, byref, c_char, c_char_p, c_int, c_uint16, c_uint32, c_ubyte, c_void_p
from datetime import datetime
from pathlib import Path
from typing import Callable

from .const import (
    ALARM_TYPE_NAMES,
    COMMAND_NAMES,
    COMM_ALARM,
    COMM_ALARM_V30,
    COMM_ALARM_V40,
    COMM_ALARM_RULE,
    MACADDR_LEN,
    MAX_ALARMIN_V30,
    MAX_ALARMOUT_V30,
    MAX_AUDIO_V30,
    MAX_CHANNUM_V30,
    MAX_DISKNUM_V30,
    MAX_LINK,
    NAME_LEN,
    NET_DVR_DEV_ADDRESS_MAX_LEN,
    NET_DVR_LOGIN_PASSWD_MAX_LEN,
    NET_DVR_LOGIN_USERNAME_MAX_LEN,
    NET_SDK_INIT_CFG_LIBEAY_PATH,
    NET_SDK_INIT_CFG_SDK_PATH,
    NET_SDK_INIT_CFG_SSLEAY_PATH,
    NET_SDK_MAX_FILE_PATH,
    SERIALNO_LEN,
    STREAM_ID_LEN,
    VCA_EVENT_NAMES,
)
from .exceptions import SDKCallError
from .models import AlarmEvent, AlarmSetupOptions, AlarmSource, ConnectionParams
from .vendor import HikvisionRuntimeLayout, load_hcnetsdk

logger = logging.getLogger(__name__)

LONG = c_int
DWORD = c_uint32
WORD = c_uint16
BYTE = c_ubyte
BOOL = c_int
HWND = DWORD
CALLBACK = ctypes.CFUNCTYPE
RTLD_LAZY = int(getattr(ctypes, "RTLD_LAZY", getattr(os, "RTLD_LAZY", 0x1)))
RTLD_NOLOAD = int(getattr(os, "RTLD_NOLOAD", 0))


class NET_DVR_TIME_EX(Structure):
    _fields_ = [
        ("wYear", WORD),
        ("byMonth", BYTE),
        ("byDay", BYTE),
        ("byHour", BYTE),
        ("byMinute", BYTE),
        ("bySecond", BYTE),
        ("byRes", BYTE),
    ]


class NET_DVR_DEVICEINFO_V30(Structure):
    _fields_ = [
        ("sSerialNumber", BYTE * SERIALNO_LEN),
        ("byAlarmInPortNum", BYTE),
        ("byAlarmOutPortNum", BYTE),
        ("byDiskNum", BYTE),
        ("byDVRType", BYTE),
        ("byChanNum", BYTE),
        ("byStartChan", BYTE),
        ("byAudioChanNum", BYTE),
        ("byIPChanNum", BYTE),
        ("byZeroChanNum", BYTE),
        ("byMainProto", BYTE),
        ("bySubProto", BYTE),
        ("bySupport", BYTE),
        ("bySupport1", BYTE),
        ("bySupport2", BYTE),
        ("wDevType", WORD),
        ("bySupport3", BYTE),
        ("byMultiStreamProto", BYTE),
        ("byStartDChan", BYTE),
        ("byStartDTalkChan", BYTE),
        ("byHighDChanNum", BYTE),
        ("bySupport4", BYTE),
        ("byLanguageType", BYTE),
        ("byVoiceInChanNum", BYTE),
        ("byStartVoiceInChanNo", BYTE),
        ("bySupport5", BYTE),
        ("bySupport6", BYTE),
        ("byMirrorChanNum", BYTE),
        ("wStartMirrorChanNo", WORD),
        ("bySupport7", BYTE),
        ("byRes2", BYTE),
    ]


class NET_DVR_DEVICEINFO_V40(Structure):
    _fields_ = [
        ("struDeviceV30", NET_DVR_DEVICEINFO_V30),
        ("bySupportLock", BYTE),
        ("byRetryLoginTime", BYTE),
        ("byPasswordLevel", BYTE),
        ("byProxyType", BYTE),
        ("dwSurplusLockTime", DWORD),
        ("byCharEncodeType", BYTE),
        ("bySupportDev5", BYTE),
        ("bySupport", BYTE),
        ("byLoginMode", BYTE),
        ("dwOEMCode", DWORD),
        ("iResidualValidity", ctypes.c_int32),
        ("byResidualValidity", BYTE),
        ("bySingleStartDTalkChan", BYTE),
        ("bySingleDTalkChanNums", BYTE),
        ("byPassWordResetLevel", BYTE),
        ("bySupportStreamEncrypt", BYTE),
        ("byMarketType", BYTE),
        ("byTLSCap", BYTE),
        ("byRes2", BYTE * 237),
    ]


LOGIN_RESULT_CALLBACK = CALLBACK(None, LONG, DWORD, POINTER(NET_DVR_DEVICEINFO_V30), c_void_p)


class NET_DVR_USER_LOGIN_INFO(Structure):
    _fields_ = [
        ("sDeviceAddress", c_char * NET_DVR_DEV_ADDRESS_MAX_LEN),
        ("byUseTransport", BYTE),
        ("wPort", WORD),
        ("sUserName", c_char * NET_DVR_LOGIN_USERNAME_MAX_LEN),
        ("sPassword", c_char * NET_DVR_LOGIN_PASSWD_MAX_LEN),
        ("cbLoginResult", LOGIN_RESULT_CALLBACK),
        ("pUser", c_void_p),
        ("bUseAsynLogin", BOOL),
        ("byProxyType", BYTE),
        ("byUseUTCTime", BYTE),
        ("byLoginMode", BYTE),
        ("byHttps", BYTE),
        ("iProxyID", LONG),
        ("byVerifyMode", BYTE),
        ("byRes3", BYTE * 119),
    ]


class NET_DVR_LOCAL_SDK_PATH(Structure):
    _fields_ = [
        ("sPath", c_char * NET_SDK_MAX_FILE_PATH),
        ("byRes", BYTE * 128),
    ]


class NET_DVR_SETUPALARM_PARAM(Structure):
    _fields_ = [
        ("dwSize", DWORD),
        ("byLevel", BYTE),
        ("byAlarmInfoType", BYTE),
        ("byRetAlarmTypeV40", BYTE),
        ("byRetDevInfoVersion", BYTE),
        ("byRetVQDAlarmType", BYTE),
        ("byFaceAlarmDetection", BYTE),
        ("bySupport", BYTE),
        ("byBrokenNetHttp", BYTE),
        ("wTaskNo", WORD),
        ("byDeployType", BYTE),
        ("bySubScription", BYTE),
        ("byRes1", BYTE * 2),
        ("byAlarmTypeURL", BYTE),
        ("byCustomCtrl", BYTE),
    ]


class NET_DVR_PREVIEWINFO(Structure):
    _fields_ = [
        ("lChannel", LONG),
        ("dwStreamType", DWORD),
        ("dwLinkMode", DWORD),
        ("hPlayWnd", HWND),
        ("bBlocked", DWORD),
        ("bPassbackRecord", DWORD),
        ("byPreviewMode", BYTE),
        ("byStreamID", BYTE * STREAM_ID_LEN),
        ("byProtoType", BYTE),
        ("byRes1", BYTE),
        ("byVideoCodingType", BYTE),
        ("dwDisplayBufNum", DWORD),
        ("byNPQMode", BYTE),
        ("byRecvMetaData", BYTE),
        ("byDataType", BYTE),
        ("byRes", BYTE * 213),
    ]


class NET_DVR_ALARMER(Structure):
    _fields_ = [
        ("byUserIDValid", BYTE),
        ("bySerialValid", BYTE),
        ("byVersionValid", BYTE),
        ("byDeviceNameValid", BYTE),
        ("byMacAddrValid", BYTE),
        ("byLinkPortValid", BYTE),
        ("byDeviceIPValid", BYTE),
        ("bySocketIPValid", BYTE),
        ("lUserID", LONG),
        ("sSerialNumber", BYTE * SERIALNO_LEN),
        ("dwDeviceVersion", DWORD),
        ("sDeviceName", c_char * NAME_LEN),
        ("byMacAddr", BYTE * MACADDR_LEN),
        ("wLinkPort", WORD),
        ("sDeviceIP", c_char * 128),
        ("sSocketIP", c_char * 128),
        ("byIpProtocol", BYTE),
        ("byRes1", BYTE * 2),
        ("bJSONBroken", BYTE),
        ("wSocketPort", WORD),
        ("byRes2", BYTE * 6),
    ]


class NET_DVR_ALARMINFO_V30(Structure):
    _fields_ = [
        ("dwAlarmType", DWORD),
        ("dwAlarmInputNumber", DWORD),
        ("byAlarmOutputNumber", BYTE * MAX_ALARMOUT_V30),
        ("byAlarmRelateChannel", BYTE * MAX_CHANNUM_V30),
        ("byChannel", BYTE * MAX_CHANNUM_V30),
        ("byDiskNumber", BYTE * MAX_DISKNUM_V30),
    ]


class NET_DVR_IPADDR(Structure):
    _fields_ = [
        ("sIpV4", c_char * 16),
        ("byIPv6", BYTE * 128),
    ]


class NET_DVR_CHANNELSTATE_V30(Structure):
    _fields_ = [
        ("byRecordStatic", BYTE),
        ("bySignalStatic", BYTE),
        ("byHardwareStatic", BYTE),
        ("byRes1", BYTE),
        ("dwBitRate", DWORD),
        ("dwLinkNum", DWORD),
        ("struClientIP", NET_DVR_IPADDR * MAX_LINK),
        ("dwIPLinkNum", DWORD),
        ("byExceedMaxLink", BYTE),
        ("byRes", BYTE * 3),
        ("dwAllBitRate", DWORD),
        ("dwChannelNo", DWORD),
    ]


class NET_DVR_DISKSTATE(Structure):
    _fields_ = [
        ("dwVolume", DWORD),
        ("dwFreeSpace", DWORD),
        ("dwHardDiskStatic", DWORD),
    ]


class NET_DVR_WORKSTATE_V30(Structure):
    _fields_ = [
        ("dwDeviceStatic", DWORD),
        ("struHardDiskStatic", NET_DVR_DISKSTATE * MAX_DISKNUM_V30),
        ("struChanStatic", NET_DVR_CHANNELSTATE_V30 * MAX_CHANNUM_V30),
        ("byAlarmInStatic", BYTE * MAX_ALARMIN_V30),
        ("byAlarmOutStatic", BYTE * MAX_ALARMOUT_V30),
        ("dwLocalDisplay", DWORD),
        ("byAudioChanStatus", BYTE * MAX_AUDIO_V30),
        ("byRes", BYTE * 10),
    ]


class NET_DVR_IO_ALARM(Structure):
    _fields_ = [
        ("dwAlarmInputNo", DWORD),
        ("dwTrigerAlarmOutNum", DWORD),
        ("dwTrigerRecordChanNum", DWORD),
    ]


class NET_DVR_ALARM_CHANNEL(Structure):
    _fields_ = [
        ("dwAlarmChanNum", DWORD),
        ("dwPicLen", DWORD),
        ("byPicURL", BYTE),
        ("byTarget", BYTE),
        ("byRes1", BYTE * 2),
        ("pDataBuff", c_void_p),
    ]


class NET_DVR_ALARM_HARD_DISK(Structure):
    _fields_ = [("dwAlarmHardDiskNum", DWORD)]


class NET_DVR_RECORDING_HOST(Structure):
    _fields_ = [
        ("bySubAlarmType", BYTE),
        ("byRes1", BYTE * 3),
        ("struRecordEndTime", NET_DVR_TIME_EX),
    ]


class NET_DVR_VOLTAGE_INSTABLE(Structure):
    _fields_ = [
        ("fVoltageValue", ctypes.c_float),
        ("byVoltageAlarmType", BYTE),
        ("byRes1", BYTE * 3),
    ]


class NET_DVR_PT_LOCKING(Structure):
    _fields_ = [
        ("fTemperature", ctypes.c_float),
        ("dwCustomInfoLength", DWORD),
        ("pCustomInfo", c_void_p),
        ("byType", BYTE),
        ("byDeicingEnabled", BYTE),
        ("byRes2", BYTE * 2),
        ("dwChannel", DWORD),
    ]


class NET_DVR_LOG_EXCEPTION(Structure):
    _fields_ = [("byExceptionType", BYTE)]


class NET_DVR_ABNORMAL_REBOOT(Structure):
    _fields_ = [
        ("struAlarmTime", NET_DVR_TIME_EX),
        ("byExceptionType", BYTE),
        ("byRes1", BYTE * 3),
    ]


class NET_DVR_ALARM_FIXED_UNION(ctypes.Union):
    _fields_ = [
        ("byUnionLen", BYTE * 116),
        ("struIOAlarm", NET_DVR_IO_ALARM),
        ("struAlarmChannel", NET_DVR_ALARM_CHANNEL),
        ("struAlarmHardDisk", NET_DVR_ALARM_HARD_DISK),
        ("struRecordingHost", NET_DVR_RECORDING_HOST),
        ("struVoltageInstable", NET_DVR_VOLTAGE_INSTABLE),
        ("struPTLocking", NET_DVR_PT_LOCKING),
        ("struLogException", NET_DVR_LOG_EXCEPTION),
        ("struAbnormalReboot", NET_DVR_ABNORMAL_REBOOT),
    ]


class NET_DVR_ALRAM_FIXED_HEADER(Structure):
    _fields_ = [
        ("dwAlarmType", DWORD),
        ("struAlarmTime", NET_DVR_TIME_EX),
        ("uStruAlarm", NET_DVR_ALARM_FIXED_UNION),
        ("pRes", c_void_p),
        ("byTimeDiffFlag", BYTE),
        ("cTimeDifferenceH", ctypes.c_byte),
        ("cTimeDifferenceM", ctypes.c_byte),
        ("byRes", BYTE),
        ("wDevInfoIvmsChannel", WORD),
        ("byRes2", BYTE * 2),
    ]


class NET_DVR_ALARMINFO_V40(Structure):
    _fields_ = [
        ("struAlarmFixedHeader", NET_DVR_ALRAM_FIXED_HEADER),
        ("pAlarmData", c_void_p),
    ]


class NET_DVR_IPADDR(Structure):
    _fields_ = [
        ("sIpV4", c_char * 16),
        ("byIPv6", BYTE * 128),
    ]


class NET_VCA_POINT(Structure):
    _fields_ = [
        ("fX", ctypes.c_float),
        ("fY", ctypes.c_float),
    ]


class NET_VCA_RECT(Structure):
    _fields_ = [
        ("fX", ctypes.c_float),
        ("fY", ctypes.c_float),
        ("fWidth", ctypes.c_float),
        ("fHeight", ctypes.c_float),
    ]


class NET_VCA_POLYGON(Structure):
    _fields_ = [
        ("dwPointNum", DWORD),
        ("struPos", NET_VCA_POINT * 10),
    ]


class NET_VCA_INTRUSION(Structure):
    _fields_ = [
        ("struRegion", NET_VCA_POLYGON),
        ("wDuration", WORD),
        ("bySensitivity", BYTE),
        ("byRate", BYTE),
        ("byDetectionTarget", BYTE),
        ("byPriority", BYTE),
        ("byAlarmConfidence", BYTE),
        ("byRecordConfidence", BYTE),
    ]


class NET_VCA_AREA(Structure):
    _fields_ = [
        ("struRegion", NET_VCA_POLYGON),
        ("bySensitivity", BYTE),
        ("byDetectionTarget", BYTE),
        ("byPriority", BYTE),
        ("byRes", BYTE * 5),
    ]


class NET_VCA_LINE(Structure):
    _fields_ = [
        ("struStart", NET_VCA_POINT),
        ("struEnd", NET_VCA_POINT),
    ]


class NET_VCA_TRAVERSE_PLANE(Structure):
    _fields_ = [
        ("struPlaneBottom", NET_VCA_LINE),
        ("dwCrossDirection", DWORD),
        ("bySensitivity", BYTE),
        ("byPlaneHeight", BYTE),
        ("byDetectionTarget", BYTE),
        ("byPriority", BYTE),
        ("byAlarmConfidence", BYTE),
        ("byRecordConfidence", BYTE),
        ("byRes2", BYTE * 34),
    ]


class NET_VCA_EVENT_UNION(ctypes.Union):
    _fields_ = [
        ("uLen", DWORD * 23),
        ("struTraversePlane", NET_VCA_TRAVERSE_PLANE),
        ("struArea", NET_VCA_AREA),
        ("struIntrusion", NET_VCA_INTRUSION),
    ]


class NET_VCA_RULE_INFO(Structure):
    _fields_ = [
        ("byRuleID", BYTE),
        ("bySceneID", BYTE),
        ("wEventTypeEx", WORD),
        ("byRuleName", BYTE * NAME_LEN),
        ("dwEventType", DWORD),
        ("uEventParam", NET_VCA_EVENT_UNION),
    ]


class NET_VCA_TARGET_INFO(Structure):
    _fields_ = [
        ("dwID", DWORD),
        ("struRect", NET_VCA_RECT),
        ("byRes", BYTE * 4),
    ]


class NET_VCA_DEV_INFO(Structure):
    _fields_ = [
        ("struDevIP", NET_DVR_IPADDR),
        ("wPort", WORD),
        ("byChannel", BYTE),
        ("byIvmsChannel", BYTE),
    ]


class NET_VCA_RULE_ALARM(Structure):
    _fields_ = [
        ("dwSize", DWORD),
        ("dwRelativeTime", DWORD),
        ("dwAbsTime", DWORD),
        ("struRuleInfo", NET_VCA_RULE_INFO),
        ("struTargetInfo", NET_VCA_TARGET_INFO),
        ("struDevInfo", NET_VCA_DEV_INFO),
        ("dwPicDataLen", DWORD),
        ("byPicType", BYTE),
        ("byRelAlarmPicNum", BYTE),
        ("bySmart", BYTE),
        ("byPicTransType", BYTE),
        ("dwAlarmID", DWORD),
        ("wDevInfoIvmsChannelEx", WORD),
        ("byRelativeTimeFlag", BYTE),
        ("byAppendInfoUploadEnabled", BYTE),
        ("pAppendInfo", c_void_p),
        ("pImage", c_void_p),
    ]


MSG_CALLBACK = CALLBACK(None, LONG, POINTER(NET_DVR_ALARMER), c_void_p, DWORD, c_void_p)
REALDATA_CALLBACK = CALLBACK(None, LONG, DWORD, POINTER(BYTE), DWORD, c_void_p)


def _decode_text(value: bytes) -> str:
    raw = value.split(b"\x00", 1)[0]
    if not raw:
        return ""
    for encoding in ("utf-8", "gbk", "latin1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _mac_to_string(raw: bytes) -> str:
    data = raw[:MACADDR_LEN]
    if not any(data):
        return ""
    return ":".join(f"{value:02x}" for value in data)


def _active_indexes(values: ctypes.Array[BYTE], *, start_at_one: bool = True) -> list[int]:
    result: list[int] = []
    for index, value in enumerate(values):
        if int(value) == 0:
            continue
        result.append(index + 1 if start_at_one else index)
    return result


def _read_dword_array(pointer_value: int | None, count: int) -> list[int]:
    if not pointer_value or count <= 0:
        return []
    data_pointer = ctypes.cast(pointer_value, POINTER(DWORD))
    return [int(data_pointer[index]) for index in range(count)]


def _filter_pointer_values(values: list[int], *, allow_zero: bool = False) -> list[int]:
    result: list[int] = []
    for value in values:
        if value == 0xFFFFFFFF:
            continue
        if not allow_zero and value == 0:
            continue
        result.append(value)
    return result


def _decode_optional_buffer(pointer_value: int | None, length: int) -> bytes:
    if not pointer_value or length <= 0:
        return b""
    return ctypes.string_at(pointer_value, length)


def _parse_time_ex(value: NET_DVR_TIME_EX) -> datetime | None:
    try:
        if value.wYear == 0:
            return None
        return datetime(
            int(value.wYear),
            int(value.byMonth),
            int(value.byDay),
            int(value.byHour),
            int(value.byMinute),
            int(value.bySecond),
        )
    except ValueError:
        return None


def _parse_unix_timestamp(value: int) -> datetime | None:
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value)
    except (OSError, OverflowError, ValueError):
        return None


def _parse_hik_packed_timestamp(value: int) -> datetime | None:
    if value <= 0:
        return None
    year = (value >> 26) + 2000
    month = (value >> 22) & 0x0F
    day = (value >> 17) & 0x1F
    hour = (value >> 12) & 0x1F
    minute = (value >> 6) & 0x3F
    second = value & 0x3F
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _rect_to_dict(rect: NET_VCA_RECT) -> dict[str, float]:
    return {
        "x": round(float(rect.fX), 6),
        "y": round(float(rect.fY), 6),
        "width": round(float(rect.fWidth), 6),
        "height": round(float(rect.fHeight), 6),
    }


def _polygon_to_points(polygon: NET_VCA_POLYGON) -> list[dict[str, float]]:
    point_count = min(int(polygon.dwPointNum), len(polygon.struPos))
    return [
        {
            "x": round(float(polygon.struPos[index].fX), 6),
            "y": round(float(polygon.struPos[index].fY), 6),
        }
        for index in range(point_count)
    ]


def _build_alarm_source(alarmer: NET_DVR_ALARMER | None) -> AlarmSource | None:
    if alarmer is None:
        return None

    user_id = int(alarmer.lUserID) if int(alarmer.byUserIDValid) else None
    socket_port = int(alarmer.wSocketPort) if int(alarmer.bySocketIPValid) else None
    ip_protocol = int(alarmer.byIpProtocol) if int(alarmer.byDeviceIPValid) else None

    return AlarmSource(
        user_id=user_id,
        serial_number=_decode_text(bytes(alarmer.sSerialNumber)) if int(alarmer.bySerialValid) else "",
        device_name=_decode_text(bytes(alarmer.sDeviceName)) if int(alarmer.byDeviceNameValid) else "",
        device_ip=_decode_text(bytes(alarmer.sDeviceIP)) if int(alarmer.byDeviceIPValid) else "",
        socket_ip=_decode_text(bytes(alarmer.sSocketIP)) if int(alarmer.bySocketIPValid) else "",
        mac_address=_mac_to_string(bytes(alarmer.byMacAddr)) if int(alarmer.byMacAddrValid) else "",
        socket_port=socket_port,
        ip_protocol=ip_protocol,
    )


def parse_alarm_event(
    command: int,
    alarmer: NET_DVR_ALARMER | None,
    payload: bytes,
) -> AlarmEvent:
    command_name = COMMAND_NAMES.get(command, f"UNKNOWN_{command:#x}")
    source = _build_alarm_source(alarmer)
    details: dict[str, object] = {}
    alarm_type: int | None = None
    event_time: datetime | None = None

    if command == COMM_ALARM_V30 and len(payload) >= ctypes.sizeof(NET_DVR_ALARMINFO_V30):
        alarm_info = NET_DVR_ALARMINFO_V30.from_buffer_copy(payload[: ctypes.sizeof(NET_DVR_ALARMINFO_V30)])
        alarm_type = int(alarm_info.dwAlarmType)
        details = {
            "alarm_input_number": int(alarm_info.dwAlarmInputNumber),
            "triggered_alarm_outputs": _active_indexes(alarm_info.byAlarmOutputNumber),
            "record_channels": _active_indexes(alarm_info.byAlarmRelateChannel),
            "active_channels": _active_indexes(alarm_info.byChannel),
            "active_disks": _active_indexes(alarm_info.byDiskNumber),
        }
    elif command == COMM_ALARM_V40 and len(payload) >= 12:
        alarm_type = int.from_bytes(payload[0:4], "little", signed=False)
        time_value = NET_DVR_TIME_EX.from_buffer_copy(payload[4:12])
        event_time = _parse_time_ex(time_value)
        union_data = payload[12:]
        if len(union_data) >= 12:
            details["alarm_input_number"] = int.from_bytes(union_data[0:4], "little", signed=False)
            details["triggered_alarm_output_count"] = int.from_bytes(union_data[4:8], "little", signed=False)
            details["triggered_record_channel_count"] = int.from_bytes(union_data[8:12], "little", signed=False)
        details["raw_header_hex"] = payload[:64].hex()
    elif command == COMM_ALARM:
        details["raw_payload_hex"] = payload[:64].hex()
    else:
        details["raw_payload_hex"] = payload[:64].hex()

    return AlarmEvent(
        command=command,
        command_name=command_name,
        alarm_type=alarm_type,
        alarm_type_name=ALARM_TYPE_NAMES.get(alarm_type) if alarm_type is not None else None,
        source=source,
        event_time=event_time,
        details=details,
        payload=payload,
    )


def parse_alarm_event_from_native(
    command: int,
    alarmer: NET_DVR_ALARMER | None,
    native_pointer: int | None,
    buf_len: int,
) -> AlarmEvent:
    logger.debug(
        "parse_alarm_event_from_native: command=%s (%#x), buf_len=%d, v40_struct_size=%d, native_pointer=%s",
        COMMAND_NAMES.get(command, "UNKNOWN"),
        command,
        buf_len,
        ctypes.sizeof(NET_DVR_ALARMINFO_V40),
        "set" if native_pointer else "null",
    )
    payload = ctypes.string_at(native_pointer, buf_len) if native_pointer and buf_len else b""

    if command != COMM_ALARM_V40 or not native_pointer or buf_len < ctypes.sizeof(NET_DVR_ALARMINFO_V40):
        if command == COMM_ALARM_RULE and native_pointer and buf_len >= ctypes.sizeof(NET_VCA_RULE_ALARM):
            rule_alarm = ctypes.cast(native_pointer, POINTER(NET_VCA_RULE_ALARM)).contents
            source = _build_alarm_source(alarmer)
            event_type = int(rule_alarm.struRuleInfo.wEventTypeEx) or int(rule_alarm.struRuleInfo.dwEventType)
            details: dict[str, object] = {
                "rule_id": int(rule_alarm.struRuleInfo.byRuleID),
                "scene_id": int(rule_alarm.struRuleInfo.bySceneID),
                "event_type": event_type,
                "event_name": VCA_EVENT_NAMES.get(event_type),
                "rule_name": _decode_text(bytes(rule_alarm.struRuleInfo.byRuleName)),
                "target_id": int(rule_alarm.struTargetInfo.dwID),
                "target_rect": _rect_to_dict(rule_alarm.struTargetInfo.struRect),
                "device_channel": int(rule_alarm.struDevInfo.byChannel),
                "ivms_channel": int(rule_alarm.wDevInfoIvmsChannelEx)
                or int(rule_alarm.struDevInfo.byIvmsChannel),
                "device_port": int(rule_alarm.struDevInfo.wPort),
                "relative_time": int(rule_alarm.dwRelativeTime),
                "absolute_time": int(rule_alarm.dwAbsTime),
                "relative_time_flag": bool(rule_alarm.byRelativeTimeFlag),
                "alarm_id": int(rule_alarm.dwAlarmID),
                "picture_length": int(rule_alarm.dwPicDataLen),
                "picture_type": int(rule_alarm.byPicType),
                "related_alarm_picture_count": int(rule_alarm.byRelAlarmPicNum),
                "smart": bool(rule_alarm.bySmart),
                "picture_transport": "url" if int(rule_alarm.byPicTransType) else "binary",
                "append_info_enabled": bool(rule_alarm.byAppendInfoUploadEnabled),
                "device_vca_ip": _decode_text(bytes(rule_alarm.struDevInfo.struDevIP.sIpV4)),
            }

            relative_time_raw = int(rule_alarm.dwRelativeTime)
            absolute_time_raw = int(rule_alarm.dwAbsTime)
            relative_time = _parse_hik_packed_timestamp(relative_time_raw)
            absolute_time = _parse_hik_packed_timestamp(absolute_time_raw)
            details["relative_time"] = relative_time_raw
            details["absolute_time"] = absolute_time_raw
            details["relative_time_decoded"] = relative_time
            details["absolute_time_decoded"] = absolute_time

            if event_type == 4:
                intrusion = rule_alarm.struRuleInfo.uEventParam.struIntrusion
                details["rule_config"] = {
                    "region_points": _polygon_to_points(intrusion.struRegion),
                    "duration": int(intrusion.wDuration),
                    "sensitivity": int(intrusion.bySensitivity),
                    "rate": int(intrusion.byRate),
                    "detection_target": int(intrusion.byDetectionTarget),
                    "priority": int(intrusion.byPriority),
                    "alarm_confidence": int(intrusion.byAlarmConfidence),
                    "record_confidence": int(intrusion.byRecordConfidence),
                }
            elif event_type in {2, 3}:
                area = rule_alarm.struRuleInfo.uEventParam.struArea
                details["rule_config"] = {
                    "region_points": _polygon_to_points(area.struRegion),
                    "sensitivity": int(area.bySensitivity),
                    "detection_target": int(area.byDetectionTarget),
                    "priority": int(area.byPriority),
                }
            elif event_type == 1:
                plane = rule_alarm.struRuleInfo.uEventParam.struTraversePlane
                details["rule_config"] = {
                    "line": {
                        "start": {
                            "x": round(float(plane.struPlaneBottom.struStart.fX), 6),
                            "y": round(float(plane.struPlaneBottom.struStart.fY), 6),
                        },
                        "end": {
                            "x": round(float(plane.struPlaneBottom.struEnd.fX), 6),
                            "y": round(float(plane.struPlaneBottom.struEnd.fY), 6),
                        },
                    },
                    "cross_direction": int(plane.dwCrossDirection),
                    "sensitivity": int(plane.bySensitivity),
                    "plane_height": int(plane.byPlaneHeight),
                    "detection_target": int(plane.byDetectionTarget),
                    "priority": int(plane.byPriority),
                    "alarm_confidence": int(plane.byAlarmConfidence),
                    "record_confidence": int(plane.byRecordConfidence),
                }

            image_data = _decode_optional_buffer(rule_alarm.pImage, int(rule_alarm.dwPicDataLen))
            if image_data:
                if int(rule_alarm.byPicTransType):
                    details["picture_url"] = _decode_text(image_data)
                else:
                    details["picture_bytes_length"] = len(image_data)

            event_time = None
            if int(rule_alarm.byRelativeTimeFlag):
                event_time = relative_time
            if event_time is None:
                event_time = absolute_time

            return AlarmEvent(
                command=command,
                command_name=COMMAND_NAMES.get(command, f"UNKNOWN_{command:#x}"),
                alarm_type=event_type,
                alarm_type_name=VCA_EVENT_NAMES.get(event_type),
                source=source,
                event_time=event_time,
                details=details,
                payload=payload,
            )

        logger.debug(
            "parse_alarm_event_from_native fallback: command=%s (%#x), is_v40=%s, has_pointer=%s, enough_for_v40=%s",
            COMMAND_NAMES.get(command, "UNKNOWN"),
            command,
            command == COMM_ALARM_V40,
            bool(native_pointer),
            buf_len >= ctypes.sizeof(NET_DVR_ALARMINFO_V40),
        )
        return parse_alarm_event(command, alarmer, payload)

    alarm_info = ctypes.cast(native_pointer, POINTER(NET_DVR_ALARMINFO_V40)).contents
    header = alarm_info.struAlarmFixedHeader
    alarm_type = int(header.dwAlarmType)
    source = _build_alarm_source(alarmer)
    details: dict[str, object] = {
        "time_offset_valid": bool(header.byTimeDiffFlag),
        "time_offset_hours": int(header.cTimeDifferenceH),
        "time_offset_minutes": int(header.cTimeDifferenceM),
        "ivms_channel": int(header.wDevInfoIvmsChannel),
    }
    event_time = _parse_time_ex(header.struAlarmTime)

    if alarm_type == 0:
        io_alarm = header.uStruAlarm.struIOAlarm
        alarm_out_count = int(io_alarm.dwTrigerAlarmOutNum)
        record_chan_count = int(io_alarm.dwTrigerRecordChanNum)
        data_values = _read_dword_array(
            alarm_info.pAlarmData,
            alarm_out_count + record_chan_count,
        )
        details.update(
            {
                "alarm_input_number": int(io_alarm.dwAlarmInputNo),
                "triggered_alarm_outputs": _filter_pointer_values(data_values[:alarm_out_count]),
                "triggered_record_channels": _filter_pointer_values(
                    data_values[alarm_out_count : alarm_out_count + record_chan_count]
                ),
            }
        )
    elif alarm_type in {1, 4, 5}:
        hard_disk = header.uStruAlarm.struAlarmHardDisk
        disk_count = int(hard_disk.dwAlarmHardDiskNum)
        details["active_disks"] = _filter_pointer_values(
            _read_dword_array(alarm_info.pAlarmData, disk_count)
        )
    elif alarm_type in {2, 3, 6, 9, 10, 11, 13, 15, 16, 19, 28}:
        channel_alarm = header.uStruAlarm.struAlarmChannel
        channel_count = int(channel_alarm.dwAlarmChanNum)
        picture_len = int(channel_alarm.dwPicLen)
        picture_mode = "url" if int(channel_alarm.byPicURL) else "binary"
        channel_values = _filter_pointer_values(
            _read_dword_array(alarm_info.pAlarmData, channel_count)
        )
        details.update(
            {
                "alarm_channels": channel_values,
                "alarm_channel_count": channel_count,
                "picture_length": picture_len,
                "picture_mode": picture_mode,
                "target_type": int(channel_alarm.byTarget),
            }
        )
        picture_data = _decode_optional_buffer(channel_alarm.pDataBuff, picture_len)
        if picture_data:
            if picture_mode == "url":
                details["picture_url"] = _decode_text(picture_data)
            else:
                details["picture_bytes_length"] = len(picture_data)
    elif alarm_type in {20, 21}:
        recording_host = header.uStruAlarm.struRecordingHost
        details.update(
            {
                "sub_alarm_type": int(recording_host.bySubAlarmType),
                "record_end_time": _parse_time_ex(recording_host.struRecordEndTime),
            }
        )
    elif alarm_type == 31:
        voltage_alarm = header.uStruAlarm.struVoltageInstable
        details.update(
            {
                "voltage_value": float(voltage_alarm.fVoltageValue),
                "voltage_alarm_type": int(voltage_alarm.byVoltageAlarmType),
            }
        )
    elif alarm_type == 32:
        pt_locking = header.uStruAlarm.struPTLocking
        custom_info_length = int(pt_locking.dwCustomInfoLength)
        custom_info = _decode_optional_buffer(pt_locking.pCustomInfo, custom_info_length)
        details.update(
            {
                "temperature": float(pt_locking.fTemperature),
                "custom_info_length": custom_info_length,
                "pt_locking_type": int(pt_locking.byType),
                "deicing_enabled": bool(pt_locking.byDeicingEnabled),
                "channel": int(pt_locking.dwChannel),
            }
        )
        if custom_info:
            details["custom_info"] = _decode_text(custom_info)
    elif alarm_type == 33:
        details["exception_type"] = int(header.uStruAlarm.struLogException.byExceptionType)
    elif alarm_type == 34:
        abnormal_reboot = header.uStruAlarm.struAbnormalReboot
        details.update(
            {
                "reboot_alarm_time": _parse_time_ex(abnormal_reboot.struAlarmTime),
                "exception_type": int(abnormal_reboot.byExceptionType),
            }
        )

    return AlarmEvent(
        command=command,
        command_name=COMMAND_NAMES.get(command, f"UNKNOWN_{command:#x}"),
        alarm_type=alarm_type,
        alarm_type_name=ALARM_TYPE_NAMES.get(alarm_type),
        source=source,
        event_time=event_time,
        details=details,
        payload=payload,
    )


class HCNetSDK:
    def __init__(self, runtime_root: str | Path | None = None) -> None:
        self._sdk, self.layout = load_hcnetsdk(runtime_root)
        self._initialized = False
        self._path_buffers: list[object] = []
        self._callbacks: dict[int, MSG_CALLBACK] = {}
        self._realplay_callbacks: list[REALDATA_CALLBACK] = []
        self._playctrl = self._load_playctrl()
        self._configure_functions()

    def _configure_functions(self) -> None:
        self._sdk.NET_DVR_SetSDKInitCfg.argtypes = [ctypes.c_int, c_void_p]
        self._sdk.NET_DVR_SetSDKInitCfg.restype = BOOL
        self._sdk.NET_DVR_Init.argtypes = []
        self._sdk.NET_DVR_Init.restype = BOOL
        self._sdk.NET_DVR_Cleanup.argtypes = []
        self._sdk.NET_DVR_Cleanup.restype = BOOL
        self._sdk.NET_DVR_GetLastError.argtypes = []
        self._sdk.NET_DVR_GetLastError.restype = DWORD
        self._sdk.NET_DVR_Login_V40.argtypes = [
            POINTER(NET_DVR_USER_LOGIN_INFO),
            POINTER(NET_DVR_DEVICEINFO_V40),
        ]
        self._sdk.NET_DVR_Login_V40.restype = LONG
        self._sdk.NET_DVR_GetDVRWorkState_V30.argtypes = [LONG, POINTER(NET_DVR_WORKSTATE_V30)]
        self._sdk.NET_DVR_GetDVRWorkState_V30.restype = BOOL
        self._sdk.NET_DVR_Logout.argtypes = [LONG]
        self._sdk.NET_DVR_Logout.restype = BOOL
        self._sdk.NET_DVR_SetupAlarmChan_V41.argtypes = [LONG, POINTER(NET_DVR_SETUPALARM_PARAM)]
        self._sdk.NET_DVR_SetupAlarmChan_V41.restype = LONG
        self._sdk.NET_DVR_CloseAlarmChan_V30.argtypes = [LONG]
        self._sdk.NET_DVR_CloseAlarmChan_V30.restype = BOOL
        self._sdk.NET_DVR_RealPlay_V40.argtypes = [LONG, POINTER(NET_DVR_PREVIEWINFO), REALDATA_CALLBACK, c_void_p]
        self._sdk.NET_DVR_RealPlay_V40.restype = LONG
        self._sdk.NET_DVR_StopRealPlay.argtypes = [LONG]
        self._sdk.NET_DVR_StopRealPlay.restype = BOOL
        self._sdk.NET_DVR_RealPlayRestart.argtypes = [LONG, HWND]
        self._sdk.NET_DVR_RealPlayRestart.restype = BOOL
        self._sdk.NET_DVR_GetRealPlayerIndex.argtypes = [LONG]
        self._sdk.NET_DVR_GetRealPlayerIndex.restype = LONG
        self._sdk.NET_DVR_SetDVRMessageCallBack_V50.argtypes = [ctypes.c_int, MSG_CALLBACK, c_void_p]
        self._sdk.NET_DVR_SetDVRMessageCallBack_V50.restype = BOOL
        self._sdk.NET_DVR_SetLogToFile.argtypes = [DWORD, c_char_p, BOOL]
        self._sdk.NET_DVR_SetLogToFile.restype = BOOL
        self._sdk.NET_DVR_SetConnectTime.argtypes = [DWORD, DWORD]
        self._sdk.NET_DVR_SetConnectTime.restype = BOOL
        self._sdk.NET_DVR_SetReconnect.argtypes = [DWORD, BOOL]
        self._sdk.NET_DVR_SetReconnect.restype = BOOL

    def get_last_error(self) -> int:
        return int(self._sdk.NET_DVR_GetLastError())

    def _load_playctrl(self) -> ctypes.CDLL | None:
        try:
            global_lib = ctypes.CDLL(None)
            if hasattr(global_lib, "PlayM4_RefreshPlay"):
                global_lib.PlayM4_RefreshPlay.argtypes = [LONG]
                global_lib.PlayM4_RefreshPlay.restype = BOOL
                if hasattr(global_lib, "PlayM4_SetVideoWindow"):
                    global_lib.PlayM4_SetVideoWindow.argtypes = [LONG, DWORD, HWND]
                    global_lib.PlayM4_SetVideoWindow.restype = BOOL
                if hasattr(global_lib, "PlayM4_WndResolutionChange"):
                    global_lib.PlayM4_WndResolutionChange.argtypes = [LONG]
                    global_lib.PlayM4_WndResolutionChange.restype = BOOL
                if hasattr(global_lib, "PlayM4_GetLastError"):
                    global_lib.PlayM4_GetLastError.argtypes = [LONG]
                    global_lib.PlayM4_GetLastError.restype = DWORD
                return global_lib
        except Exception:
            pass

        lib_path = self.layout.lib_dir / "libPlayCtrl.so"
        if not lib_path.exists():
            return None
        original_cwd = Path.cwd()
        try:
            os.chdir(self.layout.lib_dir)
            if RTLD_NOLOAD:
                try:
                    playctrl = ctypes.CDLL(str(lib_path), mode=RTLD_GLOBAL | RTLD_LAZY | RTLD_NOLOAD)
                except OSError:
                    playctrl = ctypes.CDLL(str(lib_path), mode=RTLD_GLOBAL | RTLD_LAZY)
            else:
                playctrl = ctypes.CDLL(str(lib_path), mode=RTLD_GLOBAL | RTLD_LAZY)
            playctrl.PlayM4_RefreshPlay.argtypes = [LONG]
            playctrl.PlayM4_RefreshPlay.restype = BOOL
            if hasattr(playctrl, "PlayM4_SetVideoWindow"):
                playctrl.PlayM4_SetVideoWindow.argtypes = [LONG, DWORD, HWND]
                playctrl.PlayM4_SetVideoWindow.restype = BOOL
            if hasattr(playctrl, "PlayM4_WndResolutionChange"):
                playctrl.PlayM4_WndResolutionChange.argtypes = [LONG]
                playctrl.PlayM4_WndResolutionChange.restype = BOOL
            if hasattr(playctrl, "PlayM4_GetLastError"):
                playctrl.PlayM4_GetLastError.argtypes = [LONG]
                playctrl.PlayM4_GetLastError.restype = DWORD
            return playctrl
        except Exception:
            logger.debug("PlayCtrl is not available for direct refresh", exc_info=True)
            return None
        finally:
            os.chdir(original_cwd)

    def _raise_last_error(self, function_name: str, detail: str = "") -> None:
        raise SDKCallError(function_name, self.get_last_error(), detail)

    def _set_init_cfg_path(self, enum_type: int, path: Path) -> None:
        buffer = ctypes.create_string_buffer(str(path).encode("utf-8"))
        self._path_buffers.append(buffer)
        ok = bool(self._sdk.NET_DVR_SetSDKInitCfg(enum_type, ctypes.cast(buffer, c_void_p)))
        if not ok:
            self._raise_last_error("NET_DVR_SetSDKInitCfg", str(path))

    def _set_sdk_path(self, layout: HikvisionRuntimeLayout) -> None:
        cfg = NET_DVR_LOCAL_SDK_PATH()
        encoded = str(layout.lib_dir).encode("utf-8")
        if len(encoded) >= NET_SDK_MAX_FILE_PATH:
            raise ValueError(f"Hikvision SDK path is too long: {layout.lib_dir}")
        cfg.sPath = encoded
        ok = bool(self._sdk.NET_DVR_SetSDKInitCfg(NET_SDK_INIT_CFG_SDK_PATH, byref(cfg)))
        if not ok:
            self._raise_last_error("NET_DVR_SetSDKInitCfg", "sdk path")
        if layout.crypto_library is not None:
            self._set_init_cfg_path(NET_SDK_INIT_CFG_LIBEAY_PATH, layout.crypto_library)
        if layout.ssl_library is not None:
            self._set_init_cfg_path(NET_SDK_INIT_CFG_SSLEAY_PATH, layout.ssl_library)

    def initialize(self) -> None:
        if self._initialized:
            return
        self._set_sdk_path(self.layout)
        self._sdk.NET_DVR_SetConnectTime(5000, 3)
        self._sdk.NET_DVR_SetReconnect(10000, 1)
        if not bool(self._sdk.NET_DVR_Init()):
            self._raise_last_error("NET_DVR_Init")
        self._initialized = True

    def cleanup(self) -> None:
        if not self._initialized:
            return
        self._sdk.NET_DVR_Cleanup()
        self._initialized = False

    def set_log_to_file(self, log_dir: str | Path, level: int = 3) -> None:
        path = Path(log_dir)
        path.mkdir(parents=True, exist_ok=True)
        if not bool(self._sdk.NET_DVR_SetLogToFile(level, str(path).encode("utf-8"), 1)):
            self._raise_last_error("NET_DVR_SetLogToFile", str(path))

    def login(self, params: ConnectionParams) -> tuple[int, NET_DVR_DEVICEINFO_V40]:
        login_info = NET_DVR_USER_LOGIN_INFO()
        device_info = NET_DVR_DEVICEINFO_V40()
        login_info.sDeviceAddress = params.host.encode("utf-8")
        login_info.wPort = params.port
        login_info.sUserName = params.username.encode("utf-8")
        login_info.sPassword = params.password.encode("utf-8")
        login_info.bUseAsynLogin = 0
        login_info.byLoginMode = 0
        user_id = int(self._sdk.NET_DVR_Login_V40(byref(login_info), byref(device_info)))
        if user_id < 0:
            self._raise_last_error("NET_DVR_Login_V40", params.host)
        return user_id, device_info

    def get_work_state_v30(self, user_id: int) -> NET_DVR_WORKSTATE_V30:
        work_state = NET_DVR_WORKSTATE_V30()
        if not bool(self._sdk.NET_DVR_GetDVRWorkState_V30(user_id, byref(work_state))):
            self._raise_last_error("NET_DVR_GetDVRWorkState_V30", str(user_id))
        return work_state

    def logout(self, user_id: int) -> None:
        if user_id < 0:
            return
        if not bool(self._sdk.NET_DVR_Logout(user_id)):
            self._raise_last_error("NET_DVR_Logout", str(user_id))

    def register_message_callback(self, index: int, callback: MSG_CALLBACK) -> None:
        self._callbacks[index] = callback
        if not bool(self._sdk.NET_DVR_SetDVRMessageCallBack_V50(index, callback, None)):
            self._raise_last_error("NET_DVR_SetDVRMessageCallBack_V50", f"index={index}")

    def setup_alarm_channel(self, user_id: int, options: AlarmSetupOptions | None = None) -> int:
        setup = NET_DVR_SETUPALARM_PARAM()
        config = options or AlarmSetupOptions()
        setup.dwSize = ctypes.sizeof(NET_DVR_SETUPALARM_PARAM)
        setup.byLevel = config.level
        setup.byAlarmInfoType = config.alarm_info_type
        setup.byRetAlarmTypeV40 = int(config.return_alarm_type_v40)
        setup.byRetDevInfoVersion = int(config.return_device_info_v40)
        setup.byRetVQDAlarmType = int(config.return_vqd_alarm_type)
        setup.byFaceAlarmDetection = config.face_alarm_detection
        setup.bySupport = config.support_flags
        setup.byBrokenNetHttp = config.broken_net_http_flags
        setup.wTaskNo = config.task_number
        setup.byDeployType = config.deploy_type
        setup.bySubScription = config.subscription_flags
        setup.byAlarmTypeURL = config.alarm_type_url_flags
        setup.byCustomCtrl = config.custom_ctrl_flags

        handle = int(self._sdk.NET_DVR_SetupAlarmChan_V41(user_id, byref(setup)))
        if handle < 0:
            self._raise_last_error("NET_DVR_SetupAlarmChan_V41", f"user_id={user_id}")
        return handle

    def close_alarm_channel(self, alarm_handle: int) -> None:
        if alarm_handle < 0:
            return
        if not bool(self._sdk.NET_DVR_CloseAlarmChan_V30(alarm_handle)):
            self._raise_last_error("NET_DVR_CloseAlarmChan_V30", str(alarm_handle))

    def start_realplay_v40(
        self,
        user_id: int,
        *,
        channel: int,
        hwnd: int,
        stream_type: int = 0,
        link_mode: int = 0,
        blocked: bool = True,
        display_buffer_count: int = 1,
    ) -> int:
        preview = NET_DVR_PREVIEWINFO()
        preview.lChannel = channel
        preview.dwStreamType = stream_type
        preview.dwLinkMode = link_mode
        preview.hPlayWnd = int(hwnd)
        preview.bBlocked = int(blocked)
        preview.bPassbackRecord = 0
        preview.byPreviewMode = 0
        preview.byProtoType = 0
        preview.byVideoCodingType = 0
        preview.dwDisplayBufNum = display_buffer_count
        preview.byNPQMode = 0
        preview.byRecvMetaData = 0
        preview.byDataType = 0

        def _noop_callback(_real_handle, _data_type, _buffer, _buf_size, _user) -> None:
            return None

        callback = REALDATA_CALLBACK(_noop_callback)
        self._realplay_callbacks.append(callback)
        handle = int(self._sdk.NET_DVR_RealPlay_V40(user_id, byref(preview), callback, None))
        if handle < 0:
            self._raise_last_error("NET_DVR_RealPlay_V40", f"user_id={user_id}, channel={channel}")
        return handle

    def stop_realplay(self, real_handle: int) -> None:
        if real_handle < 0:
            return
        if not bool(self._sdk.NET_DVR_StopRealPlay(real_handle)):
            self._raise_last_error("NET_DVR_StopRealPlay", str(real_handle))

    def restart_realplay(self, real_handle: int, hwnd: int) -> None:
        if real_handle < 0:
            raise RuntimeError("Preview is not started")
        if not bool(self._sdk.NET_DVR_RealPlayRestart(real_handle, int(hwnd))):
            self._raise_last_error("NET_DVR_RealPlayRestart", f"real_handle={real_handle}")

    def get_real_player_index(self, real_handle: int) -> int:
        if real_handle < 0:
            raise RuntimeError("Preview is not started")
        return int(self._sdk.NET_DVR_GetRealPlayerIndex(real_handle))

    def refresh_player_port(self, real_handle: int, *, hwnd: int | None = None) -> None:
        if self._playctrl is None:
            raise RuntimeError("PlayCtrl is not available")
        port = self.get_real_player_index(real_handle)
        if port < 0:
            raise RuntimeError(f"No active player port for real_handle={real_handle}")
        if hwnd is not None and hasattr(self._playctrl, "PlayM4_SetVideoWindow"):
            if not bool(self._playctrl.PlayM4_SetVideoWindow(port, 0, int(hwnd))):
                error_code = None
                try:
                    error_code = int(self._playctrl.PlayM4_GetLastError(port))
                except Exception:
                    error_code = None
                detail = f"port={port}, hwnd={int(hwnd)}"
                if error_code is not None:
                    detail = f"{detail}, error={error_code}"
                raise RuntimeError(f"PlayM4_SetVideoWindow failed: {detail}")
        if hasattr(self._playctrl, "PlayM4_WndResolutionChange"):
            if not bool(self._playctrl.PlayM4_WndResolutionChange(port)):
                error_code = None
                try:
                    error_code = int(self._playctrl.PlayM4_GetLastError(port))
                except Exception:
                    error_code = None
                detail = f"port={port}"
                if error_code is not None:
                    detail = f"{detail}, error={error_code}"
                raise RuntimeError(f"PlayM4_WndResolutionChange failed: {detail}")
        if not bool(self._playctrl.PlayM4_RefreshPlay(port)):
            error_code = None
            try:
                error_code = int(self._playctrl.PlayM4_GetLastError(port))
            except Exception:
                error_code = None
            detail = f"port={port}"
            if error_code is not None:
                detail = f"{detail}, error={error_code}"
            raise RuntimeError(f"PlayM4_RefreshPlay failed: {detail}")


class HikvisionAlarmClient:
    def __init__(
        self,
        runtime_root: str | Path | None = None,
        *,
        callback_index: int = 0,
        log_dir: str | Path | None = None,
    ) -> None:
        self._sdk = HCNetSDK(runtime_root)
        self._callback_index = callback_index
        self._log_dir = Path(log_dir) if log_dir is not None else None
        self._lock = threading.RLock()
        self._event_queue: queue.Queue[AlarmEvent] = queue.Queue()
        self._event_handler: Callable[[AlarmEvent], None] | None = None
        self._callback = MSG_CALLBACK(self._handle_alarm)
        self._user_id = -1
        self._alarm_handle = -1

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def alarm_handle(self) -> int:
        return self._alarm_handle

    def connect(self, params: ConnectionParams) -> int:
        with self._lock:
            self._sdk.initialize()
            if self._log_dir is not None:
                self._sdk.set_log_to_file(self._log_dir)
            self._user_id, _ = self._sdk.login(params)
            return self._user_id

    def arm(
        self,
        options: AlarmSetupOptions | None = None,
        *,
        event_handler: Callable[[AlarmEvent], None] | None = None,
    ) -> int:
        with self._lock:
            if self._user_id < 0:
                raise RuntimeError("Device is not connected")
            self._event_handler = event_handler
            self._sdk.register_message_callback(self._callback_index, self._callback)
            self._alarm_handle = self._sdk.setup_alarm_channel(self._user_id, options)
            return self._alarm_handle

    def next_event(self, timeout: float | None = None) -> AlarmEvent:
        return self._event_queue.get(timeout=timeout)

    def get_work_state(self) -> int:
        with self._lock:
            if self._user_id < 0:
                raise RuntimeError("Device is not connected")
            work_state = self._sdk.get_work_state_v30(self._user_id)
            return int(work_state.dwDeviceStatic)

    def disarm(self) -> None:
        with self._lock:
            if self._alarm_handle >= 0:
                self._sdk.close_alarm_channel(self._alarm_handle)
                self._alarm_handle = -1

    def close(self) -> None:
        with self._lock:
            try:
                self.disarm()
            finally:
                if self._user_id >= 0:
                    try:
                        self._sdk.logout(self._user_id)
                    finally:
                        self._user_id = -1
                self._sdk.cleanup()

    def _handle_alarm(
        self,
        command: int,
        p_alarmer: POINTER(NET_DVR_ALARMER),
        p_alarm_info: c_void_p,
        buf_len: int,
        _user: c_void_p,
    ) -> None:
        try:
            alarmer = p_alarmer.contents if p_alarmer else None
            logger.debug(
                "_handle_alarm raw callback: command=%s (%#x), buf_len=%d, v40_struct_size=%d, pointer=%s",
                COMMAND_NAMES.get(int(command), "UNKNOWN"),
                int(command),
                int(buf_len),
                ctypes.sizeof(NET_DVR_ALARMINFO_V40),
                "set" if p_alarm_info else "null",
            )
            event = parse_alarm_event_from_native(int(command), alarmer, p_alarm_info, buf_len)
            if self._event_handler is not None:
                self._event_handler(event)
            self._event_queue.put(event)
        except Exception:
            logger.exception("Failed to process Hikvision alarm callback")

    def __enter__(self) -> "HikvisionAlarmClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


class HikvisionPreviewClient:
    def __init__(
        self,
        runtime_root: str | Path | None = None,
        *,
        log_dir: str | Path | None = None,
    ) -> None:
        self._sdk = HCNetSDK(runtime_root)
        self._log_dir = Path(log_dir) if log_dir is not None else None
        self._lock = threading.RLock()
        self._user_id = -1
        self._real_handle = -1

    def connect(self, params: ConnectionParams) -> int:
        with self._lock:
            self._sdk.initialize()
            if self._log_dir is not None:
                self._sdk.set_log_to_file(self._log_dir)
            self._user_id, _ = self._sdk.login(params)
            return self._user_id

    def start_preview(
        self,
        *,
        channel: int,
        hwnd: int,
        stream_type: int = 0,
        link_mode: int = 0,
        blocked: bool = True,
    ) -> int:
        with self._lock:
            if self._user_id < 0:
                raise RuntimeError("Device is not connected")
            self._real_handle = self._sdk.start_realplay_v40(
                self._user_id,
                channel=channel,
                hwnd=hwnd,
                stream_type=stream_type,
                link_mode=link_mode,
                blocked=blocked,
            )
            return self._real_handle

    def stop_preview(self) -> None:
        with self._lock:
            if self._real_handle >= 0:
                self._sdk.stop_realplay(self._real_handle)
                self._real_handle = -1

    def refresh_preview(self, *, hwnd: int) -> None:
        with self._lock:
            if self._real_handle < 0:
                raise RuntimeError("Preview is not started")
            self._sdk.restart_realplay(self._real_handle, hwnd)
            self._sdk.refresh_player_port(self._real_handle, hwnd=hwnd)

    def close(self) -> None:
        with self._lock:
            try:
                self.stop_preview()
            finally:
                if self._user_id >= 0:
                    try:
                        self._sdk.logout(self._user_id)
                    finally:
                        self._user_id = -1
                self._sdk.cleanup()

    def __enter__(self) -> "HikvisionPreviewClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
