"""소리와 팝업을 고르고, Perplexity 완료 알림을 감시한다."""

from __future__ import annotations

import argparse
import ctypes
import queue
import threading
import time
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

import i18n
import inspect_ui
import monitor
import notify
import paths
import autostart
import tray

_MUTEX = None
TITLE_LIMIT = 80


def _thread_title(hwnd: int) -> str:
    try:
        raw = inspect_ui._window_text(hwnd)
    except Exception:
        return ""
    text = " ".join(str(raw or "").split())
    if len(text) > TITLE_LIMIT:
        text = text[: TITLE_LIMIT - 1].rstrip() + "…"
    return text


def already_running() -> bool:
    global _MUTEX
    kernel32 = ctypes.windll.kernel32
    kernel32.SetLastError(0)
    handle = kernel32.CreateMutexW(None, False, "Local\\PerplexityDoorBell.v1")
    if not handle:
        return False
    if kernel32.GetLastError() == 183:
        return True
    _MUTEX = handle
    return False


def _font_family(code: str) -> str:
    have = set(tkfont.families())
    for name in i18n.FONT_CANDIDATES.get(i18n.normalize(code), ("Segoe UI",)):
        if name in have:
            return name
    return "Segoe UI"


def _list_font_family() -> str:
    have = set(tkfont.families())
    for name in i18n.LIST_FONT_CANDIDATES:
        if name in have:
            return name
    return "Segoe UI"


def _status_text(obs: dict, result: dict, language: str) -> str:
    status = obs.get("status")
    if status == "window_missing":
        return i18n.text(language, "window_missing")
    if status == "ambiguous_window":
        return i18n.text(language, "ambiguous")
    if status != "ok":
        return i18n.text(language, "read_failed")
    phase = {
        "IDLE": i18n.text(language, "phase_idle"),
        "GENERATING": i18n.text(language, "phase_generating"),
        "UNKNOWN": i18n.text(language, "phase_unknown"),
    }.get(result.get("phase") or "", result.get("phase") or "")
    window = obs.get("window") or {}
    hwnd = window.get("hwnd_hex") or "-"
    if window.get("is_iconic"):
        return i18n.text(language, "minimized", hwnd=hwnd)
    place = i18n.text(language, "place_front" if window.get("is_foreground") else "place_covered")
    text = f"{phase} · {place} · {hwnd}"
    if "interrupted" in (result.get("events") or []):
        text += " · " + i18n.text(language, "interrupted")
    return text


