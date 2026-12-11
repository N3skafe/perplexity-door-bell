"""시스템 트레이 아이콘. pystray와 Pillow가 있을 때만 쓴다."""

from __future__ import annotations

from typing import Callable


def available() -> bool:
    try:
        import PIL  # noqa: F401
        import pystray  # noqa: F401
    except ImportError:
        return False
    return True


def _image():
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((6, 6, 58, 58), fill=(32, 128, 141, 255))
    draw.ellipse((26, 40, 38, 52), fill=(255, 255, 255, 255))
    draw.pieslice((18, 14, 46, 46), 180, 360, fill=(255, 255, 255, 255))
    return image


class Tray:
    def __init__(self, on_show: Callable[[], None], on_quit: Callable[[], None], label: Callable[[str], str]):
        self._on_show = on_show
        self._on_quit = on_quit
        self._label = label
        self._icon = None

    def start(self) -> None:
        if self._icon is not None:
            return
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem(lambda item: self._label("tray_show"), lambda icon, item: self._on_show(), default=True),
            pystray.MenuItem(lambda item: self._label("tray_quit"), lambda icon, item: self._on_quit()),
        )
        self._icon = pystray.Icon("PerplexityDoorBell", _image(), "Perplexity completion alert", menu)
        self._icon.run_detached()

    def stop(self) -> None:
        icon, self._icon = self._icon, None
        if icon is not None:
            icon.stop()