# Hikvision binding audit

## Цель

Этот документ фиксирует, какие части Python-биндинга для Hikvision SDK были
реализованы самостоятельно в этом проекте, а какие части использовались из
готового внешнего биндинга.

Документ полезен как карта переноса в другой проект: можно отдельно взять
готовую внешнюю зависимость `hikvision_sdk` и поверх неё перенести только наши
локальные надстройки, которые закрывали пробелы по playback/PlayCtrl.

## Базовая схема

В проекте используется двухслойная модель:

1. Готовый внешний биндинг `hikvision_sdk`
2. Локальные ctypes-обёртки и сервисный слой поверх него

Именно внешний пакет даёт основную загрузку `libhcnetsdk.so`, логин, доступ к
`Device`, базовые типы из `hikvision_sdk.types` и стандартные операции поиска и
управления устройством.

Локальный код закрывает те места, где:

- нужен прямой вызов функций SDK, которых нет в удобном high-level API;
- нужен отдельный доступ к `libPlayCtrl.so`;
- нужна Linux-специфичная интеграция `hWnd -> PlayCtrl -> экран`;
- нужно вручную описать структуры/константы для playback.

## Что использовано из готового биндинга

Источник: внешний пакет `hikvision_sdk`, описанный в [README внешнего биндинга](./README.md).

Используемые готовые сущности:

- `hikvision_sdk.HCNetSDK()` как основной загрузчик HCNetSDK и точка входа
- `sdk.init()`, `sdk.cleanup()`, `sdk.get_last_error()`
- `sdk.login(...)` и объект `device`
- `device.find_files(...)`
- `device.logout()`
- типы из `hikvision_sdk.types`:
  - `BYTE`
  - `DWORD`
  - `HWND`
  - `NET_DVR_STREAM_INFO`
  - `REALDATACALLBACK`

Практический вывод:

- логин/инициализация HCNetSDK не реализованы в этом репозитории с нуля;
- низкоуровневая загрузка `libhcnetsdk.so` и часть типовой типизации уже были
  даны готовой библиотекой;
- поиск архивных файлов в production-коде опирается на `device.find_files(...)`,
  а не на полностью самостоятельную реализацию `NET_DVR_FindFile_V30/V50`.

## Что реализовано самостоятельно

### 1. Локальные структуры и константы playback

Файл: `hikvision_player/sdk/playctr.py`

Реализовано вручную:

- набор playback-констант:
  - `NET_DVR_PLAYSTART`
  - `NET_DVR_PLAYSTOP`
  - `NET_DVR_PLAYPAUSE`
  - `NET_DVR_PLAYRESTART`
  - `NET_DVR_PLAYFAST`
  - `NET_DVR_PLAYSLOW`
  - `NET_DVR_PLAYNORMAL`
  - `NET_DVR_PLAYFRAME`
  - `NET_DVR_PLAYGETTIME`
  - `NET_DVR_CHANGEWNDRESOLUTION`
- константы типов потока:
  - `NET_DVR_SYSHEAD`
  - `NET_DVR_STREAMDATA`
- структура `NET_DVR_TIME`
- вспомогательная структура `PlaybackControlCmdData`
- dataclass `PlaybackContext`

Это локальная обвязка, которой во внешнем пакете недостаточно для текущего UI и
режима архивного воспроизведения.

### 2. Ручной биндинг `NET_DVR_GetMonthRecord`

Файл: `hikvision_player/sdk/device.py`

Реализовано вручную:

- `NET_DVR_GETMONTHRECORD`
- `NET_DVR_MONTHRECORD`
- `argtypes/restype` для `NET_DVR_GetMonthRecord`
- разбор битовой маски `dwRecordDate`

Назначение:

- быстрый запрос дней с архивом за месяц без полного перебора суток.

Это не было взято из готового high-level API, а описано локально через ctypes.

### 3. Ручной биндинг `NET_DVR_PlayBackByTime_V40`

Файл: `hikvision_player/sdk/device.py`

Реализовано вручную:

- локальная ctypes-структура `NET_DVR_VOD_PARA`
- `argtypes/restype` для `NET_DVR_PlayBackByTime_V40`
- ручное заполнение:
  - `struIDInfo.dwChannel`
  - `struBeginTime`
  - `struEndTime`
  - `hWnd`
  - `byStreamType`
  - `byOptimalStreamType`
  - `byUseAsyn`

Есть две локальные ветки использования:

- `playback_by_time(...)`
  - callback-режим
  - после старта регистрируется `NET_DVR_SetPlayDataCallBack_V40`
- `playback_by_time_hwnd(...)`
  - режим `Device -> SDK -> PlayCtrl -> screen`
  - поток уходит напрямую в `PlayCtrl`
  - callback не используется

Это одна из ключевых самостоятельных доработок проекта.

### 4. Ручной биндинг `NET_DVR_SetPlayDataCallBack_V40`

Файл: `hikvision_player/sdk/device.py`

Реализовано вручную:

- создание Python-wrapper callback через `REALDATACALLBACK`
- хранение callback в `self._device._callbacks`, чтобы избежать сборки мусора
- передача байтового потока в Python-обработчик

