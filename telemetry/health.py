"""Game-independent JSONL health samples, damage detection and incremental file reading."""
from contextlib import suppress
from fnmatch import fnmatch
import json
import os
import re
import time
from dataclasses import dataclass

_decoder = json.JSONDecoder()


def decode_line(line):
    """Fast path for recorder JSONL. Preserve strict parsing for other input."""
    if isinstance(line, str) and line.startswith("{"):
        value, end = _decoder.raw_decode(line)
        if line[end:] in ("\n", ""):
            return value
    return json.loads(line)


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

    def follows(self, previous):
        return (self.active and self.seq == previous.seq + 1 and self.life == previous.life
                and self.max_hp == previous.max_hp)

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict):
            raise ValueError("expected a JSON object")
        try:
            sample = cls(row["life"], row["seq"], row["hp"], row["max_hp"], row["active"])
        except KeyError:
            raise ValueError("missing sample field") from None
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
        if previous is None or sample.hp >= previous.hp or not previous.active or not sample.follows(previous):
            return None
        return {"type": "visual-hit", "seq": sample.seq, "damage": previous.hp - sample.hp, "hp": sample.hp}


def replay_samples(path):
    """Yield the same updates as a live monitor with an independent baseline."""
    replay = DamageReplay()
    with path.open(encoding="utf-8") as trace:
        for line in trace:
            sample = Sample.parse(decode_line(line))
            event = replay.accept(sample)
            if sample is replay.previous:
                yield sample, event


class TraceMonitor:
    def __init__(self, directory, game):
        self.pattern = trace_pattern(game)
        self.game = game
        self.directory = directory
        self.path = None
        self.offset = 0
        self.replay = DamageReplay()
        self.last_update = None
        self.sizes = self.scan()
        self.next_scan = 0

    def scan(self):
        sizes = {}
        with suppress(OSError), os.scandir(self.directory) as entries:
            for entry in entries:
                if fnmatch(entry.name, self.pattern):
                    with suppress(OSError):
                        if entry.is_file(follow_symlinks=False):
                            sizes[self.directory / entry.name] = entry.stat(follow_symlinks=False).st_size
        return sizes

    def poll(self):
        now = time.monotonic()
        if now >= self.next_scan:
            previous, self.sizes = self.sizes, self.scan()
            changed = [p for p, size in self.sizes.items() if previous.get(p) != size]
            self.next_scan = now + 0.5
            if changed:
                path = max(changed, key=lambda p: (p != self.path, p.stat().st_mtime_ns))
                if path != self.path or self.sizes[path] < self.offset:
                    # Skip history if attaching to an already active session.
                    history = previous.get(path, 0) if path != self.path else 0
                    self.offset = history if history <= self.sizes[path] else 0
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
