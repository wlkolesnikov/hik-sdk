# py-hik-sdk-alarm-monitor

Стартовый проект для приема тревог от устройств Hikvision через `HCNetSDK` и публикации тревог в MQTT.

Что уже есть:

- самостоятельный Python-биндинг к `libhcnetsdk.so` без зависимости от внешнего `hikvision_sdk`;
- runtime-загрузка SDK только из отдельного каталога `vendor/hikvision/`;
- логин, постановка на тревоги, callback и закрытие alarm-канала;
- разбор `COMM_ALARM_V30`, `COMM_ALARM_V40` и `COMM_ALARM_RULE`;
- публикация тревог в MQTT;
- публикация состояния камеры в MQTT;
- watchdog состояния камеры через `NET_DVR_GetDVRWorkState_V30`;
- автоматический reconnect и повторное открытие alarm-канала после восстановления камеры;
- минимальный `dispatcher` поверх MQTT;
- минимальный `post-client` поверх MQTT;
- live preview в GTK-окне через `HCNetSDK + PlayCtrl`;
- единая точка входа `main.py`;
- пять режимов работы:
  - `console` — печать тревог в консоль;
  - `mqtt` — публикация тревог в MQTT;
  - `dispatcher` — распределение тревог по постам;
  - `post-client` — прием задач поста и отправка `ack/status`;
  - `preview` — прямой live preview камеры в GTK-окне.

Правило структуры проекта:

- см. [DEVELOPMENT.md](./DEVELOPMENT.md)

Архитектура MVP:

- см. [архитектура.md](./архитектура.md)

Структура runtime-библиотек:

- `vendor/hikvision/lib/libhcnetsdk.so`
- `vendor/hikvision/lib/libHCCore.so`
- `vendor/hikvision/lib/libhpr.so`
- `vendor/hikvision/lib/libcrypto.so.1.1`
- `vendor/hikvision/lib/libssl.so.1.1`
- `vendor/hikvision/lib/HCNetSDKCom/...`

Быстрое наполнение `vendor/hikvision/` из уже лежащего в репозитории SDK:

```bash
./scripts/sync_hikvision_sdk.sh
```

Установка зависимостей:

```bash
sudo apt install python3-paho-mqtt
```

Без `python3-paho-mqtt` режим `mqtt` работать не будет.

Запуск в консольном режиме:

```bash
python3 main.py
```

или явно:

```bash
APP_MODE=console python3 main.py
```

Запуск в MQTT-режиме:

```bash
APP_MODE=mqtt MQTT_HOST=localhost MQTT_PORT=1883 python3 -u main.py
```

Запуск `dispatcher`:

```bash
APP_MODE=dispatcher MQTT_HOST=localhost MQTT_PORT=1883 python3 -u main.py
```

Запуск `post-client`:

```bash
APP_MODE=post-client POST_ID=post-01 POST_REGIONS=region-a MQTT_HOST=localhost MQTT_PORT=1883 python3 -u main.py
```

Запуск `preview`:

```bash
APP_MODE=preview PREVIEW_CHANNEL=1 PREVIEW_STREAM=main PREVIEW_LINK_MODE=0 python3 -u main.py
```

Для быстрой оценки скорости старта можно переключать поток прямо в команде:

```bash
APP_MODE=preview PREVIEW_STREAM=main python3 -u main.py
APP_MODE=preview PREVIEW_STREAM=sub python3 -u main.py
```

Основные переменные окружения:

- `APP_MODE` — `console`, `mqtt`, `dispatcher`, `post-client` или `preview`
- `CAMERA_HOST`
- `CAMERA_PORT`
- `CAMERA_USERNAME`
- `CAMERA_PASSWORD`
- `CAMERA_MACRO`
- `CAMERA_REGION`
- `CAMERA_OBJECT`
- `CAMERA_ID`
- `MQTT_HOST`
- `MQTT_PORT`
- `MQTT_USERNAME`
- `MQTT_PASSWORD`
- `MQTT_CLIENT_ID`
- `CAMERA_WATCHDOG_INTERVAL_SEC`
- `CAMERA_WATCHDOG_FAILURE_THRESHOLD`
- `CAMERA_RECONNECT_INTERVAL_SEC`
- `DISPATCHER_ACK_TIMEOUT_SEC`
- `POST_ID`
- `POST_REGIONS`
- `POST_AUTO_DONE_SEC`
- `PREVIEW_CHANNEL`
- `PREVIEW_STREAM` — `main`, `sub`, `third`, `fourth`, `fifth`, `sixth`
- `PREVIEW_STREAM_TYPE` — fallback-номер потока
- `PREVIEW_LINK_MODE`
- `PREVIEW_WINDOW_WIDTH`
- `PREVIEW_WINDOW_HEIGHT`
- `LOG_LEVEL`

