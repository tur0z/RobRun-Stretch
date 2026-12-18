"""Persistent settings, app constants and the Windows autostart entry."""
from __future__ import annotations

import json
import logging
import os
import sys
import winreg
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "Stretch"
APP_ID = "RobRunResolutionTool"   # kept so existing settings, autostart and single-instance carry over
APP_VERSION = "2.0.0"

# --- Rob-Run -------------------------------------------------------------------
STEAM_APP_ID = 4262460
GAME_EXE_NAME = "ROB RUN.exe"
GAME_WINDOW_CLASS = "UnityWndClass"
UNITY_PREFS_KEY = r"Software\Kefir\ROB RUN"

# 4:3 render sizes offered in every profile; the first one is the default.
PRESETS: list[tuple[int, int]] = [(1440, 1080), (1280, 960), (1024, 768)]

DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_ID
CONFIG_PATH = DATA_DIR / "settings.json"
LOG_PATH = DATA_DIR / "app.log"

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

log = logging.getLogger(__name__)


@dataclass
class GameSettings:
    exe: str = ""
    stretch: bool = True
    width: int = PRESETS[0][0]
    height: int = PRESETS[0][1]
    auto_apply: bool = False
    # Rob-Run: snapshot of Unity "Screenmanager" registry prefs.
    # Valorant: original GameUserSettings.ini files and display mode.
    # Kept while a session may still leave traces; restored once the game has exited.
    restore: dict | None = field(default=None)


@dataclass
class Settings:
    launch_with_windows: bool = False
    minimize_to_tray: bool = True
    tray_hint_shown: bool = False
    last_game: str = ""
    games: dict[str, GameSettings] = field(default_factory=dict)


GAME_IDS = ("robrun", "valorant")


def _migrate(raw: dict) -> dict:
    """1.x stored Rob-Run options at the top level."""
    if "games" in raw:
        return raw
    rob = {"exe": raw.get("game_exe", ""), "stretch": raw.get("stretch_mode", True),
           "auto_apply": raw.get("auto_apply_on_launch", False), "restore": raw.get("prefs_snapshot")}
    return {**raw, "games": {"robrun": rob}}


class ConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self.settings = self._load()
        for gid in GAME_IDS:
            self.settings.games.setdefault(gid, GameSettings())

    def _load(self) -> Settings:
        try:
            raw = _migrate(json.loads(self.path.read_text(encoding="utf-8")))
            known = {k: v for k, v in raw.items() if k in Settings.__dataclass_fields__ and k != "games"}
            games = {}
            for gid, g in (raw.get("games") or {}).items():
                games[gid] = GameSettings(**{k: v for k, v in g.items() if k in GameSettings.__dataclass_fields__})
            return Settings(**known, games=games)
        except FileNotFoundError:
            return Settings()
        except (OSError, ValueError, TypeError) as e:
            log.warning("Settings file unreadable (%s), using defaults", e)
            return Settings()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self.settings), indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def update(self, **changes) -> None:
        for k, v in changes.items():
            setattr(self.settings, k, v)
        self.save()

    def game(self, gid: str) -> GameSettings:
        return self.settings.games[gid]

    def update_game(self, gid: str, **changes) -> None:
        g = self.settings.games[gid]
        for k, v in changes.items():
            setattr(g, k, v)
        self.save()


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else exe
    main = Path(__file__).resolve().parent / "main.py"
    return f'"{interpreter}" "{main}" --minimized'


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass


def autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_ID)
            return True
    except FileNotFoundError:
        return False
