"""Read only growing F9 traces. The monitor never opens a game process."""
from contextlib import suppress
import re
from pathlib import Path

from telemetry.health import TraceMonitor


def steam_game():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            root = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return None
    libraries = [root]
    with suppress(OSError):
        vdf = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8")
        libraries.extend(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf))
    folders = (lib / "steamapps/common/PBZ/platform/steam" for lib in libraries)
    return next((folder for folder in folders if (folder / "PBZ.exe").is_file()), None)


def mod_status(folder):
    if not folder:
        return "未定位游戏"
    ue = folder / "ue4ss"
    if not (ue / "UE4SS.dll").is_file():
        return "未找到 UE4SS"
    mods = ue / "Mods"
    if not (mods / "PBZHealthTrace/Scripts/main.lua").is_file():
        return "未找到采样 Mod"
    try:
        config = (mods / "mods.txt").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return "无法读取配置"
    enabled = re.search(r"(?m)^\s*PBZHealthTrace\s*:\s*1\b", config)
    return "Mod 已启用" if enabled else "采样 Mod 未启用"


class Monitor(TraceMonitor):
    """Keep the PBZ desktop API stable while scoping it to the PBZ adapter."""

    def __init__(self, directory):
        super().__init__(directory, "pbz")
