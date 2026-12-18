"""Valorant profile: patch the config, switch the display mode, launch, put it all back."""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot

from config import ConfigStore, PRESETS
from core import valorant, win32
from ui.robrun_controller import Phase, Snapshot, _aspect_name

log = logging.getLogger(__name__)

LAUNCH_TIMEOUT_S = 300


class _Watcher(QObject):
    changed = Signal(object)    # (pid, hwnd) | None

    def __init__(self):
        super().__init__()
        self._last = None

    @Slot()
    def start(self):
        self._timer = QTimer(self, interval=1000, timeout=self.poll)
        self._timer.start()
        self.poll()

    @Slot()
    def poll(self):
        try:
            cur = valorant.is_running()
        except Exception:  # noqa: BLE001
            log.exception("Valorant process scan failed")
            return
        if cur != self._last:
            self._last = cur
            self.changed.emit(cur)


class ValorantController(QObject):
    GAME_ID = "valorant"
    state_changed = Signal(object)
    notify = Signal(str, str, str)

    def __init__(self, store: ConfigStore):
        super().__init__()
        self.store = store
        self.cfg = store.game(self.GAME_ID)
        self.install = valorant.find_install(self.cfg.exe)
        self.game: tuple[int, int | None] | None = None
        self.phase = Phase.IDLE
        self.message, self.message_kind = "", "info"
        self._launch_started = 0.0
        if self.install.found:
            log.info("Riot Client: %s, Valorant: %s", self.install.riot_client, self.install.game_folder)
        else:
            log.warning("Riot Client not found")

        self._thread = QThread(self)
        self._watcher = _Watcher()
        self._watcher.moveToThread(self._thread)
        self._thread.started.connect(self._watcher.start)
        self._watcher.changed.connect(self._on_game_changed)
        self._thread.start()
        self._timer = QTimer(self, interval=1000, timeout=self._tick)
        self._timer.start()

    # -- helpers -------------------------------------------------------------------------
    def _update(self, **changes):
        self.store.update_game(self.GAME_ID, **changes)

    def _set_message(self, text: str, kind: str = "info"):
        self.message, self.message_kind = text, kind
        if text:
            (log.error if kind == "error" else log.warning if kind == "warn" else log.info)(text)
        self._refresh()

    # -- actions -----------------------------------------------------------------------------
    @Slot()
    def toggle(self):
        if self.phase in (Phase.ACTIVE, Phase.LAUNCHING):
            self.disable()
        elif self.phase == Phase.IDLE:
            self.enable()

    def enable(self):
        if self.game:
            self._set_message("Закрой Valorant и жми ещё раз: 4:3 ставится до запуска игры.", "warn")
            return
        w, h = self.cfg.width, self.cfg.height
        self.phase = Phase.APPLYING
        self._refresh()
        try:
            originals = valorant.patch_configs(w, h)
            self._update(restore={"configs": originals, "device": ""})
            device = valorant.switch_display(w, h, self.cfg.stretch)
            self._update(restore={"configs": originals, "device": device})
        except valorant.ValorantError as e:
            self._put_back()
            self.phase = Phase.IDLE
            self._set_message(str(e), "error")
            self.notify.emit("Не удалось включить 4:3", str(e), "error")
            return
        try:
            valorant.launch(self.install)
        except (valorant.ValorantError, OSError) as e:
            log.error("Launch failed: %s", e)
            self.phase = Phase.ACTIVE
            self._set_message("4:3 готов. Запусти Valorant сам — Riot Client не открылся.", "warn")
            return
        self.phase = Phase.LAUNCHING
        self._launch_started = time.monotonic()
        self._set_message(f"Экран в {w}×{h}. Запускаем Valorant…")

    def disable(self):
        self.phase = Phase.RESTORING
        self._refresh()
        self._put_back()
        self.phase = Phase.IDLE
        if self.game:
            self._set_message("Экран вернули. Настройки игры вернём, когда закроешь Valorant.", "ok")
        else:
            self._set_message("Всё вернули как было.", "ok")
        self.notify.emit("4:3 выключен", "Valorant снова в обычном режиме.", "info")

    def _put_back(self):
        """Display mode now; config files only once the game is gone (it rewrites them on exit)."""
        r = self.cfg.restore
        if not r:
            return
        if r.get("device") is not None:
            valorant.reset_display(r.get("device", ""))
            r = {**r, "device": None}
        if not self.game:
            n = valorant.restore_configs(r.get("configs", {}))
            log.info("Restored %d Valorant config file(s)", n)
            r = None
        self._update(restore=r)

    # -- settings ------------------------------------------------------------------------------
    def set_game_exe(self, path: str):
        self._update(exe=path)
        self.install = valorant.find_install(path)
        self._refresh()

    def auto_detect(self) -> bool:
        self.set_game_exe("")
        return self.install.found

    def set_stretch(self, on: bool):
        self._update(stretch=on)

    def set_auto_apply(self, on: bool):
        self._update(auto_apply=on)

    def set_resolution(self, width: int, height: int) -> bool:
        if self.phase != Phase.IDLE or (width, height) not in PRESETS:
            return False
        self._update(width=width, height=height)
        self._refresh()
        return True

    # -- game events ----------------------------------------------------------------------------
    @Slot(object)
    def _on_game_changed(self, game):
        prev, self.game = self.game, game
        if game and not prev:
            log.info("Valorant started (pid %d)", game[0])
            if self.phase == Phase.LAUNCHING:
                self.phase = Phase.ACTIVE
                self._set_message(f"Готово. Valorant в {self.cfg.width}×{self.cfg.height}.", "ok")
                self.notify.emit("4:3 включён", "Valorant запущен в 4:3.", "ok")
        if prev and not game:
            log.info("Valorant exited")
            was_on = self.phase in (Phase.ACTIVE, Phase.LAUNCHING)
            self._put_back()
            self.phase = Phase.IDLE
            if was_on or self.cfg.restore is None:
                self._set_message("Игра закрыта — экран и настройки вернули.", "ok")
        self._refresh()

    def startup_recovery(self):
        if self.cfg.restore and not valorant.is_running():
            log.info("Finishing a Valorant restore left from a previous session")
            self._put_back()

    @Slot()
    def _tick(self):
        if self.phase == Phase.LAUNCHING and not self.game \
                and time.monotonic() - self._launch_started > LAUNCH_TIMEOUT_S:
            self._put_back()
            self.phase = Phase.IDLE
            self._set_message("Valorant так и не запустился — всё вернули. Попробуй ещё раз.", "error")
        self._refresh()

    def _refresh(self):
        mon = win32.primary_monitor()
        cur = win32.current_display_mode(mon.device)
        desk = win32.desktop_display_mode(mon.device)
        desktop = f"{desk.width}×{desk.height}" if desk else "—"
        if desk and desk.frequency > 1:
            desktop += f"  @ {desk.frequency} Hz"
        running = bool(self.game)
        game_res, aspect = "—", "—"
        if running and cur:
            game_res, aspect = f"{cur.width}×{cur.height}", _aspect_name(cur.width, cur.height)
        self.state_changed.emit(Snapshot(
            phase=self.phase, running=running, booting=bool(self.game and not self.game[1]),
            desktop=desktop, game_res=game_res, game_mode="", game_aspect=aspect,
            four_three=self.phase == Phase.ACTIVE, stretched=self.phase == Phase.ACTIVE and self.cfg.stretch,
            message=self.message, message_kind=self.message_kind, compat="",
            install_path=str(self.install.riot_client or ""),
        ))

    def shutdown(self):
        self._timer.stop()
        if self.cfg.restore and self.cfg.restore.get("device") is not None:
            r = self.cfg.restore
            valorant.reset_display(r.get("device", ""))
            self._update(restore={**r, "device": None})
        self._thread.quit()
        self._thread.wait(3000)
