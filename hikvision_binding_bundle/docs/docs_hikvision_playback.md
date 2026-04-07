# Hikvision SDK — Управление воспроизведением архива на Linux

Документация по отработанным методам управления скоростью, цифровым зумом
и пересчётом геометрии видеопотока в режиме `hWnd` (PlayBackByTime_V40).

---

## Режим воспроизведения

Всё описанное ниже относится к **hWnd-режиму**:
- `NET_DVR_PlayBackByTime_V40` вызывается с `vod.hWnd = <XID виджета>`
- SDK самостоятельно инициализирует PlayCtrl, занимает **port 0** (если до вызова
  никто не вызывал `PlayM4_GetPort`)
- `SetPlayDataCallBack_V40` не регистрируется — SDK сам маршрутизирует поток в PlayCtrl

Протокол подключения: **бинарный SDK, порт 8000** (`NET_DVR_Login_V40`).
При логине через ISAPI (порт 80/443) набор доступных команд управления воспроизведением
уже достаточен (включает PLAYFAST/PLAYSLOW/PLAYNORMAL), но не проверялся.

---

## 1. Управление скоростью

### Используемые команды

| Константа | Номер | Действие |
|---|---|---|
| `NET_DVR_PLAYFAST`   | 5 | Ускорить на один шаг (~×2 за вызов) |
| `NET_DVR_PLAYSLOW`   | 6 | Замедлить на один шаг (~÷2 за вызов) |
| `NET_DVR_PLAYNORMAL` | 7 | Вернуть нормальную скорость (1×) |

### Вызов

```python
NET_DVR_PLAYFAST   = 5
NET_DVR_PLAYSLOW   = 6
NET_DVR_PLAYNORMAL = 7

# Через NET_DVR_PlayBackControl (старая версия, проще):
lib.NET_DVR_PlayBackControl(
    ctypes.c_long(playback_handle),
    ctypes.c_ulong(NET_DVR_PLAYFAST),
    ctypes.c_ulong(0),
    None,
)

# Через NET_DVR_PlayBackControl_V40:
sdk.NET_DVR_PlayBackControl_V40(
    playback_handle,
    NET_DVR_PLAYFAST,
    None, 0,   # lpInBuffer, dwInBufferSize
    None,      # lpOutBuffer
    None,      # lpBytesReturned
)
```

### Поведение

- Каждый вызов `PLAYFAST` увеличивает скорость на один уровень: 1× → 2× → 4× → 8×
- Каждый вызов `PLAYSLOW` уменьшает: 1× → 0.5× → 0.25×
- `PLAYNORMAL` сбрасывает в 1× из любого состояния
- Устройство реально меняет скорость отдачи потока — `buf_remain` растёт при
  ускорении, подтверждая что DVR/NVR слал данные быстрее
- Команды **работают только в hWnd-режиме**. В callback-режиме
  (`hWnd=0` + `SetPlayDataCallBack_V40`) устройство принимает команды с `ok=True`,
  но скорость не меняется — PlayCtrl без окна не управляет таймингом рендеринга

### Что не работает

- `NET_DVR_SETSPEED` (команда 24) — принимает скорость в **кбит/с** (мин. 256),
  не является множителем скорости. Не подходит для управления скоростью воспроизведения.
- `PlayM4_Fast` / `PlayM4_Slow` / `PlayM4_SetPlayMode` в callback-режиме
  (`hWnd=0`) возвращают `ret=0` (ошибка) и не имеют эффекта.

---

## 2. Цифровой зум

### Принцип

SDK в hWnd-режиме занимает PlayCtrl port 0. `PlayM4_SetDisplayRegion` принимает
номер порта и RECT в пикселях исходного кадра — отображает только указанную область
в `hDestWnd`, реализуя цифровой зум без дополнительного рендерера.

### Определение порта

SDK не предоставляет API для получения внутреннего порта PlayCtrl из handle воспроизведения.
Порт определяется эмпирически через `PlayM4_GetPictureSize`:

```python
# Проверяем port=0, затем перебираем 0..4
for port in range(5):
    fw = ctypes.c_int(0)
    fh = ctypes.c_int(0)
    ret = lib.PlayM4_GetPictureSize(ctypes.c_int(port),
                                    ctypes.byref(fw), ctypes.byref(fh))
    if ret == 1 and fw.value > 0:
        active_port = port  # нашли
        break
```

На практике SDK всегда занимает **port 0** при условии что до вызова
`PlayBackByTime_V40` никто не вызывал `PlayM4_GetPort`.

### Вызов PlayM4_SetDisplayRegion

```c
// Сигнатура (из WindowsPlayM4.h):
BOOL PlayM4_SetDisplayRegion(
    LONG  nPort,       // порт PlayCtrl (0)
    DWORD nRegionNum,  // номер региона (0 = основной)
    RECT *pSrcRect,    // область исходного кадра в пикселях; NULL = сброс зума
    HWND  hDestWnd,    // XID окна назначения (winId() виджета)
    BOOL  bEnable      // 1 = включить зум, 0 = сбросить
);
```

