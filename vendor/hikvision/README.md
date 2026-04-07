Этот каталог предназначен только для runtime-библиотек Hikvision, которые использует слой приема тревог.

Ожидаемая структура:

- `lib/libhcnetsdk.so`
- `lib/libHCCore.so`
- `lib/libhpr.so`
- `lib/libcrypto.so.1.1`
- `lib/libssl.so.1.1`
- `lib/HCNetSDKCom/*.so`

Если в репозитории уже лежит оригинальный Linux SDK-пакет Hikvision, используйте:

```bash
./scripts/sync_hikvision_sdk.sh
```
