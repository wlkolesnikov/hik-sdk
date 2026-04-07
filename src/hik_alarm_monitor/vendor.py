from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from pathlib import Path

from .exceptions import LibraryLayoutError


def _rtld_flag(name: str, fallback: int) -> int:
    return int(getattr(ctypes, name, getattr(os, name, fallback)))


RTLD_GLOBAL = _rtld_flag("RTLD_GLOBAL", 0x100)
RTLD_NOW = _rtld_flag("RTLD_NOW", 0x2)


@dataclass(frozen=True)
class HikvisionRuntimeLayout:
    root_dir: Path
    lib_dir: Path
    component_dir: Path | None
    main_library: Path
    crypto_library: Path | None
    ssl_library: Path | None
    preload_libraries: tuple[Path, ...]


def default_runtime_root() -> Path:
    return Path(__file__).resolve().parents[2] / "vendor" / "hikvision"


def _resolve_library(directory: Path, *candidates: str) -> Path | None:
    for candidate in candidates:
        path = directory / candidate
        if path.exists():
            return path
    return None


def resolve_runtime_layout(runtime_root: str | Path | None = None) -> HikvisionRuntimeLayout:
    root_dir = Path(
        runtime_root or os.environ.get("HIKVISION_SDK_ROOT") or default_runtime_root()
    ).resolve()
    lib_dir = root_dir / "lib"
    component_dir = lib_dir / "HCNetSDKCom"

    if not lib_dir.exists():
        raise LibraryLayoutError(f"Hikvision runtime directory not found: {lib_dir}")

    main_library = _resolve_library(lib_dir, "libhcnetsdk.so", "libHCNetSDK.so")
    if main_library is None:
        raise LibraryLayoutError(f"HCNetSDK shared library not found in {lib_dir}")

    crypto_library = _resolve_library(lib_dir, "libcrypto.so.1.1", "libcrypto.so")
    ssl_library = _resolve_library(lib_dir, "libssl.so.1.1", "libssl.so")

    preload: list[Path] = []
    for name in (
        "libcrypto.so.1.1",
        "libcrypto.so",
        "libssl.so.1.1",
        "libssl.so",
        "libhpr.so",
        "libHCCore.so",
        "libNPQos.so",
        "libAudioRender.so",
        "libSuperRender.so",
        "libopenal.so.1",
        "libPlayCtrl.so",
    ):
        path = _resolve_library(lib_dir, name)
        if path is not None and path not in preload:
            preload.append(path)

    if main_library not in preload:
        preload.append(main_library)

    return HikvisionRuntimeLayout(
        root_dir=root_dir,
        lib_dir=lib_dir,
        component_dir=component_dir if component_dir.exists() else None,
        main_library=main_library,
        crypto_library=crypto_library,
        ssl_library=ssl_library,
        preload_libraries=tuple(preload),
    )


def load_hcnetsdk(runtime_root: str | Path | None = None) -> tuple[ctypes.CDLL, HikvisionRuntimeLayout]:
    layout = resolve_runtime_layout(runtime_root)
    lib_dir_text = str(layout.lib_dir)
    ld_library_path = os.environ.get("LD_LIBRARY_PATH", "")
    current_paths = [item for item in ld_library_path.split(":") if item]
    if lib_dir_text not in current_paths:
        new_value = ":".join([lib_dir_text, *current_paths]) if current_paths else lib_dir_text
        os.environ["LD_LIBRARY_PATH"] = new_value
    loaded: dict[Path, ctypes.CDLL] = {}
    original_cwd = Path.cwd()
    try:
        os.chdir(layout.lib_dir)
        for library_path in layout.preload_libraries:
            loaded[library_path] = ctypes.CDLL(str(library_path), mode=RTLD_GLOBAL | RTLD_NOW)
    finally:
        os.chdir(original_cwd)
    return loaded[layout.main_library], layout