```python
class RECT(ctypes.Structure):
    _fields_ = [("left",   ctypes.c_long), ("top",    ctypes.c_long),
                ("right",  ctypes.c_long), ("bottom", ctypes.c_long)]

# Например, zoom 2× в центр кадра 1920×1080:
rect = RECT(480, 270, 1440, 810)

lib.PlayM4_SetDisplayRegion.argtypes = [
    ctypes.c_int, ctypes.c_uint,
    ctypes.POINTER(RECT), ctypes.c_void_p, ctypes.c_int,
]
lib.PlayM4_SetDisplayRegion.restype = ctypes.c_int

ret = lib.PlayM4_SetDisplayRegion(
    ctypes.c_int(port),
    ctypes.c_uint(0),
    ctypes.byref(rect),       # None + bEnable=0 для сброса
    ctypes.c_void_p(hwnd),
    ctypes.c_int(1),          # 0 для сброса
)
```

### Пересчёт RECT при zoom/pan

Zoom-состояние хранится в долях исходного кадра (`_zoom_x`, `_zoom_y`,
`_zoom_w`, `_zoom_h`), перевод в пиксели:

```python
left   = int(zoom_x * frame_w)
top    = int(zoom_y * frame_h)
right  = int((zoom_x + zoom_w) * frame_w)
bottom = int((zoom_y + zoom_h) * frame_h)
```

Zoom в точку под курсором (rel_x, rel_y — координаты в долях виджета):

```python
factor = 1.25  # приблизить
new_w = zoom_w / factor
new_h = zoom_h / factor
# Центрировать на точке курсора
cx = zoom_x + rel_x * zoom_w
cy = zoom_y + rel_y * zoom_h
zoom_x = max(0.0, min(cx - rel_x * new_w, 1.0 - new_w))
zoom_y = max(0.0, min(cy - rel_y * new_h, 1.0 - new_h))
zoom_w, zoom_h = new_w, new_h
```

---

## 3. Пересчёт геометрии при resize

### Проблема

На Linux PlayCtrl не отслеживает изменения размера X11-окна автоматически
(в отличие от Windows). При изменении размера виджета видео остаётся
в старых размерах или не перерисовывается.

### Решение

Два вызова после каждого `resizeEvent`:

#### Шаг 1 — Уведомить SDK

```python
NET_DVR_CHANGEWNDRESOLUTION = 36  # команда NET_DVR_PlayBackControl_V40

# Говорит PlayCtrl перечитать геометрию hWnd
sdk.NET_DVR_PlayBackControl_V40(
    playback_handle,
    NET_DVR_CHANGEWNDRESOLUTION,
    None, 0, None, None,
)
```

#### Шаг 2 — Принудительно перерисовать

```python
lib.PlayM4_RefreshPlay.argtypes = [ctypes.c_int]
lib.PlayM4_RefreshPlay.restype  = ctypes.c_int
lib.PlayM4_RefreshPlay(ctypes.c_int(port))
```

#### Шаг 3 — Переприменить зум (если активен)

После resize RECT в пикселях кадра не изменился, но `hDestWnd` поменял размер.
`PlayM4_SetDisplayRegion` нужно вызвать повторно с теми же параметрами.

### Задержка

Вызовы нужно делать через `QTimer.singleShot(10, ...)` чтобы Qt успел
применить новую геометрию виджета до обращения к PlayCtrl:

```python
def resizeEvent(self, event):
    super().resizeEvent(event)
    if self.playback_handle >= 0:
        QTimer.singleShot(10, self._notify_wnd_resize)

def _notify_wnd_resize(self):
    self._playback_ctrl_v40(NET_DVR_CHANGEWNDRESOLUTION)
    lib.PlayM4_RefreshPlay(ctypes.c_int(self._zoom_port))
    if self._zoom_w < 0.999:
        self._apply_zoom()  # переприменить зум
```

### Что не работает

Прямое изменение размера X11 child-окна через `XResizeWindow` / `XMoveResizeWindow`
(без `CHANGEWNDRESOLUTION`) — PlayCtrl рисует в старом размере поверх нового окна.

---

## Сводная таблица API

| Задача | API | Библиотека |
|---|---|---|
| Ускорить воспроизведение | `NET_DVR_PlayBackControl_V40(handle, 5)` | HCNetSDK |
| Замедлить воспроизведение | `NET_DVR_PlayBackControl_V40(handle, 6)` | HCNetSDK |
| Нормальная скорость | `NET_DVR_PlayBackControl_V40(handle, 7)` | HCNetSDK |
| Получить размер кадра | `PlayM4_GetPictureSize(port, &w, &h)` | PlayCtrl |
| Цифровой зум | `PlayM4_SetDisplayRegion(port, 0, &rect, hwnd, 1)` | PlayCtrl |
| Сбросить зум | `PlayM4_SetDisplayRegion(port, 0, NULL, hwnd, 0)` | PlayCtrl |
| Уведомить об изменении окна | `NET_DVR_PlayBackControl_V40(handle, 36)` | HCNetSDK |
| Перерисовать кадр | `PlayM4_RefreshPlay(port)` | PlayCtrl |

---

## Окружение

- **ОС:** Linux (Ubuntu 24)
- **SDK:** HCNetSDK ~6.1.x, порт подключения 8000
- **PlayCtrl:** libPlayCtrl.so v7.3.x (Linux)
- **GUI:** PySide6, QWidget с `WA_PaintOnScreen`
- **Протокол:** бинарный SDK (не ISAPI)
