# Hikvision binding bundle

Этот пакет подготовлен для переноса на другой проект.

Содержимое:

- `docs/HIKVISION_BINDING_AUDIT.md`
  - что реализовано самостоятельно;
  - что использовано из готового внешнего биндинга;
  - что переносить в новый проект.
- `docs/docs_hikvision_playback.md`
  - практические заметки по playback в режиме `hWnd`.
- `python/hikvision_player/sdk/playctr.py`
  - локальные playback-константы и структуры.
- `python/hikvision_player/sdk/playctrl_native.py`
  - минимальный production-wrapper для `libPlayCtrl.so`.
- `python/playm4.py`
  - расширенный экспериментальный wrapper PlayM4.
- `python/hikvision_player/sdk/device.py`
  - сервисный слой, где вручную добиндены `NET_DVR_GetMonthRecord`,
    `NET_DVR_PlayBackByTime_V40` и playback callback/hWnd flow.

Что не входит:

- внешний пакет `hikvision_sdk`;
- вендорские `.so` из HCNetSDK/PlayCtrl;
- тестовые скрипты и UI-слой.
