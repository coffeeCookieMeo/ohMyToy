"""An imaginary rhythm game supplies its own event classes, with no health model."""
from dataclasses import dataclass
import unittest
from unittest.mock import Mock

from ohmytoy.events import Binding, EventAdapter, FrameworkEvent
from ohmytoy.feedback import PREVIEW, preview_handlers
from ohmytoy.ports import PreviewNotice, PreviewOutput


@dataclass(frozen=True)
class Miss:
    lane: str


@dataclass(frozen=True)
class StreakEnded:
    notes: int


class EventAdapterTests(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.output = Mock(spec_set=PreviewOutput)
        self.handlers = {**preview_handlers(self.output), "score.mark": self.log.append}

    def test_one_batch_can_trigger_distinct_framework_events(self):
        rules = (
            Binding("score.mark", (Miss,), project=lambda miss: {"lane": miss.lane}),
            Binding(PREVIEW, (Miss, StreakEnded), project=lambda miss, streak: {"notes": streak.notes}),
        )
        adapter = EventAdapter("rhythm", "demo", rules, self.handlers)
        adapter.feed(1, Miss("left"))
        self.output.offer_preview.assert_not_called()
        self.log.clear()
        emitted = adapter.feed(2, StreakEnded(40), Miss("right"))
        self.assertEqual(self.log, [FrameworkEvent("score.mark", "rhythm", "demo", 2, {"lane": "right"})])
        self.assertEqual([e.name for e in emitted], ["score.mark", PREVIEW])
        self.output.offer_preview.assert_called_once_with(PreviewNotice(2, "demo", (("notes", 40),)))

    def test_any_uses_exact_classes_and_ignores_duplicate_ticks(self):
        rule = Binding("score.mark", (Miss, StreakEnded), mode="any")
        adapter = EventAdapter("rhythm", "live", (rule,), self.handlers)
        other_miss = type("Miss", (), {})
        self.assertEqual(adapter.feed(1, other_miss()), ())
        self.assertEqual(len(adapter.feed(2, Miss("left"), StreakEnded(3))), 2)
        self.assertEqual(adapter.feed(2, Miss("left")), ())
        self.assertEqual(adapter.feed(1, StreakEnded(5)), ())
        self.assertEqual(len(self.log), 2)

    def test_all_obeys_inclusive_window_and_consumes_latest_match_once(self):
        rule = Binding("score.mark", (Miss, StreakEnded), within=2,
                       project=lambda miss, streak: {"lane": miss.lane, "notes": streak.notes})
        adapter = EventAdapter("rhythm", "live", (rule,), self.handlers)
        adapter.feed(1, StreakEnded(3))
        adapter.feed(4, Miss("left"))
        self.assertFalse(self.log)
        adapter.feed(5, Miss("right"))
        adapter.feed(7, StreakEnded(10))
        adapter.feed(8, StreakEnded(7))
        self.assertEqual([e.data for e in self.log], [{"lane": "right", "notes": 10}])

    def test_sequence_preserves_order_handles_repeats_and_ignores_unrelated_events(self):
        rule = Binding("score.mark", (Miss, Miss, StreakEnded), mode="sequence", within=3)
        adapter = EventAdapter("rhythm", "live", (rule,), self.handlers)
        adapter.feed(1, StreakEnded(10), Miss("left"))
        adapter.feed(2, StreakEnded(1))
        adapter.feed(3, Miss("right"), object())
        self.assertFalse(self.log)
        adapter.feed(4, Miss("left"))
        adapter.feed(5, object(), StreakEnded(8))
        adapter.feed(6, StreakEnded(1))
        self.assertEqual([e.seq for e in self.log], [5])

    def test_partial_matches_do_not_cross_streams_or_reset(self):
        rules = (Binding("score.mark", (Miss, StreakEnded), within=10),)
        first = EventAdapter("rhythm", "game", rules, self.handlers)
        second = EventAdapter("rhythm", "demo", rules, self.handlers)
        first.feed(1, Miss("left"))
        second.feed(2, StreakEnded(8))
        first.reset()
        first.feed(2, StreakEnded(8))
        self.assertFalse(self.log)
        first.feed(3, Miss("right"))
        self.assertEqual([e.source for e in self.log], ["game"])

    def test_configuration_errors_are_rejected_before_play(self):
        with self.assertRaises(ValueError):
            EventAdapter("rhythm", "game", (Binding("unknown", (Miss,)),), self.handlers)
        with self.assertRaises(ValueError):
            Binding(PREVIEW, ())
        with self.assertRaises(ValueError):
            Binding(PREVIEW, (Miss, Miss))
        with self.assertRaises(ValueError):
            Binding(PREVIEW, (Miss,), within=-1)

    def test_shared_inputs_keep_binding_order_and_independent_history(self):
        rules = (Binding("a", (Miss, Miss), mode="sequence", within=1),
                 Binding("b", (Miss,), mode="any"),
                 Binding("c", (Miss, StreakEnded), within=1))
        adapter = EventAdapter("rhythm", "game", rules, dict.fromkeys("abc", self.log.append))
        adapter.feed(1, Miss("left"))
        adapter.feed(5, StreakEnded(20), Miss("right"))
        adapter.feed(6, Miss("left"))
        self.assertEqual([(e.seq, e.name) for e in self.log],
                         [(1, "b"), (5, "b"), (5, "c"), (6, "a"), (6, "b")])