class App:
    def __init__(self, auto_start: bool = True, config_path: Path | None = None):
        paths.ensure_install_files()
        notify.ensure_default_sound(notify.DEFAULT_SOUND)
        self.path = paths.writable_config_path(config_path or monitor.CONFIG_PATH)
        self.config = monitor.load_config(self.path)
        self.queue: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.tracker: monitor.Tracker | None = None
        self.root = tk.Tk()
        self.root.geometry("520x640")
        self.root.minsize(480, 560)
        self.status_var = tk.StringVar()
        self.hint_var = tk.StringVar()
        self.sound_var = tk.StringVar(value=str(self.config.get("sound_file") or ""))
        self.popup_var = tk.BooleanVar(value=bool(self.config.get("popup_enabled")))
        self.seconds_var = tk.StringVar(value=str(self._popup_seconds()))
        self.title_var = tk.BooleanVar(value=self.config.get("show_thread_title", True) is not False)
        self.focus_var = tk.BooleanVar(value=bool(self.config.get("focus_on_close")))
        self._last_hwnd = 0
        self.tray_var = tk.BooleanVar(value=bool(self.config.get("start_minimized")))
        self.autostart_var = tk.BooleanVar(value=autostart.is_enabled())
        self._tray = None
        self._thread_title = ""
        self.language_var = tk.StringVar(value=i18n.label_for(self.config.get("language")))
        self._status_key: str | None = None
        self._last_obs: dict | None = None
        self._last_result: dict | None = None
        self._last_rebound = False
        self._hint_key: str | None = None
        self._applied_code: str | None = None
        self._unsaved_language: str | None = None
        self._queued_language: str | None = None
        self._in_language_commit = False
        self._drain_after: str | None = None
        self._picking = False
        self._build()
        self._apply_language()
        # 표시 값이 바뀌는 순간 언어를 적용한다. 목록 클릭은 current()를 비워 둔 채
        # 글자만 바꿀 수 있어서, 인덱스를 나중에 다시 읽으면 한국어로 남는다.
        self.language_var.trace_add("write", self._on_language_var)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_button)
        self._schedule_drain()
        if auto_start:
            self.start()
        if self.config.get("start_minimized"):
            self._hide_to_tray()

    def _lang(self) -> str:
        return i18n.normalize(self.config.get("language"))

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        self.title_label = ttk.Label(outer)
        self.title_label.pack(anchor="w")
        self.intro_label = ttk.Label(outer, wraplength=480)
        self.intro_label.pack(anchor="w", pady=(6, 12))
        self.language_heading = ttk.Label(outer)
        self.language_heading.pack(anchor="w")
        self.language_box = ttk.Combobox(
            outer,
            textvariable=self.language_var,
            values=[label for _code, label in i18n.LANGUAGES],
            state="readonly",
            width=18,
        )
        self.language_box.pack(anchor="w", pady=(2, 10))
        self.language_box.current(self._index_for_code(self._lang()))
        self.language_box.bind("<<ComboboxSelected>>", self._on_language)
        self._install_language_list()
        self.status_heading = ttk.Label(outer)
        self.status_heading.pack(anchor="w")
        self.status_label = ttk.Label(outer, textvariable=self.status_var, wraplength=480)
        self.status_label.pack(anchor="w", pady=(2, 10))
        buttons = ttk.Frame(outer)
        buttons.pack(anchor="w", pady=(0, 14))
        self.start_button = ttk.Button(buttons, command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(buttons, command=self.stop)
        self.stop_button.pack(side="left", padx=(8, 0))
        self.pick_button = ttk.Button(buttons, command=self.pick_window)
        self.pick_button.pack(side="left", padx=(8, 0))
        self.sound_heading = ttk.Label(outer)
        self.sound_heading.pack(anchor="w")
        ttk.Label(outer, textvariable=self.sound_var, wraplength=480).pack(anchor="w", pady=(2, 6))
        sound_buttons = ttk.Frame(outer)
        sound_buttons.pack(anchor="w")
        self.browse_button = ttk.Button(sound_buttons, command=self.browse)
        self.browse_button.pack(side="left")
        self.preview_button = ttk.Button(sound_buttons, command=self.preview)
        self.preview_button.pack(side="left", padx=(8, 0))
        self.popup_check = ttk.Checkbutton(outer, variable=self.popup_var, command=self._save_popup)
        self.popup_check.pack(anchor="w", pady=(12, 8))
        seconds_row = ttk.Frame(outer)
        seconds_row.pack(anchor="w", pady=(0, 2))
        self.seconds_label = ttk.Label(seconds_row)
        self.seconds_label.pack(side="left")
        self.seconds_box = ttk.Spinbox(
            seconds_row, from_=0, to=3600, width=5, textvariable=self.seconds_var, command=self._save_seconds
        )
        self.seconds_box.pack(side="left", padx=(8, 0))
        self.seconds_box.bind("<Return>", lambda _e: self._save_seconds())
        self.seconds_box.bind("<FocusOut>", lambda _e: self._save_seconds())
        self.title_check = ttk.Checkbutton(
            outer, variable=self.title_var, command=lambda: self._save_flag("show_thread_title", self.title_var)
        )
        self.title_check.pack(anchor="w", pady=(0, 2))
        self.focus_check = ttk.Checkbutton(
            outer, variable=self.focus_var, command=lambda: self._save_flag("focus_on_close", self.focus_var)
        )
        self.focus_check.pack(anchor="w", pady=(0, 2))
        self.autostart_check = ttk.Checkbutton(outer, variable=self.autostart_var, command=self._save_autostart)
        self.autostart_check.pack(anchor="w", pady=(0, 2))
        self.tray_check = ttk.Checkbutton(outer, variable=self.tray_var, command=self._save_tray)
        self.tray_check.pack(anchor="w", pady=(0, 8))
        self.hint_label = ttk.Label(outer, textvariable=self.hint_var, wraplength=480)
        self.hint_label.pack(anchor="w")
        self._sync_buttons()

    def _apply_language(self) -> None:
        lang = self._lang()
        family = _font_family(lang)
        body = (family, 10)
        title = (family, 16, "bold")
        heading = (family, 10, "bold")
        self.root.title(f"{i18n.text(lang, 'app_title')} {paths.APP_VERSION}")
        self.title_label.configure(text=i18n.text(lang, "app_title"), font=title)
        self.intro_label.configure(text=i18n.text(lang, "intro"), font=body)
        self.language_heading.configure(text=i18n.text(lang, "language_heading"), font=heading)
        self.status_heading.configure(text=i18n.text(lang, "status_heading"), font=heading)
        self.status_label.configure(font=body)
        self.sound_heading.configure(text=i18n.text(lang, "sound_heading"), font=heading)
        self.start_button.configure(text=i18n.text(lang, "start"))
        self.stop_button.configure(text=i18n.text(lang, "stop"))
        self.pick_button.configure(text=i18n.text(lang, "pick_window"))
        self.browse_button.configure(text=i18n.text(lang, "browse"))
        self.preview_button.configure(text=i18n.text(lang, "preview"))
        self.popup_check.configure(text=i18n.text(lang, "popup_check"))
        self.seconds_label.configure(text=i18n.text(lang, "popup_seconds_label"))
        self.title_check.configure(text=i18n.text(lang, "title_check"))
        self.focus_check.configure(text=i18n.text(lang, "focus_check"))
        self.autostart_check.configure(text=i18n.text(lang, "autostart_check"))
        self.tray_check.configure(text=i18n.text(lang, "tray_check"))
        self.hint_label.configure(font=body)
        self.status_var.set(self._render_status())
        if not self._hint_key:
            self._hint_key = "hint_saved"
        self.hint_var.set(i18n.text(lang, self._hint_key))
        self._applied_code = lang
        notify.apply_popup_language(self.root, lang, family)

    def _index_for_code(self, code: str) -> int:
        for index, (item, _label) in enumerate(i18n.LANGUAGES):
            if item == code:
                return index
        return 0

    def _render_status(self) -> str:
        lang = self._lang()
        if self._status_key:
            return i18n.text(lang, self._status_key)
        if self._last_obs is None:
            return i18n.text(lang, "preparing")
        text = _status_text(self._last_obs, self._last_result or {}, lang)
        if self._last_rebound:
            text += " · " + i18n.text(lang, "rebound")
        return text

    def _show_status_key(self, key: str) -> None:
        self._status_key = key
        self.status_var.set(i18n.text(self._lang(), key))

    def _show_observation(self, obs: dict, result: dict, rebound: bool) -> None:
        self._last_obs = obs
        self._last_result = result
        self._last_rebound = rebound
        self._status_key = None
        self.status_var.set(self._render_status())

    def _set_hint(self, key: str) -> None:
        self._hint_key = key
        self.hint_var.set(i18n.text(self._lang(), key))

    def _language_list_path(self) -> str:
        popdown = self.language_box.tk.call("ttk::combobox::PopdownWindow", self.language_box)
        return f"{popdown}.f.l"

    def _install_language_list(self) -> None:
        """목록을 열기 전에 한 번만 글꼴을 두고, 이 목록의 선택만 값으로 확정한다."""
        family = _list_font_family()
        style = ttk.Style(self.root)
        style.configure("Lang.TCombobox", font=(family, 11))
        self.language_box.configure(style="Lang.TCombobox")
        listbox = self._language_list_path()
        self.language_box.tk.call(
            listbox,
            "configure",
            "-font",
            (family, 11),
            "-foreground",
            "black",
            "-background",
            "white",
            "-selectforeground",
            "black",
            "-selectbackground",
            "#d6e8f8",
        )
        # 이 목록만 Windows FocusOut의 LBCancel보다 먼저 멈추게 한다.
        # 바인딩은 위젯 태그라 ComboboxListbox보다 먼저 실행되고, break면 거기서 끝난다.
        keep = self.root.register(self._keep_language_list_selection)
        choose = self.root.register(self._choose_language_index)
        self.language_box.tk.call(
            "bind",
            listbox,
            "<FocusOut>",
            'if {"[' + keep + ']" == "break"} break',
        )
        self.language_box.tk.call(
            "bind",
            listbox,
            "<ButtonRelease-1>",
            "if {[llength [%W curselection]] == 1} {"
            + choose
            + " [lindex [%W curselection] 0]}",
        )
        press = self.root.register(self._on_language_list_y)
        self.language_box.tk.call("bind", listbox, "<ButtonPress-1>", press + " %y")

    def _keep_language_list_selection(self) -> str:
        return "break"

    def _on_language_list_y(self, y) -> None:
        try:
            point = int(float(y))
            chosen = int(self.language_box.tk.call(self._language_list_path(), "nearest", point))
        except (tk.TclError, TypeError, ValueError):
            return
        self._choose_language_index(chosen)

    def _choose_language_index(self, index) -> None:
        try:
            chosen = int(str(index).split()[0])
        except (TypeError, ValueError):
            return
        if chosen < 0 or chosen >= len(i18n.LANGUAGES):
            return
        code = i18n.LANGUAGES[chosen][0]
        try:
            if int(self.language_box.current()) != chosen:
                self.language_box.current(chosen)
        except (tk.TclError, TypeError, ValueError):
            if self.language_var.get() != i18n.label_for(code):
                self.language_var.set(i18n.label_for(code))
        self._commit_code(code)

    def _on_language_var(self, *_args) -> None:
        code = i18n.known_code(self.language_var.get())
        if code is None:
            return
        self._commit_code(code)

    def _on_language(self, _event=None) -> None:
        self._commit_visible_language()

    def _commit_visible_language(self) -> None:
        code = i18n.known_code(self.language_var.get())
        if code is None:
            try:
                if not self.language_box.winfo_exists():
                    return
                index = int(self.language_box.current())
            except (tk.TclError, TypeError, ValueError):
                return
            if not 0 <= index < len(i18n.LANGUAGES):
                return
            code = i18n.LANGUAGES[index][0]
        self._commit_code(code)

    def _commit_language(self) -> None:
        self._commit_visible_language()

    def _commit_code(self, code: str) -> None:
        code = i18n.normalize(code)
        if self._in_language_commit:
            self._queued_language = code
            return
        self._in_language_commit = True
        try:
            while True:
                if code == self._applied_code and code == self.config.get("language"):
                    notify.apply_popup_language(self.root, code, _font_family(code))
                else:
                    saved = True
                    if self.config.get("language") != code:
                        try:
                            self._write_settings(
                                str(self.config.get("sound_file") or ""),
                                bool(self.popup_var.get()),
                                code,
                            )
                        except OSError:
                            saved = False
                            self._unsaved_language = code
                            self.config["language"] = code
                    if self._applied_code != code:
                        if self._applied_code is not None:
                            self._hint_key = "language_saved" if saved else "save_failed"
                        self._apply_language()
                queued = self._queued_language
                self._queued_language = None
                if queued is None or queued == code:
                    break
                code = queued
        finally:
            self._in_language_commit = False

    def _sync_buttons(self) -> None:
        running = self.thread is not None and self.thread.is_alive()
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")

    def start(self) -> None:
        if self.thread is not None and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.tracker = monitor.Tracker(self.config, self._enqueue_alert)
        self.thread = threading.Thread(target=self._loop, name="doorbell-watch", daemon=True)
        self.thread.start()
        self._show_status_key("watching")
        self._sync_buttons()

    def stop(self) -> None:
        self.stop_event.set()
        thread = self.thread
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=3)
        self._show_status_key("stopped")
        self._sync_buttons()

    def close(self) -> None:
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        self.stop_event.set()
        try:
            if self._drain_after is not None:
                self.root.after_cancel(self._drain_after)
                self._drain_after = None
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _schedule_drain(self) -> None:
        try:
            self._drain_after = self.root.after(100, self._drain)
        except tk.TclError:
            self._drain_after = None

    def browse(self) -> None:
        lang = self._lang()
        selected = filedialog.askopenfilename(
            parent=self.root,
            title=i18n.text(lang, "file_dialog"),
            filetypes=[(i18n.text(lang, "wav_filter"), "*.wav")],
        )
        if not selected:
            return
        path = Path(selected)
        error = notify.validate_wav(path)
        if error:
            self._set_hint(error)
            return
        stored = _stored_sound(path)
        self._write_settings(stored, bool(self.popup_var.get()), self._lang())
        self.sound_var.set(stored)
        self._set_hint("sound_saved")

    def pick_window(self) -> None:
        """Perplexity 창 목록을 다른 스레드에서 읽고, 결과가 오면 선택 창을 연다."""
        if self._picking:
            return
        self._picking = True
        self._set_hint("pick_busy")
        config = dict(self.config)

        def work() -> None:
            rows: list[dict] = []
            try:
                if inspect_ui.init_uia():
                    rows = monitor.candidate_windows(config)
            except Exception:
                rows = []
            self.queue.put(("pick", rows))

        threading.Thread(target=work, name="doorbell-pick", daemon=True).start()

    def _open_pick_dialog(self, rows: list[dict]) -> None:
        self._picking = False
        lang = self._lang()
        if not rows:
            self._set_hint("pick_none")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title(i18n.text(lang, "pick_dialog_title"))
        dialog.transient(self.root)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=12)
        frame.grid(sticky="nsew")
        listbox = tk.Listbox(frame, width=56, height=min(max(len(rows), 3), 10), exportselection=False)
        listbox.grid(sticky="nsew")
        pinned = (self.config.get("pinned") or {}).get("hwnd")
        for index, row in enumerate(rows):
            title = row["title"] or i18n.text(lang, "pick_untitled")
            listbox.insert("end", f"{title}  ·  {row['hwnd_hex']}  ·  PID {row['pid']}")
            if row["hwnd"] == pinned:
                listbox.selection_set(index)

        def choose() -> None:
            selection = listbox.curselection()
            if len(selection) != 1:
                return
            self._apply_pinned(rows[selection[0]]["hwnd"])
            dialog.destroy()

        def automatic() -> None:
            self._apply_pinned(None)
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(sticky="e", pady=(10, 0))
        ttk.Button(buttons, text=i18n.text(lang, "pick_choose"), command=choose).pack(side="left")
        ttk.Button(buttons, text=i18n.text(lang, "pick_auto"), command=automatic).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text=i18n.text(lang, "popup_close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        listbox.bind("<Double-Button-1>", lambda _event: choose())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _apply_pinned(self, hwnd: int | None) -> None:
        with monitor.ALERT_LOCK:
            if hwnd is None:
                self.config.pop("pinned", None)
                pinned = None
            else:
                pinned = {"hwnd": int(hwnd), "pid": monitor.pid_of(int(hwnd))}
                self.config["pinned"] = pinned
        self._set_hint("pick_saved" if pinned else "pick_cleared")

    def preview(self) -> None:
        error = notify.play_wav(notify.resolve_sound_file(str(self.config.get("sound_file") or "")))
        self._set_hint(error or "preview_ok")

    def _save_popup(self) -> None:
        self._write_settings(str(self.config.get("sound_file") or ""), bool(self.popup_var.get()), self._lang())
        self._set_hint("popup_on" if self.popup_var.get() else "popup_off")


    def _popup_seconds(self) -> int:
        try:
            return max(0, min(3600, int(self.config.get("popup_seconds", 8))))
        except (TypeError, ValueError):
            return 8

    def _save_seconds(self) -> None:
        try:
            value = max(0, min(3600, int(str(self.seconds_var.get()).strip())))
        except ValueError:
            self.seconds_var.set(str(self._popup_seconds()))
            return
        self.seconds_var.set(str(value))
        if value == self._popup_seconds() and "popup_seconds" in self.config:
            return
        try:
            monitor.save_setting(self.path, "popup_seconds", value)
        except OSError:
            self._set_hint("save_failed")
            return
        with monitor.ALERT_LOCK:
            self.config["popup_seconds"] = value
        self._set_hint("setting_saved")


    def _save_flag(self, key: str, var: tk.BooleanVar) -> bool:
        value = bool(var.get())
        try:
            monitor.save_setting(self.path, key, value)
        except OSError:
            var.set(not value)
            self._set_hint("save_failed")
            return False
        with monitor.ALERT_LOCK:
            self.config[key] = value
        self._set_hint("setting_saved")
        return True

    def _save_autostart(self) -> None:
        value = bool(self.autostart_var.get())
        try:
            autostart.set_enabled(value)
        except OSError:
            self.autostart_var.set(not value)
            self._set_hint("autostart_failed")
            return
        self._set_hint("setting_saved")

    def _save_tray(self) -> None:
        if self.tray_var.get() and not tray.available():
            self.tray_var.set(False)
            self._set_hint("tray_missing")
            return
        self._save_flag("start_minimized", self.tray_var)

    def _hide_to_tray(self) -> bool:
        if self._tray is None:
            if not tray.available():
                self._set_hint("tray_missing")
                return False
            self._tray = tray.Tray(
                on_show=lambda: self.queue.put(("tray", "show")),
                on_quit=lambda: self.queue.put(("tray", "quit")),
                label=lambda key: i18n.text(self._lang(), key),
            )
            self._tray.start()
        self.root.withdraw()
        return True

    def _show_from_tray(self) -> None:
        self.root.deiconify()
        self.root.lift()

    def _on_close_button(self) -> None:
        if self.config.get("start_minimized") and self._hide_to_tray():
            return
        self.close()


    def _write_settings(self, sound_file: str, popup_enabled: bool, language: str | None = None) -> None:
        chosen = self._lang() if language is None else i18n.normalize(language)
        try:
            self._persist_settings(sound_file, popup_enabled, chosen)
        except OSError:
            relocated = paths.writable_config_path(self.path)
            if relocated.resolve() == Path(self.path).resolve():
                raise
            self.path = relocated
            self._persist_settings(sound_file, popup_enabled, chosen)

    def _persist_settings(self, sound_file: str, popup_enabled: bool, language: str) -> None:
        with monitor.ALERT_LOCK:
            monitor.save_alert_settings(self.path, sound_file, popup_enabled, language)
            self.config["sound_file"] = sound_file
            self.config["popup_enabled"] = popup_enabled
            self.config["language"] = language
            self._unsaved_language = None

    def _enqueue_alert(self, token: str) -> None:
        with monitor.ALERT_LOCK:
            popup = bool(self.config.get("popup_enabled"))
            current = str(self.config.get("sound_file") or token)
            language = str(self.config.get("language") or "ko")
            title = self._thread_title if self.config.get("show_thread_title", True) is not False else ""
        self.queue.put(("alert", current, popup, language, title))

    def _loop(self) -> None:
        if not inspect_ui.init_uia():
            self.queue.put(("status_key", "uia_failed"))
            return
        cached = None
        seen = None
        while not self.stop_event.is_set():
            started = time.monotonic()
            try:
                with monitor.ALERT_LOCK:
                    monitor.refresh_alert_settings(self.path, self.config)
                    if self._unsaved_language:
                        self.config["language"] = self._unsaved_language
                pinned = monitor.pinned_hwnd(self.config)
                obs, _ = monitor.follow_window(self.config, pinned, None, monitor.select_window)
            except Exception:
                obs = {"status": "read_failed", "buttons": [], "window": {}}
            tracker = self.tracker
            if tracker is None:
                return
            result = tracker.update(obs, started)
            hwnd = (obs.get("window") or {}).get("hwnd")
            if hwnd:
                self._last_hwnd = int(hwnd)
            iconic = bool((obs.get("window") or {}).get("is_iconic"))
            if "generating" in result["events"] and hwnd:
                show_title = self.config.get("show_thread_title", True) is not False
                self._thread_title = _thread_title(hwnd) if show_title else ""
            rebound = False
            if obs.get("status") == "ok" and not iconic:
                if seen not in (None, hwnd) and hwnd:
                    rebound = True
                seen = hwnd
            elif obs.get("status") in {"window_missing", "ambiguous_window"}:
                seen = None
            self.queue.put(("status", obs, result, rebound))
            remaining = float(self.config.get("poll_interval_sec") or 0.5) - (time.monotonic() - started)
            deadline = time.monotonic() + max(0.0, remaining)
            while time.monotonic() < deadline:
                if self.stop_event.is_set():
                    return
                time.sleep(0.05)

    def _drain(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "status":
                    _kind, obs, result, rebound = item
                    self._show_observation(obs, result, bool(rebound))
                elif kind == "status_key":
                    self._show_status_key(str(item[1]))
                elif kind == "pick":
                    self._open_pick_dialog(item[1])
                elif kind == "alert":
                    _token, sound_file, popup, language, title = item
                    error = notify.play_wav(notify.resolve_sound_file(sound_file))
                    if popup:
                        try:
                            focus = self._last_hwnd if self.config.get("focus_on_close") else 0
                            notify.open_popup(
                                self.root,
                                auto_close_ms=self._popup_seconds() * 1000,
                                language=language,
                                font_family=_font_family(language),
                                thread_title=title,
                                focus_hwnd=focus,
                            )
                        except tk.TclError:
                            error = error or "popup_failed"
                    self._set_hint(error or "alert_sent")
                elif kind == "tray":
                    if item[1] == "show":
                        self._show_from_tray()
                    else:
                        self.close()
                        return
        except queue.Empty:
            pass
        self._schedule_drain()


def _stored_sound(path: Path) -> str:
    try:
        relative = path.resolve().relative_to(paths.install_dir().resolve())
    except ValueError:
        return str(path.resolve())
    return str(relative)


def _popup_texts(widget) -> list[str]:
    texts: list[str] = []

    def walk(child) -> None:
        try:
            text = str(child.cget("text"))
        except tk.TclError:
            text = ""
        if text:
            texts.append(text)
        for grandchild in child.winfo_children():
            walk(grandchild)

    walk(widget)
    return texts


def _locked_config_language_check() -> list[str]:
    """exe 옆 설정에 쓸 수 없어도 언어와 팝업은 바뀌고, 그 내용은 다른 파일에 남는다."""
    import json
    import os
    import shutil
    import stat
    import tempfile

    problems: list[str] = []

    def check(name: str, actual, expected) -> None:
        if actual != expected:
            problems.append(f"{name}: {actual!r} != {expected!r}")

    real_path = paths.install_dir() / "config.json"
    folder = Path(tempfile.mkdtemp(prefix="doorbell-locked-"))
    home = folder / "settings"
    locked = folder / "install" / "config.json"
    locked.parent.mkdir()
    shutil.copy(real_path, locked)
    os.chmod(locked, stat.S_IREAD)
    previous = os.environ.get("DOORBELL_CONFIG_DIR")
    os.environ["DOORBELL_CONFIG_DIR"] = str(home)
    import sys

    sys.frozen = True
    try:
        frozen = paths.user_config_path()
        check("frozen-ignores-env", home.name in str(frozen), False)
        check("frozen-folder", frozen.parent.name, "PerplexityDoorBell")
    finally:
        delattr(sys, "frozen")
    app = None
    try:
        check("locked-unwritable", paths.can_update_file(locked), False)
        try:
            link = folder / "config-link.json"
            os.symlink(locked, link)
            check("symlink-unwritable", paths.can_update_file(link), False)
        except OSError:
            pass
        app = App(auto_start=False, config_path=locked)
        app.root.withdraw()
        app.root.update()
        check("uses-writable-copy", app.path.resolve(), (home / "config.json").resolve())
        popup = notify.open_popup(app.root, auto_close_ms=0, language="ko")
        app.root.update()
        app.language_var.set("日本語")
        app.root.update()
        check("locked-title", app.root.title(), f"{i18n.text('ja', 'app_title')} {paths.APP_VERSION}")
        check("locked-start", app.start_button.cget("text"), i18n.text("ja", "start"))
        check("locked-hint", app.hint_var.get(), i18n.text("ja", "language_saved"))
        check("locked-popup", popup.title(), i18n.text("ja", "popup_title"))
        check("locked-close", i18n.text("ja", "popup_close") in _popup_texts(popup), True)
        saved = json.loads(app.path.read_text(encoding="utf-8"))
        check("locked-saved", saved.get("language"), "ja")
        original = json.loads(locked.read_text(encoding="utf-8"))
        check("locked-original", original.get("language"), "ko")
    finally:
        if app is not None:
            app.close()
        if previous is None:
            os.environ.pop("DOORBELL_CONFIG_DIR", None)
        else:
            os.environ["DOORBELL_CONFIG_DIR"] = previous
        try:
            os.chmod(locked, stat.S_IWRITE)
        except OSError:
            pass
        shutil.rmtree(folder, ignore_errors=True)
    return problems


def language_switch_self_test() -> int:
    """표시 언어가 바뀌면 본 창과 이미 떠 있는 팝업이 같이 바뀌는지 확인한다."""
    import json
    import shutil
    import tempfile

    problems: list[str] = []

    def check(name: str, actual, expected) -> None:
        if actual != expected:
            problems.append(f"{name}: {actual!r} != {expected!r}")

    check("known-en", i18n.known_code("English"), "en")
    check("known-zh", i18n.known_code("中文"), "zh")
    check("known-ja", i18n.known_code("日本語"), "ja")
    check("known-ko", i18n.known_code("한국어"), "ko")
    check("known-unknown", i18n.known_code("not-a-language"), None)
    check("unknown-label-stays-korean-code", i18n.code_from_label("not-a-language"), "ko")

    real_path = paths.install_dir() / "config.json"
    real_before = real_path.read_bytes()
    folder = Path(tempfile.mkdtemp(prefix="doorbell-lang-"))
    config_path = folder / "config.json"
    shutil.copy(real_path, config_path)
    app = App(auto_start=False, config_path=config_path)
    try:
        app.root.withdraw()
        app.root.update()
        check("boot-title", app.root.title(), f"{i18n.text('ko', 'app_title')} {paths.APP_VERSION}")
        check("boot-start", app.start_button.cget("text"), i18n.text("ko", "start"))
        check("boot-hint", app.hint_var.get(), i18n.text("ko", "hint_saved"))
        check("boot-config", app.config.get("language"), "ko")

        popup = notify.open_popup(app.root, auto_close_ms=0, language="ko")
        app.root.update()

        def expect_ui(code: str, hint_key: str, same_popup) -> None:
            check(f"{code}-title", app.root.title(), f"{i18n.text(code, 'app_title')} {paths.APP_VERSION}")
            check(f"{code}-heading", app.title_label.cget("text"), i18n.text(code, "app_title"))
            check(f"{code}-intro", app.intro_label.cget("text"), i18n.text(code, "intro"))
            check(f"{code}-language", app.language_heading.cget("text"), i18n.text(code, "language_heading"))
            check(f"{code}-status-heading", app.status_heading.cget("text"), i18n.text(code, "status_heading"))
            check(f"{code}-sound-heading", app.sound_heading.cget("text"), i18n.text(code, "sound_heading"))
            check(f"{code}-status", app.status_var.get(), i18n.text(code, "preparing"))
            check(f"{code}-start", app.start_button.cget("text"), i18n.text(code, "start"))
            check(f"{code}-stop", app.stop_button.cget("text"), i18n.text(code, "stop"))
            check(f"{code}-browse", app.browse_button.cget("text"), i18n.text(code, "browse"))
            check(f"{code}-preview", app.preview_button.cget("text"), i18n.text(code, "preview"))
            check(f"{code}-check", app.popup_check.cget("text"), i18n.text(code, "popup_check"))
            check(f"{code}-hint", app.hint_var.get(), i18n.text(code, hint_key))
            check(f"{code}-config", app.config.get("language"), code)
            saved = json.loads(config_path.read_text(encoding="utf-8"))
            check(f"{code}-file", saved.get("language"), code)
            check(f"{code}-sound", saved.get("sound_file"), "sounds/done.wav")
            check(f"{code}-popup-flag", saved.get("popup_enabled"), True)
            check(f"{code}-window", (saved.get("window") or {}).get("process_exe"), "Perplexity.exe")
            if same_popup is not None:
                check(f"{code}-popup-alive", bool(same_popup.winfo_exists()), True)
                check(f"{code}-popup-title", same_popup.title(), i18n.text(code, "popup_title"))
                texts = _popup_texts(same_popup)
                check(f"{code}-popup-message", i18n.text(code, "popup_message") in texts, True)
                check(f"{code}-popup-detail", i18n.text(code, "popup_detail") in texts, True)
                check(f"{code}-popup-close", i18n.text(code, "popup_close") in texts, True)

        app.language_var.set("English")
        app.root.update()
        expect_ui("en", "language_saved", popup)
        app.language_var.set("中文")
        app.root.update()
        expect_ui("zh", "language_saved", popup)
        app.language_var.set("日本語")
        app.root.update()
        expect_ui("ja", "language_saved", popup)
        app.language_var.set("한국어")
        app.root.update()
        expect_ui("ko", "language_saved", popup)

        app.root.deiconify()
        app.root.geometry("520x470+60+60")
        app.root.update()
        box = app.language_box
        popdown = box.tk.call("ttk::combobox::PopdownWindow", box)
        listbox = f"{popdown}.f.l"

        def item_point(index: int):
            box.tk.call("ttk::combobox::Post", box)
            app.root.update()
            raw = box.tk.call(listbox, "bbox", index)
            if not raw:
                return None
            if isinstance(raw, str):
                parts = [int(part) for part in raw.split()]
            else:
                parts = [int(part) for part in raw]
            if len(parts) != 4:
                return None
            return parts[0] + 2, parts[1] + max(parts[3] // 2, 1)

        def click_item(index: int, release: bool) -> None:
            point = item_point(index)
            if point is None:
                problems.append(f"list-bbox-{index}-missing")
                return
            x, y = point
            app.root.tk.call("event", "generate", listbox, "<ButtonPress-1>", "-x", x, "-y", y)
            if release:
                app.root.tk.call("event", "generate", listbox, "<ButtonRelease-1>", "-x", x, "-y", y)
            else:
                app.root.tk.call("event", "generate", listbox, "<FocusOut>")
            app.root.update()

        click_item(1, False)
        if not any(item.startswith("list-bbox-1") for item in problems):
            expect_ui("en", "language_saved", popup)
        click_item(3, True)
        if not any(item.startswith("list-bbox-3") for item in problems):
            expect_ui("ja", "language_saved", popup)

        app.language_var.set("not-a-language")
        app.root.update()
        check("garbage-keeps-language", app.config.get("language"), "ja")
        check("garbage-keeps-title", app.root.title(), f"{i18n.text('ja', 'app_title')} {paths.APP_VERSION}")
        check("garbage-keeps-popup", popup.title(), i18n.text("ja", "popup_title"))

        later = notify.open_popup(app.root, auto_close_ms=0, language=app._lang(), font_family=_font_family(app._lang()))
        app.root.update()
        check("later-popup-title", later.title(), i18n.text("ja", "popup_title"))
        later_texts = _popup_texts(later)
        check("later-popup-message", i18n.text("ja", "popup_message") in later_texts, True)
        check("later-popup-close", i18n.text("ja", "popup_close") in later_texts, True)
        check("real-config-unchanged", real_path.read_bytes(), real_before)
    finally:
        app.close()
        shutil.rmtree(folder, ignore_errors=True)

    problems.extend(_locked_config_language_check())

    if problems:
        print("language-check 실패: " + "; ".join(problems))
        return 1
    print("language-check 통과")
    return 0


def run_check() -> int:
    app = App(auto_start=True)
    found: dict = {}

    def grab() -> None:
        texts: list[str] = []

        def walk(widget) -> None:
            try:
                text = str(widget.cget("text"))
            except tk.TclError:
                text = ""
            if text:
                texts.append(text)
            for child in widget.winfo_children():
                walk(child)

        walk(app.root)
        found["widgets"] = texts
        found["language"] = app.language_var.get()
        print("WIDGETS " + " | ".join(texts))
        print("LANGUAGE " + found["language"])

    def finish() -> None:
        found["status"] = app.status_var.get()
        print("STATUS " + found["status"])
        app.stop_event.set()
        if app.thread is not None:
            app.thread.join(timeout=5)
        app.close()

    app.root.after(400, grab)
    app.root.after(30000, finish)
    app.root.mainloop()
    widgets = " ".join(found.get("widgets") or [])
    status = found.get("status") or ""
    recognized = (
        "찾지 못했다" in status
        or "대기" in status
        or "생성 중" in status
        or "가려" in status
        or "최소화" in status
        or "읽지 못했다" in status
        or "둘 이상" in status
    )
    if "들어보기" not in widgets or "끝났을 때 팝업" not in widgets or found.get("language") != "한국어" or not recognized:
        print("CHECK FAIL")
        return 1
    print("CHECK OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except Exception:
        log = paths.install_dir() / "doorbell-error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        raise


def _main(argv: list[str] | None = None) -> int:
    inspect_ui.configure_stdio()
    parser = argparse.ArgumentParser(description="Perplexity 완료 알림")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--language-check", action="store_true")
    args = parser.parse_args(argv)
    if args.language_check:
        return language_switch_self_test()
    if args.check:
        return run_check()
    if already_running():
        root = tk.Tk()
        root.withdraw()
        language = "ko"
        try:
            paths.ensure_install_files()
            language = monitor.load_config(monitor.CONFIG_PATH).get("language") or "ko"
        except (OSError, ValueError):
            language = "ko"
        messagebox.showinfo(i18n.text(language, "app_title"), i18n.text(language, "already_running"))
        root.destroy()
        return 0
    app = App(auto_start=True)
    app.root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
