"""Read only growing F9 traces. The monitor never opens a game process."""
import json
import re
import time
from pathlib import Path

from pbz_replay import DamageReplay, Sample


def steam_game():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            root = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return None
    libraries = [root]
    try:
        vdf = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8")
        libraries.extend(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf))
    except OSError:
        pass
    for library in libraries:
        folder = library / "steamapps/common/PBZ/platform/steam"
        if (folder / "PBZ.exe").is_file():
            return folder
    return None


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
    if not re.search(r"(?m)^\s*PBZHealthTrace\s*:\s*1\b", config):
        return "采样 Mod 未启用"
    return "Mod 已启用"


class Monitor:
    def __init__(self, directory):
        self.directory = directory
        self.path = None
        self.offset = 0
        self.replay = DamageReplay()
        self.last_update = None
        self.sizes = self.scan()
        self.next_scan = 0

    def scan(self):
        sizes = {}
        for path in self.directory.glob("pbz-health-*.jsonl"):
            try:
                if path.is_file() and not path.is_symlink():
                    sizes[path] = path.stat().st_size
            except OSError:
                continue
        return sizes

    def poll(self):
        now = time.monotonic()
        if now >= self.next_scan:
            sizes = self.scan()
            previous = self.sizes
            changed = [p for p, size in sizes.items() if previous.get(p) != size]
            self.sizes = sizes
            self.next_scan = now + 0.5
            if changed:
                path = max(changed, key=lambda p: (p != self.path, p.stat().st_mtime_ns))
                if path != self.path or sizes[path] < self.offset:
                    # Skip history if attaching to an already active session.
                    self.offset = previous.get(path, 0) if path != self.path else 0
                    if self.offset > sizes[path]:
                        self.offset = 0
                    self.path = path
                    self.replay = DamageReplay()
                    self.last_update = None
        if not self.path:
            return []
        updates = []
        try:
            with self.path.open("rb") as trace:
                trace.seek(self.offset)
                for _ in range(256):
                    row = trace.readline(4096)
                    if not row.endswith(b"\n"):
                        if len(row) >= 4096:
                            raise ValueError("Oversized row")
                        break
                    self.offset = trace.tell()
                    sample = Sample.parse(json.loads(row))
                    event = self.replay.accept(sample)
                    if sample is self.replay.previous:
                        self.last_update = now
                        updates.append((sample, event))
        except FileNotFoundError:
            self.path = None
        except ValueError:
            self.replay = DamageReplay()
            raise
        return updates
