"""Replay player-health telemetry into local, visual-only feedback records."""

import argparse
from contextlib import ExitStack
from itertools import count
import json
import os
import sys
import time
from pathlib import Path

from telemetry.health import DamageReplay, Sample, decode_line, game_id, trace_pattern


def replay_lines(trace, replay, *, live=False):
    """Read available rows. A live writer may still be completing its last row."""
    for number in count(1):
        if live:
            offset = trace.tell()
        line = trace.readline()
        if not line:
            return
        if live and not line.endswith("\n"):
            trace.seek(offset)
            return
        if not line.strip():
            continue
        try:
            event = replay.accept(Sample.parse(decode_line(line)))
        except ValueError as error:
            location = f"offset {offset}" if live else f"line {number}"
            raise ValueError(f"{location}: {error}") from error
        if event is not None:
            print(json.dumps(event), flush=True)


def watch(directory, game="pbz"):
    if not directory.is_dir():
        raise OSError(f"TEMP directory does not exist: {directory}")
    pattern = trace_pattern(game)
    seen = set(directory.glob(pattern))
    print("Waiting for a new F9 recording. Press Ctrl+C to quit.", file=sys.stderr, flush=True)
    trace = None
    with ExitStack() as files:
        while True:
            new = set(directory.glob(pattern)) - seen
            if new:
                path = max(new, key=lambda p: p.stat().st_mtime_ns)
                files.close()
                trace = files.enter_context(path.open(encoding="utf-8"))
                replay = DamageReplay()
                seen.update(new)
                print(f"Following {path.name}", file=sys.stderr, flush=True)
            for _ in range(5):
                if trace:
                    replay_lines(trace, replay, live=True)
                time.sleep(0.1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("trace", nargs="?", type=Path, help="recorded or synthetic JSONL")
    source.add_argument("--live", action="store_true", help="watch new F9 recordings in TEMP")
    parser.add_argument("--game", type=game_id, help="trace prefix for --live (default: pbz)")
    args = parser.parse_args()
    if args.game and not args.live:
        parser.error("--game requires --live")
    try:
        if args.live:
            if not os.getenv("TEMP"):
                parser.error("TEMP is not set")
            return watch(Path(os.environ["TEMP"]), args.game or "pbz")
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
