"""The app window: a frameless Qt window hosting the web UI (web/dist), the bridge
the UI talks to over QWebChannel, and the tray icon."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QFile, QIODevice, QObject, QRectF, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget

import config
from config import APP_NAME, APP_VERSION, PRESETS, ConfigStore
from core import win32
from ui.robrun_controller import Phase, RobRunController, Snapshot
from ui.valorant_controller import ValorantController

log = logging.getLogger(__name__)

WIN_W, WIN_H = 1180, 720
_BG = "#1B1E22"

GAMES = {
    "robrun": {"name": "Rob-Run", "exeHint": "ROB RUN.exe", "features": {"autoApply": True, "liveSwitch": True}},
    "valorant": {"name": "Valorant", "exeHint": "RiotClientServices.exe",
                 "features": {"autoApply": False, "liveSwitch": False}},
}


def _base() -> Path:
    """Bundled files; works from source and from the PyInstaller one-file build."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def asset(name: str) -> Path:
    return _base() / "assets" / name


_icon_cache: dict[bool, QIcon] = {}


def app_icon(active: bool = False) -> QIcon:
    """App icon; while 4:3 is on somewhere a brass dot is added (tray, taskbar)."""
    if active in _icon_cache:
        return _icon_cache[active]
    base = QPixmap(str(asset("icon.png")))
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pm = base.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if active:
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            d = max(6.0, size * 0.36)
            p.setPen(QPen(QColor(_BG), max(1.0, size * 0.06)))
            p.setBrush(QColor("#D39A3A"))
            p.drawEllipse(QRectF(size - d, size - d, d, d).adjusted(0.5, 0.5, -0.5, -0.5))
            p.end()
        icon.addPixmap(pm)
    _icon_cache[active] = icon
    return icon


# --- logging bridge -------------------------------------------------------------------------------
class QtLogBridge(QObject):
    """Forwards log records to the UI's log drawer; Qt queues the signal across threads."""
    line = Signal(str)

    def __init__(self):
        super().__init__()
        self.handler = _BridgeHandler(self)
        self.handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%H:%M:%S"))


class _BridgeHandler(logging.Handler):
    def __init__(self, bridge: QtLogBridge):
        super().__init__()
        self.bridge = bridge

    def emit(self, record):
        try:
            self.bridge.line.emit(self.format(record))
        except RuntimeError:  # bridge already destroyed during shutdown
            pass


# --- bridge to the web UI ----------------------------------------------------------------------------
class Bridge(QObject):
    """Everything the web UI can call. All values cross as JSON strings."""
    stateChanged = Signal(str)
    logLine = Signal(str)

    def __init__(self, window: "MainWindow", store: ConfigStore, controllers: dict):
        super().__init__()
        self.window = window
        self.store = store
        self.controllers = controllers
        self.snapshots: dict[str, Snapshot] = {}
        for gid, c in controllers.items():
            c.state_changed.connect(lambda s, gid=gid: self._on_snapshot(gid, s))

    def _on_snapshot(self, gid: str, s: Snapshot):
        if self.snapshots.get(gid) != s:
            self.snapshots[gid] = s
            self.stateChanged.emit(self.state())

    @Slot(result=str)
    def state(self) -> str:
        st = self.store.settings
        games = []
        for gid, meta in GAMES.items():
            s = self.snapshots.get(gid)
            g = self.store.game(gid)
            games.append({
                "id": gid, **meta,
                "snapshot": s.to_dict() if s else None,
                "options": {"stretch": g.stretch, "width": g.width, "height": g.height, "autoApply": g.auto_apply},
            })
        return json.dumps({
            "version": APP_VERSION, "lastGame": st.last_game,
            "app": {"autostart": config.autostart_enabled(), "minimizeToTray": st.minimize_to_tray},
            "presets": PRESETS, "games": games,
        }, ensure_ascii=False)

    @Slot(str)
    def selectGame(self, gid: str):  # noqa: N802 - JS naming
        self.store.update(last_game=gid if gid in GAMES else "")

    @Slot(str)
    def toggle(self, gid: str):
        if gid in self.controllers:
            self.controllers[gid].toggle()

    @Slot(str, str, str)
    def setOption(self, gid: str, key: str, value_json: str):  # noqa: N802
        c = self.controllers.get(gid)
        if not c:
            return
        value = json.loads(value_json)
        if key == "stretch":
            c.set_stretch(bool(value))
        elif key == "autoApply":
            c.set_auto_apply(bool(value))
        elif key == "resolution":
            c.set_resolution(int(value[0]), int(value[1]))
        self.stateChanged.emit(self.state())

    @Slot(str, str)
    def setAppOption(self, key: str, value_json: str):  # noqa: N802
        value = bool(json.loads(value_json))
        if key == "autostart":
            try:
                config.set_autostart(value)
                self.store.update(launch_with_windows=value)
            except OSError as e:
                log.error("Autostart change failed: %s", e)
        elif key == "minimizeToTray":
            self.store.update(minimize_to_tray=value)
        self.stateChanged.emit(self.state())

    @Slot(str)
    def browse(self, gid: str):
        c = self.controllers.get(gid)
        if not c:
            return
        hint = GAMES[gid]["exeHint"]
        path, _ = QFileDialog.getOpenFileName(self.window, f"Где лежит {hint}?", "", f"{hint} (*.exe)")
        if path:
            c.set_game_exe(path)
        self.stateChanged.emit(self.state())

    @Slot(str, result=bool)
    def autoDetect(self, gid: str) -> bool:  # noqa: N802
        c = self.controllers.get(gid)
        ok = bool(c and c.auto_detect())
        self.stateChanged.emit(self.state())
        return ok

    @Slot(str)
    def windowAction(self, action: str):  # noqa: N802
        w = self.window
        if action == "minimize":
            w.showMinimized()
        elif action == "close":
            w.close()
        elif action == "drag":
            handle = w.windowHandle()
            if handle:
                handle.startSystemMove()

    @Slot(str)
    def openLink(self, url: str):  # noqa: N802
        if url.startswith("https://t.me/"):
            QDesktopServices.openUrl(QUrl(url))


