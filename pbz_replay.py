"""Replay player-health telemetry into local, visual-only feedback records."""

import argparse
import json
import sys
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="recorded or synthetic JSONL")
    args = parser.parse_args()
    replay = DamageReplay()
    try:
        with args.trace.open(encoding="utf-8") as trace:
            for number, line in enumerate(trace, 1):
                if not line.strip():
                    continue
                try:
                    event = replay.accept(Sample.parse(json.loads(line)))
                except ValueError as error:
                    replay.previous = None
                    print(f"line {number}: {error}", file=sys.stderr)
                    return 1
                if event is not None:
                    print(json.dumps(event))
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
