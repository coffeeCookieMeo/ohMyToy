"""CPU and file-I/O benchmarks for the hardware-free preview. Pass a source root."""
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

from adapters.pbz import PBZSession
from ohmytoy.events import Binding, EventAdapter
from ohmytoy.feedback import preview_handlers
from ohmytoy.journal import Journal
from ohmytoy.simulation import MemoryPreview
from telemetry.health import TraceMonitor, replay_samples


class Silent:
    def write(self, *args, **kwargs):
        pass


def measure(name, run, expected):
    times = []
    for i in range(12):
        start = perf_counter_ns()
        actual = run()
        elapsed = perf_counter_ns() - start
        if actual != expected:
            raise AssertionError((name, actual, expected))
        if i:
            times.append(elapsed / 1e6)
    print(f"{name:22} {median(times):9.3f} ms", flush=True)


def dispatch(kinds, repetitions, mode="all"):
    objects = [type(f"Game{i}", (), {})() for i in range(kinds)]
    rules = tuple(Binding("emit", (type(item),) * repetitions, mode=mode, within=4)
                  for item in objects)
    inputs = objects * (24000 // kinds)
    def run():
        router = EventAdapter("bench", "demo", rules, {"emit": lambda event: None})
        return sum(len(router.feed(i, obj)) for i, obj in enumerate(inputs))
    measure(f"{mode} x{kinds}", run, len(inputs) // repetitions)


def replay(folder):
    path = folder / "trace.jsonl"
    # The recorder caps one trace at 6,000 samples. Drop once per ten ticks.
    with path.open("w", encoding="utf-8") as stream:
        for seq in range(1, 6001):
            row = dict(life="pbz-1", seq=seq, hp=3039 - seq // 10, max_hp=3039, active=True)
            print(json.dumps(row, separators=(",", ":")), file=stream)

    def simulate(journal):
        preview = MemoryPreview(journal)
        session = PBZSession(TraceMonitor(folder, "pbz"), preview_handlers(preview), journal)
        session.play_demo(path)
        return session.count, preview.receipts, preview.last_notice.seq, session.sample.hp

    def logged():
        with TemporaryDirectory(dir=folder) as tmp:
            journal = Journal(Path(tmp))
            try:
                return simulate(journal)
            finally:
                journal.close()

    measure("decode + detect", lambda: sum(bool(e) for _, e in replay_samples(path)), 600)
    measure("memory preview", lambda: simulate(Silent()), (600, 600, 6000, 2439))
    measure("preview + journal", logged, (600, 600, 6000, 2439))
    for i in range(100):
        (folder / f"pbz-health-{i}.jsonl").touch()
    monitor = TraceMonitor(folder, "pbz")
    measure("scan 100 traces", lambda: sum(len(monitor.scan()) for _ in range(10)), 1000)


if __name__ == "__main__":
    print(sys.version.split()[0], root)
    dispatch(1, 1)
    dispatch(32, 1)
    dispatch(1, 2, "sequence")
    with TemporaryDirectory() as tmp:
        replay(Path(tmp))
