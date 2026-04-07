#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE_LIB_DIR="${1:-$ROOT_DIR/EN-HCNetSDKV6.1.9.48_build20230410_linux64/lib}"
TARGET_LIB_DIR="$ROOT_DIR/vendor/hikvision/lib"

if [[ ! -d "$SOURCE_LIB_DIR" ]]; then
  echo "SDK library directory not found: $SOURCE_LIB_DIR" >&2
  exit 1
fi

mkdir -p "$TARGET_LIB_DIR"
cp -a "$SOURCE_LIB_DIR"/. "$TARGET_LIB_DIR"/

echo "SDK runtime copied to: $TARGET_LIB_DIR"
