# post-client

Отдельное приложение оператора, которое развивается автономно внутри каталога
`post-client`.

`post-client` получает задачи тревог от `dispatcher`, открывает live-видео
камер и показывает их в одном GTK-окне как динамическую сетку.

См. также:

- [архитектура.md](/home/klimm/py-hik-sdk-alarm-monitor/post-client/архитектура.md)
- [DEVELOPMENT.md](/home/klimm/py-hik-sdk-alarm-monitor/post-client/DEVELOPMENT.md)
- [vendor/hikvision/README.md](/home/klimm/py-hik-sdk-alarm-monitor/post-client/vendor/hikvision/README.md)

## Назначение

- получать задачи тревог от `dispatcher`
- автоматически открывать трансляции камер
- одновременно показывать несколько активных тревог
- перестраивать сетку окна по числу активных камер

## Что уже собрано

В каталоге [vendor/hikvision](/home/klimm/py-hik-sdk-alarm-monitor/post-client/vendor/hikvision)
уже лежит runtime для Hikvision SDK и `PlayCtrl`.

Основные библиотеки:

- `libhcnetsdk.so`
- `libPlayCtrl.so`
- `libAudioRender.so`
- `libSuperRender.so`
- `libHCCore.so`
- `libhpr.so`
- `libNPQos.so`
- `libcrypto.so.1.1`
- `libssl.so.1.1`
- `libopenal.so.1`
- `libz.so`
- `HCNetSDKCom/*`

## Системные зависимости

В этот каталог не входят:

- `GTK3`
- `PyGObject`
- системные X11/XWayland-библиотеки
- `python3-paho-mqtt`

Эти зависимости должны ставиться на рабочую станцию отдельно.

## MQTT-контракт

`post-client` подписывается на:

- `hikvision/post/{post_id}/task`

`post-client` публикует:

- `hikvision/post/{post_id}/status`
- `hikvision/post/{post_id}/ack`

Минимальные статусы поста:

- `free`
- `busy`
- `offline`

Минимальные `ack`:

- `accepted`
- `done`

## Preview

Live preview строится через прямой путь:

`camera -> HCNetSDK -> PlayCtrl -> GTK window`

Практически это означает:

- логин через `NET_DVR_Login_V40`
- запуск preview через `NET_DVR_RealPlay_V40` в `hPlayWnd`-режиме
- рендер выполняет `PlayCtrl`, а не Python-код

Рабочая цепочка resize на Linux:

- `NET_DVR_RealPlayRestart`
- `PlayM4_SetVideoWindow`
- `PlayM4_WndResolutionChange`
- `PlayM4_RefreshPlay`

## Основное поведение UI

- одно главное окно
- одна активная камера = одна ячейка
- если приходит тревога от уже открытой камеры, новая ячейка не создается
- сетка пересчитывается автоматически по числу активных камер

Размеры сетки:

- `1` камера -> `1x1`
- `2-4` камер -> `2x2`
- `5-9` камер -> `3x3`
- `10-16` камер -> `4x4`
- `17-25` камер -> `5x5`
- `26-36` камер -> `6x6`

## Ближайший MVP

1. Открыть одно GTK-окно
2. Подписаться на `task`
3. Принимать задачи и отправлять `ack=accepted`
4. Открывать preview в ячейках
5. Перестраивать сетку
6. Завершать задачи по таймеру и отправлять `ack=done`

## TODO разработки

Состояние на сейчас:

- общий репозиторий уже содержит прототипы MQTT/preview, но разработка клиента
  вынесена в отдельное приложение внутри `post-client`
- первым этапом собирается отдельный консольный runtime с собственной моделью
  задач, чтобы потом подключить GTK без смешивания UI и очередей

Текущий план:

- `[x]` собрать отдельную точку входа приложения в `post-client`
- `[x]` вынести локальные `config`, `models`, `mqtt_bus` и ядро `post_client`
- `[x]` реализовать прием `task`, `ack=accepted`, `ack=done` и `status`
- `[x]` реализовать дедупликацию по `camera_id`
- `[x]` реализовать внутреннюю очередь и лимит `36` камер
- `[x]` покрыть ядро тестами
- `[x]` добавить GTK-окно и grid layout
- `[ ]` встроить live preview через `HCNetSDK + PlayCtrl`
- `[x]` показать метаданные тревоги внутри ячеек
- `[ ]` добавить ручное завершение задачи оператором
- `[ ]` синхронизировать контракт загрузки поста с `dispatcher`

Важно:

- текущий `dispatcher` в корне проекта назначает задачи только постам со
  статусом `free`
- это противоречит целевой модели `post-client`, где один пост должен уметь
  держать несколько активных камер
- поэтому следующий архитектурный шаг после GTK-MVP это согласовать модель
  загрузки поста и правила назначения задач

## Отдельный запуск

Консольный runtime отдельного приложения запускается так:

```bash
POST_UI_MODE=console python3 -u post-client/main.py
```

Пример с явными параметрами MQTT:

```bash
POST_UI_MODE=console POST_ID=post-01 POST_REGIONS=region-a MQTT_HOST=localhost MQTT_PORT=1883 python3 -u post-client/main.py
```

GTK-окно с динамической сеткой запускается так:

```bash
POST_UI_MODE=gtk POST_ID=post-01 POST_REGIONS=region-a MQTT_HOST=localhost MQTT_PORT=1883 python3 -u post-client/main.py
```
