"""These tests also run with python -S, without the desktop and driver packages."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from adapters.pbz import HealthDrop, HealthDepleted, PBZSession, drop_events
from ohmytoy.events import Binding
from ohmytoy.feedback import PREVIEW, preview_handlers
from ohmytoy.ports import PreviewNotice, PreviewOutput
from telemetry.health import TraceMonitor


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.journal = Mock()
        self.output = Mock(spec_set=PreviewOutput)
        self.handlers = preview_handlers(self.output)
        self.demo = Path(__file__).parent / "examples/pbz-hit.jsonl"

    def test_demo_then_live_keeps_separate_baselines_and_counts(self):
        session = PBZSession(TraceMonitor(self.root, "pbz"), self.handlers, self.journal)
        session.play_demo(self.demo)
        self.output.offer_preview.assert_called_once_with(
            PreviewNotice(110, "demo", (("damage", 150), ("hp", 2889))))
        self.assertEqual((session.count, session.damage), (1, 150))
        trace = self.root / "pbz-health-test.jsonl"
        rows = self.demo.read_bytes().splitlines(keepends=True)
        trace.write_bytes(rows[0])
        session.poll()
        self.assertFalse(session.demo)
        self.assertEqual((session.count, session.damage), (0, 0))
        session.play_demo(self.demo)
        self.assertFalse(session.demo)
        with trace.open("ab") as stream:
            stream.writelines(rows[1:])
        session.poll()
        session.poll()
        self.assertEqual((session.count, session.damage), (1, 150))
        self.assertEqual(self.output.offer_preview.call_count, 2)
        self.assertEqual(self.output.offer_preview.call_args.args[0].source, "game")

    def test_muted_binding_still_records_the_drop(self):
        session = PBZSession(TraceMonitor(self.root, "pbz"), self.handlers, self.journal,
                             bindings=(), mode=lambda: "memory")
        session.play_demo(self.demo)
        self.output.offer_preview.assert_not_called()
        self.assertEqual(session.count, 1)
        self.journal.write.assert_called_with("hp.drop", game="pbz", mode="memory",
                                              source="demo", seq=110, damage=150, hp=2889)

    def test_custom_binding_only_previews_drop_to_zero(self):
        binding = Binding(PREVIEW, (HealthDrop, HealthDepleted),
                          project=lambda drop, zero: {"last_loss": drop.damage})
        session = PBZSession(TraceMonitor(self.root, "pbz"), self.handlers, self.journal,
                             bindings=(binding,))
        rows = [dict(life="a", seq=i, hp=hp, max_hp=100, active=True)
                for i, hp in enumerate((100, 97, 0), 1)]
        (self.root / "pbz-health-test.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        session.poll()
        self.assertEqual(session.count, 2)
        self.output.offer_preview.assert_called_once_with(
            PreviewNotice(3, "game", (("last_loss", 97),)))

    def test_default_rule_ignores_non_losses(self):
        for damage in (0, -1):
            self.assertEqual(drop_events(damage, 50), ())

    def test_game_can_route_two_losses_to_another_handler_without_crossing_a_pause(self):
        received = []
        binding = Binding("stats.double", (HealthDrop, HealthDrop), mode="sequence", within=5,
                          project=lambda a, b: {"total": a.damage + b.damage})
        session = PBZSession(TraceMonitor(self.root, "pbz"), {"stats.double": received.append},
                             self.journal, bindings=(binding,))
        rows = [dict(life="a", seq=i, hp=hp, max_hp=100, active=i != 3)
                for i, hp in enumerate((100, 95, 95, 95, 85, 70), 1)]
        (self.root / "pbz-health-test.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        session.poll()
        self.assertEqual(session.count, 3)
        self.assertEqual([(e.name, e.seq, e.data) for e in received], [("stats.double", 6, {"total": 25})])
