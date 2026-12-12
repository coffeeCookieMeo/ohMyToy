"""Game-independent JSONL health samples, damage detection and incremental file reading."""
import json
import re
import time
from dataclasses import dataclass


def game_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", value):
        raise ValueError("expected a short lower-case game id")
    return value


def trace_pattern(game):
    return f"{game_id(game)}-health-*.jsonl"


@dataclass(frozen=True)
class Sample:
    life: str
    seq: int
    hp: int
    max_hp: int
    active: bool

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict):
            raise ValueError("expected a JSON object")
        keys = ("life", "seq", "hp", "max_hp", "active")
        if not all(key in row for key in keys):
            raise ValueError("missing sample field")
        sample = cls(*(row[key] for key in keys))
        if not isinstance(sample.life, str) or not sample.life.strip():
            raise ValueError("life must identify the current player life")
        if type(sample.seq) is not int or sample.seq < 0:
            raise ValueError("seq must be a nonnegative integer")
        if type(sample.hp) is not int or type(sample.max_hp) is not int:
            raise ValueError("hp and max_hp must be integers")
        if not 0 <= sample.hp <= sample.max_hp or sample.max_hp == 0:
            raise ValueError("expected 0 <= hp <= max_hp and max_hp > 0")
        if type(sample.active) is not bool:
            raise ValueError("active must be a boolean")
        return sample


class DamageReplay:
    def __init__(self):
        self.previous = None

    def accept(self, sample):
        previous = self.previous
        if previous is not None and sample.seq <= previous.seq:
            return None
        self.previous = sample
        if (
            previous is None
            or sample.seq != previous.seq + 1
            or not (sample.active and previous.active)
            or sample.life != previous.life
            or sample.max_hp != previous.max_hp
            or sample.hp >= previous.hp
        ):
            return None
        return {
            "type": "visual-hit",
            "seq": sample.seq,
            "damage": previous.hp - sample.hp,
            "hp": sample.hp,
        }


class TraceMonitor:
    def __init__(self, directory, game):
        self.pattern = trace_pattern(game)
        self.directory = directory
        self.path = None
        self.offset = 0
        self.replay = DamageReplay()
        self.last_update = None
        self.sizes = self.scan()
        self.next_scan = 0

    def scan(self):
        sizes = {}
        for path in self.directory.glob(self.pattern):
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
