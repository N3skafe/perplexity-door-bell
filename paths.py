"""개발 폴더와 exe 옆 폴더를 구분한다."""

from __future__ import annotations

import json
import sys
from pathlib import Path

APP_VERSION = "1.1.1"


def install_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", install_dir()))
    return Path(__file__).resolve().parent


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
