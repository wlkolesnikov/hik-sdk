from __future__ import annotations

import ctypes
import unittest
from datetime import datetime

from hik_alarm_monitor.bindings import (
    NET_DVR_ALARMER,
    NET_DVR_ALARMINFO_V30,
    NET_DVR_ALARMINFO_V40,
    NET_DVR_ALARM_FIXED_UNION,
    NET_DVR_IO_ALARM,
    NET_VCA_DEV_INFO,
    NET_VCA_RECT,
    NET_VCA_RULE_ALARM,
    NET_VCA_RULE_INFO,
    NET_VCA_TARGET_INFO,
    NET_DVR_TIME_EX,
    parse_alarm_event,
    parse_alarm_event_from_native,
)
from hik_alarm_monitor.const import COMM_ALARM_RULE, COMM_ALARM_V30, COMM_ALARM_V40


class AlarmParserTests(unittest.TestCase):
    @staticmethod
    def _write_bytes(target: ctypes.Array, data: bytes) -> None:
        for index, value in enumerate(data):
            target[index] = value

    def _build_alarmer(self) -> NET_DVR_ALARMER:
        alarmer = NET_DVR_ALARMER()
        alarmer.byUserIDValid = 1
        alarmer.bySerialValid = 1
        alarmer.byDeviceNameValid = 1
        alarmer.byDeviceIPValid = 1
        alarmer.bySocketIPValid = 1
        alarmer.byMacAddrValid = 1
        alarmer.lUserID = 42
        self._write_bytes(alarmer.sSerialNumber, b"SERIAL-001")
        alarmer.sDeviceName = b"Camera Node"
        alarmer.sDeviceIP = b"192.168.1.64"
        alarmer.sSocketIP = b"192.168.1.10"
        alarmer.wSocketPort = 7200
        for index, value in enumerate((0x10, 0x20, 0x30, 0x40, 0x50, 0x60)):
            alarmer.byMacAddr[index] = value
        return alarmer

    def test_parse_alarm_v30(self) -> None:
        alarm = NET_DVR_ALARMINFO_V30()
        alarm.dwAlarmType = 3
        alarm.dwAlarmInputNumber = 7
        alarm.byAlarmOutputNumber[1] = 1
        alarm.byAlarmRelateChannel[0] = 1
        alarm.byChannel[2] = 1
        alarm.byDiskNumber[32] = 1
        payload = bytes(ctypes.string_at(ctypes.byref(alarm), ctypes.sizeof(alarm)))

        event = parse_alarm_event(COMM_ALARM_V30, self._build_alarmer(), payload)

        self.assertEqual(event.command_name, "COMM_ALARM_V30")
        self.assertEqual(event.alarm_type, 3)
        self.assertEqual(event.alarm_type_name, "motion_detection")
        self.assertEqual(event.details["alarm_input_number"], 7)
        self.assertEqual(event.details["triggered_alarm_outputs"], [2])
        self.assertEqual(event.details["record_channels"], [1])
        self.assertEqual(event.details["active_channels"], [3])
        self.assertEqual(event.details["active_disks"], [33])
        self.assertEqual(event.source.device_ip, "192.168.1.64")

    def test_parse_alarm_v40(self) -> None:
        payload = bytearray(12 + 128)
        payload[0:4] = (0).to_bytes(4, "little")
        time_value = NET_DVR_TIME_EX(2026, 4, 5, 15, 30, 11, 0)
        payload[4:12] = bytes(ctypes.string_at(ctypes.byref(time_value), ctypes.sizeof(time_value)))
        payload[12:16] = (5).to_bytes(4, "little")
        payload[16:20] = (2).to_bytes(4, "little")
        payload[20:24] = (4).to_bytes(4, "little")

        event = parse_alarm_event(COMM_ALARM_V40, self._build_alarmer(), bytes(payload))

        self.assertEqual(event.command_name, "COMM_ALARM_V40")
        self.assertEqual(event.alarm_type, 0)
        self.assertEqual(event.alarm_type_name, "sensor_alarm")
        self.assertEqual(event.details["alarm_input_number"], 5)
        self.assertEqual(event.details["triggered_alarm_output_count"], 2)
        self.assertEqual(event.details["triggered_record_channel_count"], 4)
        self.assertEqual(event.event_time.year, 2026)
        self.assertEqual(event.event_time.minute, 30)

    def test_parse_alarm_v40_from_native_io_alarm(self) -> None:
        alarm_data = (ctypes.c_uint32 * 3)(5, 7, 9)

        alarm = NET_DVR_ALARMINFO_V40()
        alarm.struAlarmFixedHeader.dwAlarmType = 0
        alarm.struAlarmFixedHeader.struAlarmTime = NET_DVR_TIME_EX(2026, 4, 5, 16, 45, 9, 0)
        alarm.struAlarmFixedHeader.byTimeDiffFlag = 1
        alarm.struAlarmFixedHeader.cTimeDifferenceH = 3
        alarm.struAlarmFixedHeader.cTimeDifferenceM = 0
        alarm.struAlarmFixedHeader.uStruAlarm = NET_DVR_ALARM_FIXED_UNION()
        alarm.struAlarmFixedHeader.uStruAlarm.struIOAlarm = NET_DVR_IO_ALARM(2, 1, 2)
        alarm.pAlarmData = ctypes.cast(alarm_data, ctypes.c_void_p).value

        event = parse_alarm_event_from_native(
            COMM_ALARM_V40,
            self._build_alarmer(),
            ctypes.addressof(alarm),
            ctypes.sizeof(alarm),
        )

        self.assertEqual(event.command_name, "COMM_ALARM_V40")
        self.assertEqual(event.alarm_type, 0)
        self.assertEqual(event.alarm_type_name, "sensor_alarm")
        self.assertEqual(event.details["alarm_input_number"], 2)
        self.assertEqual(event.details["triggered_alarm_outputs"], [5])
        self.assertEqual(event.details["triggered_record_channels"], [7, 9])
        self.assertTrue(event.details["time_offset_valid"])
        self.assertEqual(event.event_time.hour, 16)

    def test_parse_alarm_rule_uses_hik_packed_time(self) -> None:
        alarm = NET_VCA_RULE_ALARM()
        alarm.dwSize = ctypes.sizeof(alarm)
        alarm.dwRelativeTime = 1762343795
        alarm.dwAbsTime = 1762356083
        alarm.struRuleInfo = NET_VCA_RULE_INFO()
        alarm.struRuleInfo.wEventTypeEx = 4
        self._write_bytes(alarm.struRuleInfo.byRuleName, b"Zone intrusion")
        alarm.struTargetInfo = NET_VCA_TARGET_INFO()
        alarm.struTargetInfo.dwID = 12
        alarm.struTargetInfo.struRect = NET_VCA_RECT(0.1, 0.2, 0.3, 0.4)
        alarm.struDevInfo = NET_VCA_DEV_INFO()
        alarm.struDevInfo.byChannel = 1
        alarm.byRelativeTimeFlag = 1

        event = parse_alarm_event_from_native(
            COMM_ALARM_RULE,
            self._build_alarmer(),
            ctypes.addressof(alarm),
            ctypes.sizeof(alarm),
        )

        self.assertEqual(event.command_name, "COMM_ALARM_RULE")
        self.assertEqual(event.alarm_type, 4)
        self.assertEqual(event.alarm_type_name, "intrusion")
        self.assertEqual(event.event_time, datetime(2026, 4, 5, 19, 45, 51))
        self.assertEqual(event.details["absolute_time_decoded"], datetime(2026, 4, 5, 22, 45, 51))


if __name__ == "__main__":
    unittest.main()
