"""개발 폴더와 exe 옆 폴더를 구분한다."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_VERSION = "1.2.0"


def install_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", install_dir()))
    return Path(__file__).resolve().parent


_MAX_CONFIG_BYTES = 1_000_000


def user_config_path() -> Path:
    """exe 옆에 설정을 쓸 수 없을 때 쓰는 경로."""
    # 설치된 exe는 환경 변수로 설정 위치를 바꾸지 않는다. 검사에서만 쓴다.
    if not getattr(sys, "frozen", False):
        override = os.environ.get("DOORBELL_CONFIG_DIR")
        if override:
            return Path(override) / "config.json"
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "PerplexityDoorBell" / "config.json"


def _reparse_point(path: Path) -> bool:
    """심볼릭 링크나 정션이면 그 너머에 설정을 쓰지 않는다."""
    try:
        if path.is_symlink():
            return True
        if path.is_dir():
            checker = getattr(path, "is_junction", None)
            if checker and checker():
                return True
    except OSError:
        return True
    return False


def can_update_file(path: Path) -> bool:
    """파일 내용과 같은 폴더의 임시 파일을 바꿀 수 있는지 확인한다."""
    if _reparse_point(path) or _reparse_point(path.parent):
        return False
    probe = path.with_name(f".{path.name}.{os.getpid()}.write-probe")
    fd = None
    try:
        if path.exists():
            with path.open("r+b"):
                pass
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(probe, flags)
        return True
    except OSError:
        return False
    finally:
        if fd is not None:
            os.close(fd)
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass


def _copy_new_file(src: Path, dst: Path) -> None:
    data = src.read_bytes()
    if len(data) > _MAX_CONFIG_BYTES:
        raise OSError("config too large")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(dst, flags)
    try:
        os.write(fd, data)
    except OSError:
        os.close(fd)
        try:
            dst.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    os.close(fd)


def writable_config_path(preferred: Path) -> Path:
    """설정을 저장할 수 있는 경로를 고른다. 막혀 있으면 기존 내용을 복사해 둔다."""
    preferred = Path(preferred)
    if can_update_file(preferred):
        return preferred
    fallback = user_config_path()
    if _reparse_point(fallback) or _reparse_point(fallback.parent):
        return preferred
    try:
        fallback.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return preferred
    if _reparse_point(fallback.parent) or _reparse_point(fallback):
        return preferred
    if fallback.exists():
        return fallback
    if not preferred.exists():
        return fallback
    try:
        _copy_new_file(preferred, fallback)
    except FileExistsError:
        return fallback
    except OSError:
        return preferred
    return fallback


def _fill_missing_class_token(config: Path, bundled: Path) -> None:
    """이미 있는 설정의 소리와 언어는 두고, 없는 입력란 클래스 토큰만 채운다."""
    if config.resolve() == bundled.resolve():
        return
    try:
        current = json.loads(config.read_text(encoding="utf-8"))
        incoming = json.loads(bundled.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError, TypeError):
        return
    if not isinstance(current, dict) or not isinstance(incoming, dict):
        return
    anchor = current.get("anchor")
    bundled_anchor = incoming.get("anchor")
    if not isinstance(anchor, dict) or not isinstance(bundled_anchor, dict):
        return
    token = bundled_anchor.get("class_contains")
    if not isinstance(token, str) or not token or "class_contains" in anchor:
        return
    anchor["class_contains"] = token
    text = json.dumps(current, ensure_ascii=False, indent=2) + "\n"
    temporary = config.with_suffix(config.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(config)


def ensure_install_files() -> None:
    root = install_dir()
    bundled = bundle_dir()
    config = root / "config.json"
    bundled_config = bundled / "config.json"
    if not config.exists() and bundled_config.exists() and bundled_config.resolve() != config.resolve():
        config.write_bytes(bundled_config.read_bytes())
    elif config.exists() and bundled_config.exists():
        _fill_missing_class_token(config, bundled_config)
    sound = root / "sounds" / "done.wav"
    bundled_sound = bundled / "sounds" / "done.wav"
    if not sound.exists() and bundled_sound.exists() and bundled_sound.resolve() != sound.resolve():
        sound.parent.mkdir(parents=True, exist_ok=True)
        sound.write_bytes(bundled_sound.read_bytes())
