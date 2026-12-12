"""Replay player-health telemetry into local, visual-only feedback records."""

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path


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


def replay_lines(trace, replay, *, live=False):
    """Read available rows. A live writer may still be completing its last row."""
    number = 0
    while True:
        if live:
            offset = trace.tell()
        line = trace.readline()
        if not line:
            return
        if live and not line.endswith("\n"):
            trace.seek(offset)
            return
        number += 1
        if not line.strip():
            continue
        try:
            event = replay.accept(Sample.parse(json.loads(line)))
        except ValueError as error:
            location = f"offset {offset}" if live else f"line {number}"
            raise ValueError(f"{location}: {error}") from error
        if event is not None:
            print(json.dumps(event), flush=True)


def watch(directory):
    if not directory.is_dir():
        raise OSError(f"TEMP directory does not exist: {directory}")
    pattern = "pbz-health-*.jsonl"
    seen = set(directory.glob(pattern))
    print("Waiting for a new F9 recording. Press Ctrl+C to quit.", file=sys.stderr, flush=True)
    trace = None
    try:
        while True:
            new = set(directory.glob(pattern)) - seen
            if new:
                path = max(new, key=lambda p: p.stat().st_mtime_ns)
                if trace:
                    trace.close()
                trace = path.open(encoding="utf-8")
                replay = DamageReplay()
                seen.update(new)
                print(f"Following {path.name}", file=sys.stderr, flush=True)
            for _ in range(5):
                if trace:
                    replay_lines(trace, replay, live=True)
                time.sleep(0.1)
    finally:
        if trace:
            trace.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("trace", nargs="?", type=Path, help="recorded or synthetic JSONL")
    source.add_argument("--live", action="store_true", help="watch new F9 recordings in TEMP")
    args = parser.parse_args()
    try:
        if args.live:
            if not os.getenv("TEMP"):
                parser.error("TEMP is not set")
            return watch(Path(os.environ["TEMP"]))
        with args.trace.open(encoding="utf-8") as trace:
            replay_lines(trace, DamageReplay())
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
