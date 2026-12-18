"""Stretched 4:3 for Valorant.

Valorant runs in exclusive fullscreen behind Vanguard, so the Rob-Run approach
(resizing the game window and stretching it through DWM) does not apply. The
usual, game-supported way is used instead:

1. GameUserSettings.ini of every local account gets the 4:3 size and
   bShouldLetterbox=False, and is made read-only so the game cannot put the
   letterbox back on start. The originals are kept for restoring.
2. The monitor is switched to the same 4:3 size as a *temporary* mode
   (CDS_FULLSCREEN) with stretched scaling, so the 4:3 image fills the screen.
   Windows drops a temporary mode by itself if this program dies.
3. When the game closes (or 4:3 is turned off) the display mode and the ini files
   are put back.

Nothing touches the game process; only its config files and the display mode.
"""
from __future__ import annotations

import json
import logging
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil

from core import win32

log = logging.getLogger(__name__)

GAME_EXE_NAME = "VALORANT-Win64-Shipping.exe"
WINDOW_CLASS = "UnrealWindow"
CONFIG_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VALORANT" / "Saved" / "Config"
_SECTION = "[/Script/ShooterGame.ShooterGameUserSettings]"
_RIOT_INSTALLS = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Riot Games" / "RiotClientInstalls.json"
_PRODUCT_SETTINGS = (Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Riot Games" / "Metadata"
                     / "valorant.live" / "valorant.live.product_settings.yaml")


class ValorantError(Exception):
    """A step failed; the message is shown to the user."""


@dataclass(frozen=True)
class Install:
    riot_client: Path | None
    game_folder: Path | None

    @property
    def found(self) -> bool:
        return self.riot_client is not None


# --- locating -------------------------------------------------------------------
def find_install(configured_client: str = "") -> Install:
    client = Path(configured_client) if configured_client else None
    if not client or not client.exists():
        client = None
        try:
            data = json.loads(_RIOT_INSTALLS.read_text(encoding="utf-8"))
            for key in ("rc_default", "rc_live"):
                p = Path(data.get(key) or "")
                if p.name and p.exists():
                    client = p
                    break
        except (OSError, ValueError):
            pass
        if not client:
            p = Path(r"C:\Riot Games\Riot Client\RiotClientServices.exe")
            client = p if p.exists() else None
    game = None
    try:
        m = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)',
                      _PRODUCT_SETTINGS.read_text(encoding="utf-8", errors="replace"))
        if m and Path(m.group(1)).exists():
            game = Path(m.group(1))
    except OSError:
        pass
    return Install(client, game)


def is_running() -> tuple[int, int | None] | None:
    """(pid, hwnd) of the running game, hwnd None while it is still booting."""
    pids = {p.pid for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() == GAME_EXE_NAME.lower()}
    if not pids:
        return None
    windows = win32.windows_of_pids(pids, WINDOW_CLASS)
    return (min(pids), windows[0] if windows else None)


def launch(install: Install) -> None:
    if not install.riot_client:
        raise ValorantError("Не нашли Riot Client. Укажи RiotClientServices.exe в настройках профиля.")
    subprocess.Popen([str(install.riot_client), "--launch-product=valorant", "--launch-patchline=live"],
                     cwd=str(install.riot_client.parent))


# --- config files -------------------------------------------------------------------
def config_files() -> list[Path]:
    """GameUserSettings.ini of every account that has played on this PC."""
    if not CONFIG_ROOT.exists():
        return []
    return sorted(p for p in CONFIG_ROOT.glob("*/Windows/GameUserSettings.ini")) + \
        [p for p in [CONFIG_ROOT / "Windows" / "GameUserSettings.ini"] if p.exists()]


def _set_keys(text: str, values: dict[str, str]) -> str:
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip() == _SECTION), None)
    if start is None:
        lines += ["", _SECTION]
        start = len(lines) - 1
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    pending = dict(values)
    for i in range(start + 1, end):
        key = lines[i].split("=", 1)[0].strip()
        if key in pending:
            lines[i] = f"{key}={pending.pop(key)}"
    lines[end:end] = [f"{k}={v}" for k, v in pending.items()]
    return "\r\n".join(lines) + "\r\n"


def _writable(p: Path) -> None:
    os.chmod(p, stat.S_IWRITE | stat.S_IREAD)


def patch_configs(width: int, height: int) -> dict[str, str]:
    """Write the 4:3 settings; returns {path: original text} for restore()."""
    files = config_files()
    if not files:
        raise ValorantError("Не нашли настройки Valorant. Зайди в игру хотя бы раз, потом включай 4:3.")
    values = {
        "bShouldLetterbox": "False", "bLastConfirmedShouldLetterbox": "False",
        "ResolutionSizeX": str(width), "ResolutionSizeY": str(height),
        "LastUserConfirmedResolutionSizeX": str(width), "LastUserConfirmedResolutionSizeY": str(height),
        "FullscreenMode": "0", "LastConfirmedFullscreenMode": "0", "PreferredFullscreenMode": "0",
    }
    originals: dict[str, str] = {}
    for p in files:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            originals[str(p)] = text
            _writable(p)
            p.write_text(_set_keys(text, values), encoding="utf-8", newline="")
            os.chmod(p, stat.S_IREAD)  # the game would otherwise re-letterbox on start
        except OSError as e:
            log.error("Could not patch %s: %s", p, e)
    if not originals:
        raise ValorantError("Не получилось изменить настройки Valorant. Закрой игру и попробуй ещё раз.")
    log.info("Patched %d Valorant config file(s) to %dx%d", len(originals), width, height)
    return originals


def restore_configs(originals: dict[str, str]) -> int:
    n = 0
    for path, text in originals.items():
        p = Path(path)
        try:
            if p.exists():
                _writable(p)
            p.write_text(text, encoding="utf-8", newline="")
            n += 1
        except OSError as e:
            log.error("Could not restore %s: %s", p, e)
    return n


# --- display mode ----------------------------------------------------------------------
def switch_display(width: int, height: int, stretch: bool) -> str:
    """Temporary 4:3 mode on the primary monitor. Returns the device name."""
    mon = win32.primary_monitor()
    if (width, height) not in win32.supported_modes(mon.device):
        raise ValorantError(f"Монитор не знает режим {width}×{height}. Создай его в панели NVIDIA/AMD "
                            "(«Своё разрешение») и попробуй ещё раз.")
    desk = win32.desktop_display_mode(mon.device)
    code = win32.set_temporary_mode(mon.device, width, height, desk.frequency if desk else 0, stretch)
    if code != win32.DISP_CHANGE_SUCCESSFUL:
        log.error("ChangeDisplaySettingsEx failed: %d", code)
        raise ValorantError("Windows не дала сменить разрешение экрана. Попробуй ещё раз.")
    log.info("Display %s switched to %dx%d (%s)", mon.device, width, height, "stretched" if stretch else "driver scaling")
    return mon.device


def reset_display(device: str) -> None:
    code = win32.reset_display_mode(device or None)
    log.info("Display %s reset (code %d)", device, code)