class _Page(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802
        log.debug("js: %s (%s:%d)", message, source, line)

    def acceptNavigationRequest(self, url, nav_type, is_main):  # noqa: N802
        # The UI is a single local page; links go to the browser instead.
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)
            return False
        return True


def _channel_script() -> QWebEngineScript:
    f = QFile(":/qtwebchannel/qwebchannel.js")
    f.open(QIODevice.ReadOnly)
    src = bytes(f.readAll()).decode()
    f.close()
    script = QWebEngineScript()
    script.setSourceCode(src)
    script.setName("qwebchannel.js")
    script.setInjectionPoint(QWebEngineScript.DocumentCreation)
    script.setWorldId(QWebEngineScript.MainWorld)
    script.setRunsOnSubFrames(False)
    return script


class MainWindow(QWidget):
    def __init__(self, store: ConfigStore, log_bridge: QtLogBridge):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Window)
        self.store = store
        self._quitting = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setFixedSize(WIN_W, WIN_H)
        self.setStyleSheet(f"background: {_BG};")

        self.controllers = {"robrun": RobRunController(store), "valorant": ValorantController(store)}
        for c in self.controllers.values():
            c.startup_recovery()
            c.notify.connect(self._notify)
            c.state_changed.connect(self._update_tray)

        self.view = QWebEngineView(self)
        page = _Page(self.view)
        page.setBackgroundColor(QColor(_BG))
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        page.settings().setAttribute(QWebEngineSettings.ShowScrollBars, False)
        page.scripts().insert(_channel_script())
        self.view.setPage(page)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)

        self.bridge = Bridge(self, store, self.controllers)
        log_bridge.line.connect(self.bridge.logLine)
        self.channel = QWebChannel(page)
        self.channel.registerObject("bridge", self.bridge)
        page.setWebChannel(self.channel)
        self.view.load(QUrl.fromLocalFile(str(_base() / "web" / "dist" / "index.html")))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)

        self._build_tray()

    def showEvent(self, e):
        super().showEvent(e)
        win32.style_dark_frame(int(self.winId()))

    # -- tray ---------------------------------------------------------------------------------------------
    def _build_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction("Открыть", self.bring_to_front)
        menu.addSeparator()
        self.tray_actions: dict[str, QAction] = {}
        for gid, c in self.controllers.items():
            a = QAction(f"{GAMES[gid]['name']}: включить 4:3", menu)
            a.triggered.connect(c.toggle)
            menu.addAction(a)
            self.tray_actions[gid] = a
        menu.addSeparator()
        menu.addAction("Выход", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self.bring_to_front() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()
        self._tray_active = None

    def _update_tray(self, _s: Snapshot):
        active = False
        for gid, c in self.controllers.items():
            on = c.phase in (Phase.ACTIVE, Phase.LAUNCHING)
            active |= c.phase == Phase.ACTIVE
            self.tray_actions[gid].setText(f"{GAMES[gid]['name']}: {'выключить' if on else 'включить'} 4:3")
            self.tray_actions[gid].setEnabled(c.phase in (Phase.IDLE, Phase.ACTIVE, Phase.LAUNCHING))
        if active != self._tray_active:
            self._tray_active = active
            self.tray.setIcon(app_icon(active))
            self.setWindowIcon(app_icon(active))
            self.tray.setToolTip(f"{APP_NAME} — 4:3 {'включён' if active else 'выключен'}")

    def _notify(self, title: str, text: str, kind: str):
        if self.isActiveWindow():
            return  # the UI already shows it
        icon = {"error": QSystemTrayIcon.Critical, "warn": QSystemTrayIcon.Warning}.get(
            kind, QSystemTrayIcon.Information)
        self.tray.showMessage(title, text, icon, 4000)

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # -- closing ------------------------------------------------------------------------------------------
    def closeEvent(self, e):
        if not self._quitting and self.store.settings.minimize_to_tray and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore()
            self.hide()
            if not self.store.settings.tray_hint_shown:
                self.tray.showMessage(APP_NAME, "Работаю в трее. Выйти — правой кнопкой по значку.",
                                      QSystemTrayIcon.Information, 4000)
                self.store.update(tray_hint_shown=True)
            return
        self.quit()
        e.accept()

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        self.hide()
        for c in self.controllers.values():
            c.shutdown()
        self.tray.hide()
        QApplication.quit()