Это самостоятельная glue-логика между готовыми ctypes-типами и логикой
приложения.

### 5. Самостоятельный биндинг `libPlayCtrl.so`

Файлы:

- `hikvision_player/sdk/playctrl_native.py`
- `playm4.py`

Эти части не приходят из `hikvision_sdk`; они созданы в проекте отдельно для
прямой работы с `libPlayCtrl.so`.

#### `hikvision_player/sdk/playctrl_native.py`

Минимальный production-wrapper под hWnd-режим. Реализованы:

- загрузка `libPlayCtrl.so`
- попытка подцепиться к уже загруженной библиотеке через `ctypes.CDLL(None)`
- fallback через `RTLD_NOLOAD`
- структура `RECT`
- структура `PLAYM4_SYSTEM_TIME`
- dataclass `PictureSize`
- биндинги:
  - `PlayM4_GetPictureSize`
  - `PlayM4_SetDisplayRegionOnWnd`
  - `PlayM4_SetDisplayRegion`
  - `PlayM4_RefreshPlay`
  - `PlayM4_GetSystemTime`
  - `PlayM4_GetLastError`
- сервисные методы:
  - `get_picture_size(...)`
  - `find_active_port(...)`
  - `set_display_region(...)`
  - `refresh_play(...)`
  - `get_last_error(...)`
  - `get_system_time(...)`

Назначение:

- цифровой zoom;
- поиск активного порта, который занял SDK;
- принудительная перерисовка после resize;
- диагностика ошибок PlayCtrl.

#### `playm4.py`

Расширенный экспериментальный wrapper `PlayM4` для callback-режима и тестов.

Реализованы вручную:

- структура `RECT`
- структура `FRAME_INFO`
- структура `PLAYM4_SYSTEM_TIME`
- класс `PlayM4Error`
- класс `PlayM4`
- биндинги:
  - `PlayM4_GetPort`
  - `PlayM4_FreePort`
  - `PlayM4_SetStreamOpenMode`
  - `PlayM4_OpenStream`
  - `PlayM4_CloseStream`
  - `PlayM4_InputData`
  - `PlayM4_Play`
  - `PlayM4_Stop`
  - `PlayM4_Pause`
  - `PlayM4_Fast`
  - `PlayM4_Slow`
  - `PlayM4_SpeedNormal`
  - `PlayM4_SetPlayMode`
  - `PlayM4_ThrowBFrameNum`
  - `PlayM4_RefreshPlay`
  - `PlayM4_SetDisplayMode`
  - `PlayM4_SetDisplayRegionOnWnd`
  - `PlayM4_SetDisplayRegion`
  - `PlayM4_GetPictureSize`
  - `PlayM4_GetFileTime`
  - `PlayM4_GetPlayedTime`
  - `PlayM4_GetPlayedFrames`
  - `PlayM4_GetFileTotalFrames`
  - `PlayM4_GetPlayedTimeEx`
  - `PlayM4_GetSystemTime`
  - `PlayM4_SetVideoWindow`
  - `PlayM4_SetDecCallBack`
  - `PlayM4_SetDecCallBackEx`
  - и ряд опциональных функций, если символ есть в библиотеке

Назначение:

- исследовательские тесты;
- callback-mode playback;
- отладка декодера и трюков со скоростью/буферами.

Это самостоятельная библиотека-обёртка проекта.

## Что не реализовано как самостоятельный полный биндинг

В этом репозитории нет собственного полного аналога `hikvision_sdk`.

То есть здесь не реализованы с нуля:

- полный login API HCNetSDK;
- полное описание всех `NET_DVR_*` структур;
- обобщённый Python API уровня `Device`;
- полноценный пакет типов наподобие `hikvision_sdk.types`;
- полная обёртка всех функций `libhcnetsdk.so`.

Проект сознательно использует готовый внешний пакет как основу и добавляет только
то, чего в нём не хватило для playback и PlayCtrl.

## Что переносить в другой проект

Если в новом проекте уже будет использоваться `hikvision_sdk`, имеет смысл
переносить только локальные дополняющие файлы:

- `hikvision_player/sdk/playctr.py`
- `hikvision_player/sdk/playctrl_native.py`
- `playm4.py`
- фрагменты из `hikvision_player/sdk/device.py`:
  - `NET_DVR_GetMonthRecord`
  - `NET_DVR_VOD_PARA`
  - `playback_by_time(...)`
  - `playback_by_time_hwnd(...)`

Если в новом проекте не будет `hikvision_sdk`, тогда надо отдельно решить
базовый слой:

- либо снова использовать внешний пакет `hikvision_sdk`;
- либо написать собственный полный ctypes-биндинг HCNetSDK с нуля.

## Источники истины в репозитории

- внешний пакет описан в `doc/README.md`
- локальный playback/hWnd-подход описан в `doc/docs_hikvision_playback.md`
- production-обёртки лежат в:
  - `hikvision_player/sdk/device.py`
  - `hikvision_player/sdk/playctr.py`
  - `hikvision_player/sdk/playctrl_native.py`
- расширенная экспериментальная PlayM4-обвязка лежит в `playm4.py`
