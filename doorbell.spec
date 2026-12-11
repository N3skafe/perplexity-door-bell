# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [("config.json", "."), ("sounds/done.wav", "sounds")]
binaries = []
hiddenimports = ["i18n", "paths", "notify", "monitor", "inspect_ui", "autostart", "tray", "pystray._win32"]

for package in ("comtypes", "pywinauto"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += [m for m in package_hidden if not m.startswith("comtypes.gen")]

datas = [d for d in datas if "comtypes" + "/gen" not in d[0].replace("\\", "/")
         and "comtypes" + "\\gen" not in d[0]]

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PerplexityDoorBell",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    version="version_info.txt",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