Важно:

- для `pusher`, `dispatcher` и `post-client` лучше задавать разные `MQTT_CLIENT_ID`, чтобы клиенты не выбивали друг друга из брокера;
- `preview` работает в `hPlayWnd`-режиме через X11/XWayland.

MQTT topic тревоги:

```text
hikvision/{macro}/{region}/{object}/{camera_id}/alarm
```

MQTT topic состояния камеры:

```text
hikvision/{macro}/{region}/{object}/{camera_id}/status
```

Payload тревоги содержит:

- `event_id`
- `camera_id`
- `ip`
- `port`
- `channel`
- `command`
- `alarm_type`
- `received_at`
- `details`

В текущей реализации дополнительно передается `event_time`.
Для `COMM_ALARM_V30` оно обычно `null`, потому что устройство не присылает timestamp в этом формате.

Пример `alarm`:

```json
{
  "event_id": "4ff11f20-6cbb-42e8-b9b9-216021fa451a",
  "camera_id": "cam-192-168-1-87",
  "ip": "192.168.1.87",
  "port": 8000,
  "channel": 1,
  "command": "COMM_ALARM_V30",
  "alarm_type": "motion_detection",
  "event_time": null,
  "received_at": "2026-04-06T14:15:32.460456",
  "details": {
    "alarm_input_number": 0,
    "triggered_alarm_outputs": [],
    "record_channels": [],
    "active_channels": [1],
    "active_disks": []
  }
}
```

Пример `status`:

```json
{
  "camera_id": "cam-192-168-1-87",
  "ip": "192.168.1.87",
  "status": "online",
  "timestamp": "2026-04-06T17:36:40.936453",
  "reason": null
}
```

Логика watchdog и reconnect:

- после успешного login публикуется `status=online`;
- раз в `CAMERA_WATCHDOG_INTERVAL_SEC` вызывается `NET_DVR_GetDVRWorkState_V30`;
- если подряд накопилось `CAMERA_WATCHDOG_FAILURE_THRESHOLD` ошибок, публикуется `status=offline`;
- затем процесс раз в `CAMERA_RECONNECT_INTERVAL_SEC` повторяет `login -> arm`;
- после успешного восстановления снова публикуется `status=online`.

Логика `dispatcher`:

- подписывается на `hikvision/+/+/+/+/alarm`
- подписывается на `hikvision/+/+/+/+/status`
- подписывается на `hikvision/post/+/status`
- подписывается на `hikvision/post/+/ack`
- назначает тревогу первому свободному посту нужного региона
- если свободного поста нет, держит задачу в памяти
- если `accepted` не пришел за `DISPATCHER_ACK_TIMEOUT_SEC`, задача переназначается

Важно:

- текущий MVP-диспетчер добавляет в `task` логин и пароль из `CAMERA_USERNAME` и `CAMERA_PASSWORD`
- это подходит для стенда и одиночной камеры
- для нескольких камер позже понадобится отдельный реестр камер и credentials

Логика `post-client`:

- подписывается на `hikvision/post/{POST_ID}/task`
- при старте публикует `hikvision/post/{POST_ID}/status` со значением `free`
- при получении `task` печатает задачу в консоль
- сразу отправляет `ack=accepted`
- переводит себя в `busy`
- через `POST_AUTO_DONE_SEC` автоматически отправляет `ack=done`
- затем возвращается в `free`

Логика `preview`:

- выполняет `NET_DVR_Login_V40`
- запускает live preview через `NET_DVR_RealPlay_V40` в `Gtk.DrawingArea`
- использует прямой `hPlayWnd`-режим, без callback-декодирования
- для изменения размера окна использует цепочку:
  - `NET_DVR_RealPlayRestart`
  - `PlayM4_SetVideoWindow`
  - `PlayM4_WndResolutionChange`
  - `PlayM4_RefreshPlay`

Минимальный пример прямого использования SDK-слоя:

```python
from hik_alarm_monitor import AlarmSetupOptions, ConnectionParams, HikvisionAlarmClient

client = HikvisionAlarmClient()
client.connect(
    ConnectionParams(
        host="192.168.1.64",
        port=8000,
        username="admin",
        password="secret",
    )
)
client.arm()

event = client.next_event(timeout=10.0)
print(event)

client.close()
```
