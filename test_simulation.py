"""End-to-end previews with neither a desktop nor a device transport."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from adapters.pbz import PBZSession
from ohmytoy.events import Binding, EventAdapter
from ohmytoy.feedback import PREVIEW, preview_handlers
from ohmytoy.ports import PreviewNotice
from ohmytoy.simulation import MemoryPreview
from telemetry.health import TraceMonitor


class SimulationTests(unittest.TestCase):
    def test_recording_to_memory_without_a_driver(self):
        with TemporaryDirectory() as folder:
            journal = Mock()
            preview = MemoryPreview(journal)
            session = PBZSession(TraceMonitor(Path(folder), "pbz"), preview_handlers(preview),
                                 journal, mode=lambda: "memory")
            session.play_demo(Path(__file__).parent / "examples/pbz-hit.jsonl")
        self.assertEqual(preview.receipts, 1)
        self.assertEqual(preview.last_notice, PreviewNotice(110, "demo", (("damage", 150), ("hp", 2889))))
        journal.write.assert_called_with("mock.ack", seq=110, source="demo", mode="memory")

    def test_paused_notices_are_dropped_and_never_replayed(self):
        journal = Mock()
        preview = MemoryPreview(journal)
        preview.enabled = False
        self.assertFalse(preview.offer_preview(PreviewNotice(1, "demo", ())))
        preview.enabled = True
        self.assertEqual(preview.receipts, 0)
        self.assertIsNone(preview.last_notice)
        journal.write.assert_not_called()
        self.assertTrue(preview.offer_preview(PreviewNotice(2, "demo", ())))
        self.assertEqual(preview.receipts, 1)
        self.assertEqual(preview.last_notice.seq, 2)

    def test_non_health_combination_uses_the_same_output(self):
        class Miss:
            pass

        class StreakEnded:
            pass

        preview = MemoryPreview()
        rule = Binding(PREVIEW, (Miss, StreakEnded), mode="sequence", within=1)
        events = EventAdapter("rhythm", "demo", (rule,), preview_handlers(preview))
        events.feed(10, Miss())
        self.assertIsNone(preview.last_notice)
        events.feed(11, StreakEnded())
        self.assertEqual(preview.last_notice, PreviewNotice(11, "demo", ()))
