SERIALNO_LEN = 48
NAME_LEN = 32
MACADDR_LEN = 6

NET_SDK_MAX_FILE_PATH = 256
NET_DVR_DEV_ADDRESS_MAX_LEN = 129
NET_DVR_LOGIN_USERNAME_MAX_LEN = 64
NET_DVR_LOGIN_PASSWD_MAX_LEN = 64
STREAM_ID_LEN = 32

MAX_IP_CHANNEL = 32
MAX_ANALOG_CHANNUM = 32
MAX_ANALOG_ALARMOUT = 32
MAX_ANALOG_ALARMIN = 32
MAX_IP_ALARMOUT = 64
MAX_IP_ALARMIN = 128
MAX_LINK = 6
MAX_AUDIO_V30 = 2
MAX_CHANNUM_V30 = MAX_ANALOG_CHANNUM + MAX_IP_CHANNEL
MAX_ALARMOUT_V30 = MAX_ANALOG_ALARMOUT + MAX_IP_ALARMOUT
MAX_ALARMIN_V30 = MAX_ANALOG_ALARMIN + MAX_IP_ALARMIN
MAX_DISKNUM_V30 = 33

NET_SDK_INIT_CFG_TYPE_CHECK_MODULE_COM = 0
NET_SDK_INIT_CFG_ABILITY = 1
NET_SDK_INIT_CFG_SDK_PATH = 2
NET_SDK_INIT_CFG_LIBEAY_PATH = 3
NET_SDK_INIT_CFG_SSLEAY_PATH = 4

COMM_ALARM = 0x1100
COMM_ALARM_RULE = 0x1102
COMM_ALARM_V30 = 0x4000
COMM_ALARM_V40 = 0x4007

COMMAND_NAMES = {
    COMM_ALARM: "COMM_ALARM",
    COMM_ALARM_RULE: "COMM_ALARM_RULE",
    COMM_ALARM_V30: "COMM_ALARM_V30",
    COMM_ALARM_V40: "COMM_ALARM_V40",
}

VCA_EVENT_NAMES = {
    1: "traverse_plane",
    2: "enter_area",
    3: "exit_area",
    4: "intrusion",
    5: "loitering",
    6: "left_take",
    7: "parking",
    8: "running",
    9: "high_density",
    10: "violent_motion",
    11: "reach_height",
    12: "get_up",
    13: "left_object",
    14: "take_object",
    15: "leave_position",
    16: "trail",
    18: "stand_up",
    20: "fall_down",
    21: "audio_abnormal",
    22: "adv_reach_height",
    23: "toilet_tarry",
    24: "yard_tarry",
}

ALARM_TYPE_NAMES = {
    0: "sensor_alarm",
    1: "disk_full",
    2: "video_lost",
    3: "motion_detection",
    4: "disk_unformatted",
    5: "disk_error",
    6: "tampering_detection",
    7: "video_standard_mismatch",
    8: "illegal_operation",
    9: "video_exception",
    10: "record_exception",
    11: "scene_change",
    12: "array_exception",
    13: "resolution_mismatch",
    14: "decode_resource_failure",
    15: "vca_detect",
    16: "poe_power_supply_abnormal",
    17: "flash_abnormal",
    18: "disk_full_load_abnormal",
    19: "audio_input_lost",
    20: "record_on",
    21: "record_off",
    22: "vehicle_detection_exception",
    23: "pulse_alarm",
    24: "face_library_disk_alarm",
    25: "face_library_change",
    26: "face_picture_change",
    28: "camera_angle_abnormal",
    29: "battery_low",
    30: "sd_card_missing",
    31: "voltage_instable",
    32: "pt_locking",
    33: "log_exception",
    34: "abnormal_reboot",
}
