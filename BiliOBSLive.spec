# -*- mode: python ; coding: utf-8 -*-
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(SPECPATH)
ASSETS = os.path.join(ROOT, "assets")
VERSION_FILE = os.path.join(ROOT, "packaging", "windows", "version_info.txt")

datas = [
    (os.path.join(ASSETS, "app.ico"), "assets"),
    (os.path.join(ASSETS, "achievement_unlock.wav"), "assets"),
]
datas += collect_data_files("certifi")
datas += collect_data_files("sounddevice")

binaries = collect_dynamic_libs("brotli")
binaries += collect_dynamic_libs("sounddevice")

hiddenimports = [
    "bili_obs",
    "bili_obs.app",
    "bili_obs.danmaku.api",
    "bili_obs.danmaku.engine",
    "bili_obs.danmaku.packet",
    "bili_obs.danmaku.parser",
    "bili_obs.danmaku.wbi",
    "bili_obs.ui.overlay.hotkey",
    "websockets",
    "websockets.asyncio",
    "websockets.asyncio.client",
    "obsws_python",
    "obsws_python.reqs",
    "obsws_python.events",
    "brotli",
    "certifi",
    "numpy",
    "sounddevice",
    "_sounddevice_data",
    "cffi",
    "_cffi_backend",
]

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtQml",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSerialPort",
    "PySide6.QtWebSockets",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSpatialAudio",
    "PySide6.QtStateMachine",
    "PySide6.QtTextToSpeech",
    "tkinter",
    "unittest",
    "pytest",
]

a = Analysis(
    ["main.py"],
    pathex=[os.path.join(ROOT, "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

# PyInstaller's PySide6 hook copies every Qt DLL, even when the matching
# Python module is excluded. Drop the large unused Qt libraries explicitly.
EXCLUDED_BINARY_MARKERS = (
    "Qt6Quick",
    "Qt6Qml",
    "Qt6Pdf",
    "Qt6Multimedia",
    "Qt6Charts",
    "Qt6DataVisualization",
    "Qt6VirtualKeyboard",
    "Qt6WebEngine",
    "Qt6WebChannel",
    "Qt6WebSockets",
    "QtQuick.pyd",
    "QtQml.pyd",
    "QtPdf.pyd",
    "QtMultimedia.pyd",
    "QtCharts.pyd",
    "QtDataVisualization.pyd",
    "QtVirtualKeyboard.pyd",
)
a.binaries = [
    entry
    for entry in a.binaries
    if not any(marker.lower() in entry[0].replace("/", "\\").lower() for marker in EXCLUDED_BINARY_MARKERS)
    and not any(
        token in entry[0].replace("/", "\\").lower()
        for token in ("msvcp140", "vcruntime140")
    )
]
a.datas = [
    entry
    for entry in a.datas
    if "translations\\qtquick" not in entry[0].replace("/", "\\").lower()
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BiliOBSLive",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(ASSETS, "app.ico"),
    version=VERSION_FILE,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BiliOBSLive",
)
