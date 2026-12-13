"""PBZ event definitions and their mapping to framework events."""
from dataclasses import dataclass
import time

from ohmytoy.events import Binding, EventAdapter
from ohmytoy.feedback import PREVIEW
from telemetry.health import replay_samples


@dataclass(frozen=True)
class HealthDrop:
    damage: int
    hp: int


@dataclass(frozen=True)
class HealthDepleted:
    """Zero HP observed. The trace does not establish death or its cause."""


DEFAULT_BINDINGS = (
    Binding(PREVIEW, (HealthDrop,), project=lambda drop: {"damage": drop.damage, "hp": drop.hp}),
)


def drop_events(damage, hp):
    if damage <= 0:
        return ()
    drop = HealthDrop(damage, hp)
    return (drop, HealthDepleted()) if hp == 0 else (drop,)


def report_drop(adapter, journal, mode, seq, damage, hp):
    events = drop_events(damage, hp)
    if events:
        journal.write("hp.drop", game=adapter.game, seq=seq, source=adapter.source,
                      damage=damage, hp=hp, mode=mode)
        adapter.feed(seq, *events)


class PBZSession:
    def __init__(self, monitor, handlers, journal, *, bindings=DEFAULT_BINDINGS, mode=lambda: "offline"):
        if monitor.game != "pbz":
            raise ValueError("PBZSession requires a PBZ monitor")
        self.monitor = monitor
        self.handlers = handlers
        self.mode = mode
        self.journal = journal
        self.bindings = tuple(bindings)
        self.source = None
        self._reset(demo=False)

    def _reset(self, *, demo):
        self.demo = demo
        self.adapter = EventAdapter("pbz", "demo" if demo else "game", self.bindings, self.handlers)
        self.sample = None
        self.count = self.damage = 0
        self.last_drop_at = None

    def active(self):
        last = self.monitor.last_update
        return last is not None and time.monotonic() - last < 2

    def _update(self, sample, event):
        if self.sample and not sample.follows(self.sample):
            self.adapter.reset()
        self.sample = sample
        if event is None:
            return
        self.damage = event["damage"]
        report_drop(self.adapter, self.journal, self.mode(), sample.seq, self.damage, sample.hp)
        self.count += 1
        self.last_drop_at = time.monotonic()

    def play_demo(self, path):
        if self.active():
            return
        self._reset(demo=True)
        for sample, event in replay_samples(path):
            self._update(sample, event)

    def poll(self):
        updates = self.monitor.poll()
        if updates and (self.demo or self.source != self.monitor.path):
            self._reset(demo=False)
            self.source = self.monitor.path
            self.journal.write("trace.start", game=self.monitor.game)
        for sample, event in updates:
            self._update(sample, event)
